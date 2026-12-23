"""Optional capture adapter. Each capture owns an isolated, disposable browser."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
from collections import OrderedDict

from fetch_document import validate_url
from oboe_limits import IMAGE_WIDTH, PREVIEW_WIDTH, PREVIEW_HEIGHT, PREVIEW_SECONDS


class PreviewError(ValueError):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


class PreviewRenderer:
    def __init__(self, enabled=False):
        self.lock = threading.Lock()
        self.cache_lock=threading.Lock()
        self.cache=OrderedDict()
        self.worker = Path(__file__).with_name('preview_worker.py')
        self.available = False
        self.reason = 'Preview is disabled. Start the helper with --preview to enable it.'
        if enabled:
            try:
                result = subprocess.run([sys.executable, str(self.worker), '--check'],
                                        capture_output=True, timeout=10,
                                        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                self.available = result.returncode == 0
                self.reason = '' if self.available else result.stderr.decode(errors='replace')[-240:]
            except (OSError, subprocess.TimeoutExpired) as exc:
                self.reason = str(exc)

    def warm(self,url,width,height,session):
        if not session or not self.available: return
        key=(session,url,width,height)
        with self.cache_lock:
            now=time.monotonic()
            self.cache=OrderedDict((k,v) for k,v in self.cache.items() if now-v['time']<600)
            if key in self.cache or self.lock.locked(): return
            item=dict(time=now,event=threading.Event(),body=None,error=None)
            self.cache[key]=item
            while len(self.cache)>8: self.cache.popitem(last=False)
        def work():
            try: item['body']=self.capture(url,width,height)
            except (OSError,ValueError) as exc: item['error']=exc
            finally: item['event'].set()
        threading.Thread(target=work,daemon=True).start()

    def for_session(self,url,width,height,session):
        key=(session,url,width,height)
        with self.cache_lock: item=self.cache.get(key)
        if item and time.monotonic()-item['time']<600:
            if not item['event'].wait(PREVIEW_SECONDS+1): raise PreviewError('Preview is still rendering. Try again.',504)
            if item['body'] is not None: return item['body']
            with self.cache_lock: self.cache.pop(key,None)
        body=self.capture(url,width,height)
        with self.cache_lock:
            event=threading.Event();event.set()
            self.cache[key]=dict(time=time.monotonic(),event=event,body=body,error=None)
            while len(self.cache)>8: self.cache.popitem(last=False)
        return body

    def status(self):
        return dict(available=self.available, reason=self.reason,
                    seconds=PREVIEW_SECONDS, concurrency=1, sourceScale=4, busy=self.lock.locked())

    def capture(self, url, width, height):
        validate_url(url)
        if not 1 <= width <= PREVIEW_WIDTH or not 1 <= height <= PREVIEW_HEIGHT:
            raise PreviewError('Invalid preview viewport', 400)
        if not self.available:
            raise PreviewError(self.reason or 'Preview renderer unavailable', 503)
        if not self.lock.acquire(blocking=False):
            raise PreviewError('Another preview is being captured. Try again shortly.', 503)
        process = None
        try:
            options = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if os.name == 'nt':
                options['creationflags'] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
            else:
                options['start_new_session'] = True
            process = subprocess.Popen([sys.executable, str(self.worker)], **options)
            try:
                output, error = process.communicate(json.dumps(dict(url=url, width=width, height=height)).encode(),
                                                    timeout=PREVIEW_SECONDS)
            except subprocess.TimeoutExpired:
                if os.name == 'nt':
                    subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                                   capture_output=True, timeout=5,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
                else:
                    os.killpg(process.pid, signal.SIGKILL)
                process.kill()
                process.communicate(timeout=5)
                raise PreviewError('Preview capture timed out', 504)
            if process.returncode or not output.startswith(b'OBI2'):
                detail=error.decode(errors='replace')[-240:] or 'Preview capture failed'
                if 'Timeout' in detail or 'timed out' in detail: raise PreviewError('Preview capture timed out. Try again.',504)
                raise PreviewError(detail)
            if len(output) > 10 + ((width+7)//8)*4*height:
                raise PreviewError('Preview output exceeds bitmap limit')
            return output
        finally:
            self.lock.release()
