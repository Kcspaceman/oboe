"""Opt-in checks shared by the local dashboard and Windows tray."""
import json
import re
import threading
import time
from pathlib import Path

import oboe_updates as local
from helper_state import VERSION
from release_feed import read_asset, version

PERIOD = 3 * 86400
STATE = 'update-checks.json'


def app_version(value):
    match = re.fullmatch(r'(\d+)\.(\d+)\.(\d+)(?:-(beta|rc)\.(\d+)(?:\.(\d+))?)?', value)
    if match:
        a,b,c,kind,d,e = match.groups()
        return (int(a),int(b),int(c),{None:2,'rc':1,'beta':0}[kind],int(d or 0),int(e or 0))


def github_release():
    """Read public version information only. Never use a URL from the response."""
    url = 'https://api.github.com/repos/Kcspaceman/oboe/releases/latest'
    data = json.loads(read_asset(url, 512*1024, 8))
    match = re.fullmatch(r'v([0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4})', data['tag_name'])
    if not match or data['draft'] is not False or data['prerelease'] is not False:
        raise ValueError('Expected a stable release')
    assets = {a['name'] for a in data['assets'] if a['state']=='uploaded'}
    if 'Oboe.pkg' not in assets:
        raise ValueError('Release has no Newton package')
    result = {'app':match[1]}
    helper = re.search(r'\bOboe Helper ([0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4})(?![0-9.-])',
                       (data.get('name') or '')+'\n'+(data.get('body') or ''))
    if helper and 'Oboe-helper-Windows.zip' in assets:
        result['helper'] = helper[1]
    return result


class Alerts:
    def __init__(self, home, folder, feed, clients, notify=None, lookup=None):
        self.lookup = lookup
        self.home, self.folder, self.feed = Path(home), folder, feed
        self.clients, self.notify = clients, notify
        self.lock = threading.RLock()
        self.checking = threading.Lock()
        self.wake = threading.Event()
        self.path = self.home / STATE
        self.result = dict(status='unchecked')
        self.settings = dict(enabled=False,last=0,app='',helper='')
        try:
            saved = json.loads(local.read_limit(self.path,1024))
            if (type(saved['enabled']) is bool and type(saved['last']) is int
                    and all(isinstance(saved[k],str) for k in ('app','helper'))):
                self.settings = {k:saved[k] for k in self.settings}
        except (OSError,KeyError,TypeError,ValueError):
            pass

    def save(self, **changes):
        updated = dict(self.settings, **changes)
        local.atomic_write(self.path,json.dumps(updated).encode())
        self.settings = updated

    def set_enabled(self, enabled):
        with self.lock:
            self.save(enabled=enabled)
            self.wake.set()
        return self.info()

    def info(self):
        with self.lock:
            return dict(self.result,channel=self.feed.channel if self.feed else 'private',
                        automatic=self.settings['enabled'],last=self.settings['last'],
                        tray=bool(self.notify))

    def read(self):
        if self.feed:
            self.feed.refresh(True)
            return self.feed.info()
        fields = local.check(self.folder,0).decode('ascii').split('\t')
        result = dict(status=fields[1])
        if fields[1]=='available':
            result.update(version=fields[3],bytes=int(fields[4]),notes=fields[6])
        if self.folder:
            try:
                # A private folder may advertise a version, never an installer.
                helper = json.loads(local.read_limit(self.folder/'Oboe-helper.build.json',16384))['version']
                if version(helper)>version(VERSION):
                    result.update(helper=helper,upgrade=True)
            except (OSError,ValueError,TypeError,KeyError):
                pass
        return result

    def newer_app(self, offered):
        target = app_version(offered)
        if not target:
            return False
        known = [app_version(c['version']) for c in self.clients() if c['version']]
        known = [v for v in known if v]
        if not known:
            try:
                if (self.home/'releases'/local.LATEST).is_file():
                    current = local.load(self.home/'releases',local.LATEST)
                else:
                    current = json.loads(local.read_limit(self.home/'newton/tntk/release.json',2048))
                known = [app_version(current['version'])]
            except (OSError,ValueError,KeyError,TypeError):
                return False
        return any(v and v < target for v in known)

    def check(self, automatic=False):
        with self.checking:
            now = int(time.time())
            with self.lock:
                elapsed = now-self.settings['last']
                if automatic and (not self.settings['enabled'] or
                                  (self.settings['last'] and 0<=elapsed<PERIOD)):
                    return self.info()
            result = self.read()
            app = result.get('version','')
            helper = result.get('helper') if result.get('upgrade') else None
            if self.lookup and not self.feed:
                try:
                    published = self.lookup()
                    result['github'] = published
                    if app_version(published['app']) > (app_version(app) or ()):
                        app = published['app']
                    if 'helper' in published and version(published['helper']) > version(helper or VERSION):
                        helper = published['helper']
                except (OSError,ValueError,TypeError,KeyError,AttributeError):
                    result['github'] = None
            newer = self.newer_app(app)
            with self.lock:
                self.result = result
                changes = dict(last=now)
                notices = []
                if automatic and self.settings['enabled'] and self.notify:
                    if newer and app != self.settings['app']:
                        notices.append('Oboe '+app)
                        changes['app'] = app
                    if helper and helper != self.settings['helper']:
                        notices.append('Oboe Helper '+helper)
                        changes['helper'] = helper
                try:
                    self.save(**changes)
                except OSError:
                    self.settings.update(changes)
                if notices:
                    self.notify(' and '.join(notices))
                return self.info()

    def start(self):
        def run():
            while True:
                self.wake.clear()
                try:
                    self.check(True)
                except Exception:
                    print('Scheduled update check failed',flush=True)
                self.wake.wait(60)
        threading.Thread(target=run,daemon=True).start()
