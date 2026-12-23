"""Private local release folder; never resolves an update URL supplied by a client."""
import hashlib
import json
import os
import re
import struct
import uuid
from pathlib import Path

from oboe_limits import PACKAGE_DOWNLOAD_BYTES

NAME = 'Oboe:kcupit:Browser'
LATEST = 'Oboe-update.json'
MAX_RELEASE = 9999999


class Incompatible(ValueError):
    pass


def configured_folder(root):
    """Prefer a site override, with a portable snapshot in the shipped helper."""
    value = os.environ.get('OBOE_UPDATE_DIR')
    if value:
        return Path(value)
    config = root/'oboe-update-folder.txt'
    if config.is_file():
        value = config.read_text(encoding='utf-8-sig').strip()
        if value:
            return Path(value)
    bundle = root/'releases'
    return bundle if (bundle/LATEST).is_file() else None


def package_name(body):
    if len(body) < 52 or body[:8] not in (b'package0', b'package1'):
        raise ValueError('Not a Newton package')
    directory, parts = struct.unpack_from('>II', body, 44)
    base = 52 + 32 * parts
    if struct.unpack_from('>I', body, 28)[0] != len(body) or not 1 <= parts <= 1024 or not base <= directory <= len(body):
        raise ValueError('Invalid Newton package header')
    offset, size = struct.unpack_from('>HH', body, 24)
    if size % 2 or base + offset + size > directory:
        raise ValueError('Invalid package name')
    return body[base+offset:base+offset+size].decode('utf-16-be').rstrip('\0')


def read_limit(path, limit):
    with path.open('rb') as source:
        data = source.read(limit+1)
    if len(data)>limit:
        raise ValueError('Release file exceeds its size limit')
    return data


def manifest_fields(record):
    if record['format']!=1 or record['channel']!='private' or record['packageName']!=NAME:
        raise Incompatible('Release is not for this Oboe channel')
    number = record['releaseNumber']
    if type(number) is not int or not 1<=number<=MAX_RELEASE:
        raise ValueError('Invalid release number')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]{0,31}', record['version']):
        raise ValueError('Invalid release version')
    if not re.fullmatch(r'[0-9a-f]{12}', record['buildID']) or not re.fullmatch(r'[0-9a-f]{64}', record['sha256']):
        raise ValueError('Invalid release identity')
    if not re.fullmatch(r'[ -~]{0,140}', record['notes']):
        raise ValueError('Invalid release notes')
    size = record['bytes']
    if type(size) is not int or size<52:
        raise ValueError('Invalid package size')
    if size>PACKAGE_DOWNLOAD_BYTES:
        raise Incompatible('Release exceeds the Newton download limit')
    return number


def load(folder, name):
    data = json.loads(read_limit(folder/name, 2048))
    manifest_fields(data)
    return data


def verified_package(folder, record):
    body = read_limit(folder/f"Oboe-update-{record['releaseNumber']}.pkg", PACKAGE_DOWNLOAD_BYTES)
    if len(body)!=record['bytes'] or hashlib.sha256(body).hexdigest()!=record['sha256']:
        raise ValueError('Release package does not match its manifest')
    if package_name(body)!=NAME:
        raise Incompatible('Release contains a different Newton package')
    return body


def check(folder, installed):
    if folder is None:
        return b'OBUPDATE1\tunconfigured'
    try:
        record = load(folder,LATEST)
        number = record['releaseNumber']
        if record!=load(folder,f'Oboe-update-{number}.json'):
            raise ValueError('Latest release does not match its pinned record')
        verified_package(folder,record)
        if number<=installed:
            return b'OBUPDATE1\tcurrent' if number==installed else b'OBUPDATE1\tolder'
        return ('\t'.join(('OBUPDATE1','available',str(number),record['version'],
                          str(record['bytes']),record['sha256'],record['notes']))).encode('ascii')
    except Incompatible:
        return b'OBUPDATE1\tincompatible'
    except (OSError,ValueError,KeyError,TypeError):
        return b'OBUPDATE1\tunavailable'


def download(folder, number, digest):
    if folder is None or not 1<=number<=MAX_RELEASE or not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise ValueError('Invalid or unavailable release')
    latest = load(folder,LATEST)
    if number>latest['releaseNumber']:
        raise ValueError('Release is no longer offered')
    record = load(folder,f'Oboe-update-{number}.json')
    if record['releaseNumber']!=number or record['sha256']!=digest:
        raise ValueError('Release changed; check again')
    return verified_package(folder,record)


def atomic_write(path, body):
    temp = path.with_name(path.name+'.'+uuid.uuid4().hex+'.upload')
    try:
        temp.write_bytes(body)
        if temp.read_bytes()!=body:
            raise OSError('Copied release file did not match')
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def publish(folder, manifest, body):
    record = {key:manifest[key] for key in ('releaseNumber','version','notes','buildID','sha256','bytes','packageName')}
    record.update(format=1,channel='private')
    number = manifest_fields(record)
    if len(body)!=record['bytes'] or hashlib.sha256(body).hexdigest()!=record['sha256'] or package_name(body)!=NAME:
        raise ValueError('Not the verified Oboe release package')
    latest = folder/LATEST
    if latest.exists() and load(folder,LATEST)['releaseNumber']>number:
        raise ValueError('Cannot lower the advertised release number')
    meta = folder/f'Oboe-update-{number}.json'
    pkg = folder/f'Oboe-update-{number}.pkg'
    if meta.exists() and load(folder,meta.name)!=record:
        raise ValueError('Release number already published; choose a new number')
    if pkg.exists() and read_limit(pkg,PACKAGE_DOWNLOAD_BYTES)!=body:
        raise ValueError('Package already exists with different bytes; choose a new release number')
    encoded = (json.dumps(record,indent=2)+'\n').encode()
    if not pkg.exists(): atomic_write(pkg,body)
    if not meta.exists(): atomic_write(meta,encoded)
    atomic_write(latest,encoded)
    return latest
