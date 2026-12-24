"""Thread-safe, bounded operational measurements for one helper process."""
from collections import deque
import threading
import re
import time
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
from oboe_limits import NEWTON_RECENT_SECONDS

def public_url(value, depth=0):
    try:
        p=urlsplit(value)
        query=urlencode([(k, '[redacted]' if any(s in k.lower() for s in ('token','password','passwd','secret','auth','cookie','key','code','prompt','nonce')) else public_url(v,depth+1) if depth<2 and v.startswith(('http://','https://')) else v) for k,v in parse_qsl(p.query,keep_blank_values=True)])
        host=p.netloc.rsplit('@',1)[-1]
        return urlunsplit((p.scheme,host,p.path,query,''))
    except ValueError: return '[invalid URL]'

VERSION = '0.10.4'


class HelperState:
    def __init__(self):
        self.started = time.monotonic()
        self.lock = threading.Lock()
        self.active = 0
        self.counts = {kind: {'ok': 0, 'failed': 0} for kind in ('fetch', 'image', 'preview', 'download')}
        self.recent = deque(maxlen=50)
        self.source_bytes = self.image_bytes = self.returned_bytes = 0
        self.total_ms = 0
        self.completed = 0
        self.newtons = {}
        self.imageFailures = {}

    def newton_contact(self, address, version=""):
        with self.lock:
            first = address not in self.newtons
            self.newtons[address] = (time.monotonic(), version or self.newtons.get(address, (0, ""))[1])
            if len(self.newtons) > 16:
                del self.newtons[min(self.newtons, key=self.newtons.get)]
            return first

    def begin(self):
        with self.lock:
            self.active += 1
        return time.monotonic()

    def finish(self, started, kind, url, ok, error='', original=0, returned=0):
        elapsed = round((time.monotonic() - started) * 1000, 1)
        with self.lock:
            self.active -= 1
            self.counts[kind]['ok' if ok else 'failed'] += 1
            self.total_ms += elapsed
            self.completed += 1
            self.returned_bytes += returned
            if kind == 'image':
                self.source_bytes += original
                self.image_bytes += returned
                if not ok:
                    detail = str(error).lower()
                    category = next((name for name, tokens in (
                        ('format', ('unsupported image', 'identify image')),
                        ('limit', ('limit','exceed','too large')),
                        ('timeout', ('timeout','timed out','deadline')),
                        ('upstream', ('http error','forbidden')),
                        ('connection', ('connect','disconnected','reset')),
                    ) if any(token in detail for token in tokens)), 'other')
                    self.imageFailures[category] = self.imageFailures.get(category,0)+1
            self.recent.appendleft(dict(kind=kind, ok=ok, milliseconds=elapsed))

    def embedded_image(self, original, returned):
        with self.lock:
            self.counts['image']['ok' if returned else 'failed'] += 1
            self.source_bytes += original
            self.image_bytes += returned

    def snapshot(self):
        with self.lock:
            total = self.completed
            return dict(version=VERSION, imageFailures=dict(self.imageFailures), uptimeSeconds=round(time.monotonic()-self.started),
                        activeRequests=self.active, newtonRecentSeconds=NEWTON_RECENT_SECONDS, newtonClients=[dict(address=ip, version=version, secondsAgo=round(time.monotonic()-seen)) for ip, (seen, version) in self.newtons.items()], counts={k: dict(v) for k, v in self.counts.items()},
                        meanMilliseconds=round(self.total_ms / total, 1) if total else 0,
                        imageSourceBytes=self.source_bytes, imageReturnedBytes=self.image_bytes,
                        returnedBytes=self.returned_bytes, recent=list(self.recent))
