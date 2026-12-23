"""Bounded real-dimension selection and fallback; originals never leave the PC."""
from concurrent.futures import wait, ThreadPoolExecutor, TimeoutError as FutureTimeout
from copy import deepcopy
from collections import OrderedDict
import io
import http.client
import re
import threading
import time
from secrets import token_hex
from PIL import Image, ImageFile
from fetch_document import fetch_bytes, image_bytes
from oboe_limits import HELPER_IMAGE_BYTES, HELPER_IMAGE_SOURCE_PIXELS, HELPER_IMAGE_PREPARE_SECONDS, HELPER_IMAGE_PROBE_SECONDS, HELPER_IMAGE_CANDIDATES
from oboe_limits import HELPER_INLINE_IMAGE_MS, HELPER_IMAGE_JOBS, HELPER_IMAGE_JOB_RESULTS, HELPER_IMAGE_JOB_TTL

USELESS=re.compile(r'(?:\b|[_/.-])(?:icon|avatar|spacer|tracking|tracker|pixel|emoji|tts)(?:\b|[_/.-])|text[ -]?to[ -]?speech',re.I)
_measure_pool=ThreadPoolExecutor(max_workers=3)

class ImageSelection:
    def __init__(self): self.lock=threading.Lock();self.alternates=OrderedDict()
    def candidates(self,doc, *, in_order=False):
        items=doc.get('metadata',{}).get('imageCandidates',[])
        if not items: items=([doc['selectedImage']] if doc.get('selectedImage') else [])+doc.get('alternateImages',[])
        seen=set();good=[]
        for i,item in enumerate(items):
            src=item.get('src','');w,h=item.get('width') or 0,item.get('height') or 0
            if not src.startswith(('http://','https://')) or src in seen: continue
            seen.add(src)
            if USELESS.search(item.get('alt','')+' '+src): continue
            if (w and w<24) or (h and h<24) or (w and h and w*h<2304): continue
            good.append({**item,'order':item.get('order',i)})
        if in_order:
            # A large ad or footer further down must not displace the lead photograph.
            return [im for im in good if not re.search(r'[.](?:svg|ico)(?:[?#]|$)',im['src'],re.I)]
        # Bound probes; declared area only orders probes, actual dimensions select.
        return sorted(good,key=lambda c:((c.get('width') or 0)*(c.get('height') or 0),-c['order']),reverse=True)[:HELPER_IMAGE_CANDIDATES]
    def measure(self, pictures):
        # One shared deadline for the first screen. Never stall a page for
        # every later image or download originals to the device.
        missing=[p for p in pictures[:3] if not (p.get('width') and p.get('height'))]
        if not missing:return
        deadline=time.monotonic()+0.65
        futures={_measure_pool.submit(self.probe,p,deadline):p for p in missing}
        done,pending=wait(futures,timeout=max(0,deadline-time.monotonic()))
        for future in pending:future.cancel()
        for future in done:
            if not future.exception() and future.result():
                result,_=future.result()
                futures[future].update(width=result["width"],height=result["height"])

    def probe(self,item,deadline=None):
        try:
            remaining=HELPER_IMAGE_PROBE_SECONDS if deadline is None else min(HELPER_IMAGE_PROBE_SECONDS,deadline-time.monotonic())
            if remaining<=0:return None
            data,final,headers=fetch_bytes(item['src'],65536,allow_partial=True,seconds=remaining)
            parser=ImageFile.Parser();parser.feed(data)
            im=parser.image
            if im is None or im.format not in {'GIF','PNG','JPEG','WEBP'}: return None
            w,h=im.size
            if min(w,h)<24 or w*h<2304 or w*h>HELPER_IMAGE_SOURCE_PIXELS: return None
            return ({**item,'src':final,'width':w,'height':h,'format':im.format.lower(),'storageRef':final},
                    data if not headers.get('X-Oboe-Partial') else None)
        except (OSError,ValueError,http.client.HTTPException,Image.DecompressionBombError): return None
    def render(self,doc,width,height,candidates=None):
        if candidates is None: candidates=self.candidates(doc)
        if not candidates:
            doc['selectedImage']=None;doc.pop('alternateImages',None);return b''
        deadline=time.monotonic()+HELPER_IMAGE_PREPARE_SECONDS
        with ThreadPoolExecutor(max_workers=4) as pool:
            found=[x for x in pool.map(lambda item:self.probe(item,deadline),candidates) if x]
        found.sort(key=lambda x:(x[0]['width']*x[0]['height'],-x[0]['order']),reverse=True)
        last='No usable image was available.'
        for selected,data in found:
            try:
                if data is None and time.monotonic()>=deadline: break
                if data is None: data,_,_=fetch_bytes(selected['src'],HELPER_IMAGE_BYTES,seconds=min(8,deadline-time.monotonic()))
                raster=image_bytes(data,width,height,reading=True) if doc.get('metadata',{}).get('readingRaster') else image_bytes(data,width,height)
                doc.setdefault('metadata',{})['imageSourceBytes']=len(data)
                doc['selectedImage']=selected;doc.pop('alternateImages',None)
                area=selected['width']*selected['height']
                # Only offer peers within 25% in pixel area in the manual picker.
                # Keep all viable candidates below for failed-download fallback.
                ties=[x[0] for x in found if x[0]['src']!=selected['src']
                      and area*3<=x[0]['width']*x[0]['height']*4
                      and x[0]['width']*x[0]['height']*4<=area*5]
                if ties: doc['alternateImages']=ties[:8]
                with self.lock:
                    self.alternates[selected['src']]=[x[0] for x in found if x[0]['src']!=selected['src']]
                    while len(self.alternates)>64: self.alternates.popitem(last=False)
                return raster
            except (OSError,ValueError,http.client.HTTPException,Image.DecompressionBombError) as exc: last=str(exc)
        doc['imageState']='error';doc['imageMessage']='Image unavailable. Tap Retry.'
        doc.setdefault('warnings',[]).append(last[:180])
        return b''
    def remember(self,doc):
        selected=doc.get('selectedImage')
        if not selected:return
        alternatives=[c for c in self.candidates(doc) if c['src']!=selected['src']]
        with self.lock:
            if selected['src'] not in self.alternates:self.alternates[selected['src']]=alternatives
            while len(self.alternates)>64:self.alternates.popitem(last=False)

    def retry(self,url,width,height):
        with self.lock: alternatives=deepcopy(self.alternates.get(url,[]))
        last=None;deadline=time.monotonic()+HELPER_IMAGE_PREPARE_SECONDS
        for candidate in [{'src':url}]+alternatives:
            try:
                remaining=deadline-time.monotonic()
                if remaining<=0:break
                data,_,_=fetch_bytes(candidate['src'],HELPER_IMAGE_BYTES,seconds=min(8,remaining))
                return image_bytes(data,width,height),len(data)
            except (OSError,ValueError,http.client.HTTPException,Image.DecompressionBombError) as exc: last=exc
        raise ValueError(str(last) if last else 'Image unavailable') from last


class ImageJobs:
    """Bounded, short-lived helper work. Only image data survives the first response."""
    def __init__(self, selection):
        self.selection = selection
        self.lock = threading.Lock()
        self.items = OrderedDict()
        self.pool = ThreadPoolExecutor(max_workers=HELPER_IMAGE_JOBS)

    def prepare(self, doc, width, height, owner):
        candidates = self.selection.candidates(doc)
        if not candidates:
            doc['selectedImage'] = None
            doc.pop('alternateImages', None)
            return b''
        work = dict(title='', sourceURL=doc['sourceURL'], canonicalURL=doc['canonicalURL'],
                    status='ok', fetchMode='helper', blocks=[], links=[], forms=[], warnings=[],
                    selectedImage=dict(doc['selectedImage']), metadata={'readingRaster':doc.get('metadata',{}).get('readingRaster')})
        with self.lock:
            now = time.monotonic()
            for token, (_, started, future) in list(self.items.items()):
                if future.done() and now-started >= HELPER_IMAGE_JOB_TTL:
                    del self.items[token]
            if sum(not future.done() for _, _, future in self.items.values()) >= HELPER_IMAGE_JOBS:
                doc.update(imageState='error', imageMessage='Helper is busy. Tap Retry.')
                return b''
            while len(self.items) >= HELPER_IMAGE_JOB_RESULTS:
                del self.items[next(token for token, (_, _, job) in self.items.items() if job.done())]
            token = token_hex(16)
            future = self.pool.submit(self.run, work, width, height, candidates)
            self.items[token] = owner, now, future
        try:
            work, raster = future.result(timeout=HELPER_INLINE_IMAGE_MS/1000)
        except FutureTimeout:
            doc['selectedImage'] = {**doc['selectedImage'], 'storageRef': 'oboe-image:'+token}
            doc.pop('alternateImages', None)
            return b''
        with self.lock:
            self.items.pop(token, None)
        doc['selectedImage'] = work['selectedImage']
        doc.pop('alternateImages', None)
        for key in ('alternateImages', 'imageState', 'imageMessage'):
            if key in work: doc[key] = work[key]
        doc['warnings'].extend(work['warnings'])
        doc.setdefault('metadata', {})['imageSourceBytes'] = work['metadata'].get('imageSourceBytes', 0)
        return raster

    def run(self, work, width, height, candidates):
        try:
            return work, self.selection.render(work, width, height, candidates)
        except Exception:
            work.update(imageState='error', imageMessage='Unable to prepare this image. Tap Retry.')
            return work, b''

    def result(self, token, owner):
        with self.lock:
            item = self.items.get(token)
        if not item or item[0] != owner or time.monotonic()-item[1] >= HELPER_IMAGE_JOB_TTL:
            raise ValueError('Image preparation expired. Tap Retry.')
        try:
            return item[2].result(timeout=HELPER_IMAGE_PREPARE_SECONDS+1)
        except FutureTimeout as exc:
            raise ValueError('Image preparation timed out. Tap Retry.') from exc
