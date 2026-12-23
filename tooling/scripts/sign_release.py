"""Offline publisher tool. No signing material belongs in a helper distribution."""
import argparse
import base64
from getpass import getpass
import json
from pathlib import Path
import time
from zipfile import ZipFile

from cryptography.hazmat.primitives.serialization import load_pem_private_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import release_feed as feed


def sign(directory, key, minimum, days):
    if not isinstance(key, Ed25519PrivateKey) or not 1 <= days <= 365:
        raise ValueError('Expected Ed25519 and 1-365 days')
    package = (directory/feed.PACKAGE).read_bytes()
    assets = {}
    app = None
    for name in (feed.SOURCE, feed.WINDOWS):
        with ZipFile(directory/name) as archive:
            prefix = 'Oboe-helper/releases/'
            record = json.loads(archive.read(prefix+feed.local.LATEST))
            number = feed.local.manifest_fields(record)
            if (app is not None and record != app or
                    archive.read(prefix+f'Oboe-update-{number}.pkg') != package or
                    feed.identity(package) != {k:record[k] for k in ('bytes','sha256')} or
                    feed.local.package_name(package) != feed.local.NAME or
                    archive.read('Oboe-helper/tooling/scripts/helper_state.py') !=
                    Path(__file__).with_name('helper_state.py').read_bytes()):
                raise ValueError('Unexpected app or helper build')
            app = record
        assets[name] = feed.identity((directory/name).read_bytes())
    app.pop('channel')
    channel = 'beta' if '-' in app['version'] else 'stable'
    tag = 'v'+app['version']
    now = int(time.time())
    metadata = dict(format=1, channel=channel, tag=tag, app=app, assets=assets,
                    expires=now+days*86400, helper=feed.VERSION, minimumHelper=minimum)
    payload = json.dumps(metadata,sort_keys=True,separators=(',',':')).encode()
    encode = lambda data: base64.b64encode(data).decode('ascii')
    raw = json.dumps(dict(payload=encode(payload),signature=encode(key.sign(payload)))).encode()
    public = key.public_key().public_bytes_raw()
    feed.verified(raw,public,channel,tag,now)
    with (directory/'Oboe-signed.json').open('xb') as output:
        output.write(raw)
    return tag, encode(public)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    parser.add_argument('encrypted_pem',type=Path)
    parser.add_argument('--minimum',default=feed.VERSION)
    parser.add_argument('--days',type=int,default=90)
    args = parser.parse_args()
    private = load_pem_private_key(args.encrypted_pem.read_bytes(),getpass().encode())
    print(*sign(args.directory,private,args.minimum,args.days))
