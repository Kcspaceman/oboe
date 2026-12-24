"""Publisher-signed GitHub releases. No repository, key or URL from a client."""
import base64
import hashlib
import io
import json
import re
import shutil
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request

import oboe_updates as local
from helper_state import VERSION

WINDOWS = 'Oboe-helper-Windows.zip'
SOURCE = 'Oboe-helper.zip'
PACKAGE = 'Oboe.pkg'
CONFIG = 'oboe-publisher.json'
MAX_ARCHIVE = 96 * 1024 * 1024
MAX_META = 16384


def trusted(url):
    p = urlsplit(url)
    if p.scheme != 'https' or p.netloc not in {
        'api.github.com','github.com','release-assets.githubusercontent.com',
        'objects.githubusercontent.com','github-releases.githubusercontent.com'
    }:
        raise ValueError('Unsupported release host')


class AssetRedirect(HTTPRedirectHandler):
    max_redirections = 4
    def redirect_request(self, req, fp, code, msg, headers, url):
        trusted(url)
        return super().redirect_request(req, fp, code, msg, headers, url)


def read_asset(url, limit, timeout):
    trusted(url)
    req = Request(url, headers={'User-Agent':'Oboe-Helper/'+VERSION})
    opener = build_opener(ProxyHandler({}), AssetRedirect())
    deadline = time.monotonic() + timeout
    data = bytearray()
    with opener.open(req, timeout=timeout) as stream:
        while len(data) <= limit:
            part = stream.read1(min(65536,limit+1-len(data)))
            if time.monotonic() > deadline:
                raise TimeoutError()
            if not part:
                return bytes(data)
            data.extend(part)
    raise ValueError('Release asset too large')


def identity(data):
    return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())


def version(value):
    if not re.fullmatch(r'\d{1,4}\.\d{1,4}\.\d{1,4}',value):
        raise ValueError('Invalid helper version')
    return tuple(map(int,value.split('.')))


def verified(raw, key, channel, tag, now):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    outer = json.loads(raw)
    payload = base64.b64decode(outer['payload'],validate=True)
    Ed25519PublicKey.from_public_bytes(key).verify(base64.b64decode(outer['signature'],validate=True),payload)
    m = json.loads(payload)
    if (m['channel']!=channel or m['tag']!=tag or m['format']!=1 or
            type(m['expires']) is not int or m['expires']<=now):
        raise ValueError('Wrong channel, release or expiry')
    app=m['app']
    local.manifest_fields(dict(app,channel='private'))
    if tag!='v'+app['version'] or ('-' in app['version'])!=(channel=='beta'):
        raise ValueError('Version mismatch')
    if version(m['helper']) < version(m['minimumHelper']):
        raise local.Incompatible('Helper version mismatch')
    for name in (WINDOWS,SOURCE):
        item=m['assets'][name]
        if (type(item['bytes']) is not int or not 0<item['bytes']<=MAX_ARCHIVE or
                not re.fullmatch('[0-9a-f]{64}',item['sha256'])):
            raise ValueError('Invalid archive')
    return m


class Feed:
    def __init__(self, root, fetch=read_asset):
        self.root=Path(root)
        self.fetch=fetch
        self.lock=threading.Lock()
        self.config=json.loads(local.read_limit(self.root/CONFIG,2048))
        self.repo=self.config['repository']
        if not re.fullmatch(r'[\w-]+/[\w-][\w.-]*',self.repo,re.ASCII):
            raise ValueError('Invalid repository')
        self.channel=self.config.get('channel','stable')
        if self.channel not in ('stable','beta'):
            raise ValueError('Unknown channel')
        self.key=base64.b64decode(self.config['publicKey'],validate=True)
        if len(self.key)!=32:
            raise ValueError('Expected Ed25519 publisher key')
        self.cache=self.root/'verified-releases'/self.channel
        self.cache.mkdir(parents=True,exist_ok=True)
        self.offer=None
        self.status='unchecked'
        self.last=0

    def base(self,tag):
        return f'https://github.com/{self.repo}/releases/download/{tag}/'

    def refresh(self, force=False):
        with self.lock:
            now=int(time.time())
            if not force and 0<=now-self.last<60 and (not self.offer or now<self.offer['expires']):
                return
            self.last=now
            self.offer=None
            self.status='unavailable'
            try:
                index=json.loads(self.fetch(f'https://api.github.com/repos/{self.repo}/releases?per_page=30',2097152,4))
                tags=[r['tag_name'] for r in index if not r['draft'] and
                      r['prerelease']==(self.channel=='beta') and
                      re.fullmatch(r'v\d+\.\d+\.\d+(?:-(?:beta|rc)\.\d+(?:\.\d+)?)?',r['tag_name'])]
                if not tags:
                    return
                tag=tags[0]
                raw=self.fetch(self.base(tag)+'Oboe-signed.json',MAX_META,4)
                m=verified(raw,self.key,self.channel,tag,now)
                app=m['app']
                number=app['releaseNumber']
                pin=self.cache/'highest.json'
                mark=[number,hashlib.sha256(raw).hexdigest()]
                bundled=self.root/'releases'/local.LATEST
                if bundled.exists() and number<local.load(bundled.parent,local.LATEST)['releaseNumber']:
                    raise ValueError('Older than installed bundle')
                if pin.exists():
                    old=json.loads(local.read_limit(pin,256))
                    if number<old[0] or (number==old[0] and mark!=old):
                        raise ValueError('Rollback or release replacement')
                if not pin.exists() or mark!=old:
                    local.atomic_write(pin,json.dumps(mark).encode())
                if m.get('withdrawn') is True:
                    return
                if version(VERSION)<version(m['minimumHelper']):
                    self.offer=m
                    self.status='helper'
                    return
                path=self.cache/f'Oboe-update-{number}.pkg'
                body=local.read_limit(path,app['bytes']) if path.exists() else b''
                if identity(body)!=dict(bytes=app['bytes'],sha256=app['sha256']):
                    body=self.fetch(self.base(tag)+PACKAGE,app['bytes'],4)
                local.publish(self.cache,app,body)
                self.offer=m
                self.status='available'
            except local.Incompatible:
                self.status='incompatible'
            except Exception:
                # Never turn a failed check into an up-to-date response.
                self.status='unavailable'

    def check(self, installed, force=False):
        self.refresh(force)
        with self.lock:
            if self.status!='available':
                return ('OBUPDATE1\t'+self.status).encode()
            if local.load(self.cache,local.LATEST)!=dict(self.offer['app'],channel='private'):
                return b'OBUPDATE1\tunavailable'
            return local.check(self.cache,installed)

    def download(self,number,digest):
        self.refresh(True)
        with self.lock:
            if self.status!='available' or self.offer['app']['releaseNumber']!=number:
                raise ValueError('Offer expired or withdrawn')
            body=local.download(self.cache,number,digest)
            if identity(body)['sha256']!=self.offer['app']['sha256']:
                raise ValueError('Signed digest changed')
            return body

    def info(self):
        with self.lock:
            result=dict(channel=self.channel,status=self.status,last=self.last,daily=self.daily())
            if self.offer:
                m=self.offer
                name=WINDOWS if (self.root/'Oboe Helper.exe').exists() else SOURCE
                result.update(helper=m['helper'],helperBytes=m['assets'][name]['bytes'],
                              upgrade=version(m['helper'])>version(VERSION),notes=m['app']['notes'],
                              version=m['app']['version'],bytes=m['app']['bytes'],tag=m['tag'])
            return result

    def daily(self):
        return (self.root/'daily.enabled').is_file()

    def schedule(self):
        def run():
            while True:
                if self.daily() and time.time()-self.last>=86400:
                    self.refresh()
                time.sleep(60)
        threading.Thread(target=run,daemon=True).start()

    def stage(self, tag):
        self.refresh(True)
        with self.lock:
            m=self.offer
            if not m or m['tag']!=tag or version(m['helper'])<=version(VERSION):
                raise ValueError('Check again before updating')
        windows=(self.root/'Oboe Helper.exe').is_file()
        name=WINDOWS if windows else SOURCE
        asset=m['assets'][name]
        body=self.fetch(self.base(tag)+name,asset['bytes'],120)
        if identity(body)!=asset or time.time()>=m['expires']:
            raise ValueError('Archive verification failed')
        directory=Path(tempfile.mkdtemp(prefix='Oboe-'+tag+'-',dir=self.root.parent))
        try:
            with zipfile.ZipFile(io.BytesIO(body)) as z:
                if sum(i.file_size for i in z.infolist())>512*1024*1024:
                    raise ValueError('Archive exceeds extraction budget')
                for entry in z.namelist():
                    if not entry.startswith('Oboe-helper/') or '..' in entry.split('/') or '\\' in entry or ':' in entry:
                        raise ValueError('Unexpected archive path')
                z.extractall(directory)
            dest=directory/'Oboe-helper'
            if windows and not (dest/'Oboe Helper.exe').is_file():
                raise ValueError('Missing tray app')
            app=m['app']
            if local.load(dest/'releases',local.LATEST)!=dict(app,channel='private'):
                raise ValueError('Mismatched bundled package')
            data=local.verified_package(dest/'releases',app)
            import subprocess, sys
            runtime=dest/'runtime/python.exe' if windows else sys.executable
            probe=subprocess.run([runtime,'-B','-c','import serve_oboe_helper, helper_state; print(helper_state.VERSION)'],
                                 cwd=dest/'tooling/scripts',stdin=subprocess.DEVNULL,capture_output=True,timeout=45,check=True,
                                 creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if probe.stdout.strip()!=m['helper'].encode():
                raise ValueError('Helper version check failed')
            (dest/"verified-releases"/self.channel).mkdir(parents=True,exist_ok=True)
            local.publish(dest/'verified-releases'/self.channel,app,data)
            for file in (CONFIG,'daily.enabled','oboe-intranet.txt','previews.enabled'):
                if (self.root/file).is_file():
                    shutil.copyfile(self.root/file,dest/file)
            with self.lock:
                if self.offer!=m:
                    raise ValueError('Offer changed')
                shutil.copyfile(self.cache/'highest.json',dest/'verified-releases'/self.channel/'highest.json')
            return dest
        except Exception:
            shutil.rmtree(directory)
            raise
