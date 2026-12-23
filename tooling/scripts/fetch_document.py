"""Bounded HTTP/HTTPS fetch and grayscale conversion for the Oboe helper."""
from __future__ import annotations
import io
import network_policy
import os
import re
import http.client
import struct
import time
import zlib
import urllib.error
import urllib.request
from urllib.parse import urljoin, urlsplit, parse_qs, urlencode
from oboe_limits import *
from reduce_fixture import NewtonIRParser
from helper_user_agent import http_user_agent

ARS_NEWS_FEED = 'https://feeds.arstechnica.com/arstechnica/index'
ARS_HOSTS = {'arstechnica.com', 'www.arstechnica.com'}

class Redirects(urllib.request.HTTPRedirectHandler):
    def __init__(self, deadline=None):
        super().__init__(); self.deadline=deadline
    max_redirections = REDIRECTS
    max_repeats = REDIRECTS
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_url(newurl)
        if self.deadline is not None:
            remaining=self.deadline-time.monotonic()
            if remaining<=0: raise TimeoutError('Request deadline exceeded during redirects')
            req.timeout=remaining
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def validate_url(url):
    p=urlsplit(url)
    if p.scheme not in {'http','https'} or not p.hostname or p.username or p.password:
        raise ValueError('Only HTTP(S) URLs without credentials are supported')
    network_policy.check(url)
    return url


class CheckedConnection:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if os.environ.get('OBOE_RESTRICT_NETWORK') == '1':
            self._create_connection = network_policy.connect


class HTTP(CheckedConnection, http.client.HTTPConnection):
    pass


class HTTPS(CheckedConnection, http.client.HTTPSConnection):
    pass


class HTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(HTTP, req)


class HTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(HTTPS, req, context=self._context)


def fetch_bytes(url, limit, allow_partial=False, document_probe=False, seconds=REQUEST_SECONDS):
    validate_url(url);deadline=time.monotonic()+seconds
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),HTTPHandler(),HTTPSHandler(),Redirects(deadline))
    req=urllib.request.Request(url, headers={'User-Agent':http_user_agent(),'Accept':'text/html, application/xhtml+xml, text/plain;q=0.9, image/gif, image/png, image/jpeg, */*;q=0.1','Accept-Encoding':'identity','Accept-Language':'en-US,en;q=0.8'})
    with opener.open(req,timeout=seconds) as response:
        if document_probe and (response.headers.get_content_type().startswith('image/') or response.headers.get_content_type().startswith('application/x-newton') or urlsplit(response.geturl()).path.lower().endswith('.pkg')):
            return b'', response.geturl(), response.headers
        size=response.headers.get('Content-Length')
        if size and (int(size)<0 or (int(size)>limit and not allow_partial)): raise ValueError('Response exceeds byte limit')
        data=bytearray()
        while True:
            if response.fp is None: break
            if time.monotonic()>=deadline: raise TimeoutError('Request deadline exceeded')
            # read1 returns after one network read. A peer cannot extend the
            # overall budget by trickling bytes into a multi-read .read().
            remaining=deadline-time.monotonic()
            if remaining<=0: raise TimeoutError('Request deadline exceeded')
            response.fp.raw._sock.settimeout(remaining)
            chunk=response.read1(min(4096,limit+1-len(data)))
            if not chunk: break
            data.extend(chunk)
            if len(data)>limit:
                if allow_partial:
                    response.headers['X-Oboe-Partial'] = 'byte-limit'
                    del data[limit:]
                    break
                raise ValueError('Response exceeds byte limit')
        if size and len(data)!=int(size) and not response.headers.get('X-Oboe-Partial'): raise ValueError('Truncated response')
        return bytes(data),response.geturl(),response.headers

def decode_document_body(data, headers):
    encoding=(headers.get('Content-Encoding') or 'identity').strip().lower()
    if encoding in {'','identity'}: return data
    if encoding not in {'gzip','x-gzip','deflate'}:
        raise ValueError('Unsupported page content encoding: '+encoding)
    window=31 if encoding in {'gzip','x-gzip'} else 15
    try:
        decoder=zlib.decompressobj(window)
        decoded=decoder.decompress(data,HELPER_DOCUMENT_BYTES+1)
    except zlib.error:
        if encoding!='deflate': raise ValueError('Damaged compressed page')
        decoder=zlib.decompressobj(-15)
        try: decoded=decoder.decompress(data,HELPER_DOCUMENT_BYTES+1)
        except zlib.error as exc: raise ValueError('Damaged compressed page') from exc
    if len(decoded)>HELPER_DOCUMENT_BYTES:
        headers['X-Oboe-Partial']='expanded-byte-limit'
        return decoded[:HELPER_DOCUMENT_BYTES]
    if not decoder.eof and not headers.get('X-Oboe-Partial'):
        raise ValueError('Truncated compressed page')
    return decoded

def error_document(url,status,message):
    return {'version':2,'sourceURL':url,'canonicalURL':url,'status':status,'fetchMode':'helper',
            'title':'Unable to open page','blocks':[{'id':'b1','kind':'paragraph','text':message,'styleHints':['body'],'linkRefs':[]}],
            'links':[],'forms':[],'selectedImage':None,'metadata':{},'warnings':[message]}


def search_error_document(url, message):
    """Keep the user's query usable when Google requires an interactive challenge.

    Never solve/skip a challenge, silently change search engines or show a blank
    success page. The alternative is a normal user-selected public GET link.
    """
    route=urlsplit(url)
    if route.hostname not in {'google.com','www.google.com'} or route.path!='/search':
        return error_document(url,'networkError',message)
    query=parse_qs(route.query).get('q',[''])[0]
    from html import escape
    html=('<title>Google search unavailable</title><p>'+escape(message)+'</p>'
          '<form action="https://www.google.com/search"><input name="q" value="'+escape(query,quote=True)+'">'
          '<input type="submit" value="Retry Google"></form><p><a href="https://lite.duckduckgo.com/lite/?'+
          escape(urlencode({'q':query}),quote=True)+'">Search with DuckDuckGo Lite instead</a></p>')
    parser=NewtonIRParser(url,'helper');parser.feed(html);parser.close();doc=parser.build_document()
    doc.update(version=2,status='networkError',warnings=[message])
    return doc

def ars_feed_document(url, text_budget):
    """Use the publisher's public RSS data when its HTML returns 403."""
    from html import escape
    from xml.etree import ElementTree
    from reader_document import paginate, prepare_html

    data, _, headers = fetch_bytes(ARS_NEWS_FEED, 512*1024, seconds=8)
    xml = decode_document_body(data, headers).decode('utf-8-sig')
    if '<!DOCTYPE' in xml.upper():
        raise ValueError('Unexpected document type in Ars RSS')
    channel = ElementTree.fromstring(xml).find('channel')
    if channel is None:
        return None
    route = urlsplit(url)
    path = '' if route.hostname == 'feeds.arstechnica.com' else route.path.rstrip('/')
    if not path and route.query:
        return None
    articles = []
    for item in channel.findall('item')[:30]:
        title = (item.findtext('title') or '').strip()
        link = (item.findtext('link') or '').strip()
        target = urlsplit(link)
        if not title or target.scheme != 'https' or target.hostname not in ARS_HOSTS:
            continue
        summary = (item.findtext('description') or '').strip()
        image = ''
        media = item.find('{http://search.yahoo.com/mrss/}content')
        if route.hostname in ARS_HOSTS and media is not None and media.get('medium') == 'image':
            src = media.get('url','')
            if src.startswith('https://'):
                image = f'<a href="{escape(link,quote=True)}"><img src="{escape(src,quote=True)}"></a>'
        if not path:
            articles.append(f'<h2><a href="{escape(link, quote=True)}">{escape(title)}</a></h2>{image}<p>{escape(summary)}</p>')
        elif target.path.rstrip('/') == path:
            body = item.findtext('{http://purl.org/rss/1.0/modules/content/}encoded') or f'<p>{escape(summary)}</p>'
            articles.append(f'<h1>{escape(title)}</h1>'+image+body)
            break
    if not articles:
        return None
    title = 'Ars Technica (public feed)' if not path else title
    source = f'<title>{escape(title)}</title><p>From the Ars Technica public RSS feed.</p>'+''.join(articles)
    parser = NewtonIRParser(url, fetch_mode='helper')
    parser.feed(prepare_html(source, url))
    parser.close()
    doc = parser.build_document()
    doc.update(version=2)
    return paginate(doc, text_budget=text_budget)


def reading_state(doc):
    """Only retry empty shells. A short page, form or picture is useful on its own."""
    text = ' '.join(b['text'] for b in doc['blocks']).strip()
    normalized = ' '.join(text.lower().split())
    title = doc['title'].strip().lower()
    if len(normalized) < 1200 and (
            title in {'just a moment...', 'attention required! | cloudflare', 'access denied'}
            or any(marker in normalized for marker in (
                'blocked by network security', 'verify you are human',
                'checking your browser before accessing', 'enable javascript and cookies to continue'))):
        return 'blocked'
    if doc['forms'] or doc['links'] or doc.get('selectedImage'):
        return 'ready'
    if not normalized or normalized in {'loading', 'loading...', 'loading\u2026'} or (
            len(normalized) < 220 and any(marker in normalized for marker in (
                'enable javascript', 'requires javascript', 'javascript is required'))):
        return 'empty'
    return 'ready'


def reading_error(url, final, message):
    doc = error_document(url, 'unsupportedContent', message)
    doc['canonicalURL'] = final
    return doc


def immediate_refresh(text, base):
    from html.parser import HTMLParser

    class Refresh(HTMLParser):
        target = None
        def handle_starttag(self, tag, attrs):
            if tag != "meta" or self.target:
                return
            a = dict(attrs)
            if (a.get("http-equiv") or "").strip().lower() != "refresh":
                return
            match = re.fullmatch(r"\s*0(?:\.0+)?\s*;\s*url\s*=\s*(.+?)\s*", a.get("content") or "", re.I)
            if match:
                self.target = urljoin(base, match[1].strip("'\""))

    parser = Refresh()
    parser.feed(text[:16384])
    if parser.target:
        validate_url(parser.target)
    return parser.target


def fetch_document(url, reading_sections=False, text_budget=None, browser_enabled=False):
    if reading_sections:
        from reader_document import sections
        try: cached=sections.get(url,text_budget=text_budget)
        except ValueError as exc: return error_document(url,"networkError",str(exc))
        if cached is not None: return cached
    try:
        if reading_sections and url==ARS_NEWS_FEED:
            return ars_feed_document(url,text_budget) or error_document(url,'networkError','Feed unavailable')
        data,final,headers=fetch_bytes(url,HELPER_DOCUMENT_BYTES,allow_partial=True,document_probe=True)
        visited = {url, final}
        deadline = time.monotonic() + REQUEST_SECONDS
        while headers.get_content_type() in {'text/html','application/xhtml+xml'}:
            head = decode_document_body(data,headers)[:16384].decode('utf8',errors='replace')
            if 'refresh' not in head.lower():
                break
            target = immediate_refresh(head, final)
            if not target:
                break
            remaining = deadline-time.monotonic()
            if target in visited or len(visited)>REDIRECTS or remaining<=0:
                raise ValueError("Refresh loop or redirect limit reached")
            data,final,headers=fetch_bytes(target,HELPER_DOCUMENT_BYTES,allow_partial=True,
                                           document_probe=True,seconds=remaining)
            visited.update((target,final))
        mime=headers.get_content_type()
        if mime.startswith('application/x-newton') or urlsplit(final).path.lower().endswith('.pkg'):
            doc = error_document(url, 'redirected' if final != url else 'ok', '')
            doc.update(title='Newton package', canonicalURL=final, blocks=[], warnings=[], downloadURL=final)
            return doc
        if mime in {'image/gif', 'image/png', 'image/jpeg', 'image/webp'}:
            # Fetching pixels is a separate bounded /image operation on Newton.
            # /fetch only supplies the document boundary and final image URL.
            doc = error_document(url, 'redirected' if final != url else 'ok', '')
            doc.update(title='Image', canonicalURL=final, blocks=[], warnings=[],
                       selectedImage=dict(src=final, alt='', width=0, height=0,
                                          format=mime.split('/')[-1], storageRef=final))
            return doc
        if mime not in {'text/html','text/plain','application/xhtml+xml'}:
            return error_document(url,'unsupportedContent','Unsupported content type: '+mime)
        charset=headers.get_content_charset() or 'utf-8'
        text=decode_document_body(data,headers).decode(charset,errors='replace')
        parser=NewtonIRParser(final,fetch_mode='helper')
        if mime=='text/plain':
            from html import escape
            text='<pre>'+escape(text)+'</pre>'
        scripted = mime != 'text/plain' and bool(re.search(r'<script\b', text, re.I))
        if reading_sections:
            from reader_document import prepare_html
            text=prepare_html(text,final)
        parser.feed(text);parser.close();doc=parser.build_document()
        route=urlsplit(final)
        news_story=route.hostname=='news.google.com' and route.path.startswith(('/articles/','/read/'))
        google_search=(route.hostname or '') in {'www.google.com','google.com'} and route.path=='/search'
        if reading_sections and mime != 'text/plain':
            state = reading_state(doc)
            blocked = 'The site requires confirmation or has blocked access. Open it in a PC browser.'
            if state == 'blocked':
                return search_error_document(url, blocked) if google_search else reading_error(url, final, blocked)
            special = news_story or (google_search and sum(len(b['text']) for b in doc['blocks']) < 200)
            if state == 'empty' and scripted and not browser_enabled and not special:
                return reading_error(url, final, 'This page needs JavaScript. Enable Oboe Previews on the helper PC.')
            if special or (scripted and state == 'empty'):
                from browser_reader import render_document
                try:
                    rendered, final = render_document(final, news_story=news_story)
                except ValueError as exc:
                    if special:
                        raise
                    detail = str(exc).lower()
                    if 'confirmation' in detail or 'http 403' in detail or 'http 401' in detail:
                        return reading_error(url, final, blocked)
                    if 'http 429' in detail:
                        return reading_error(url, final, 'The site is limiting requests. Try again later.')
                    return reading_error(url, final, 'Browser reading failed. Retry or open this page on the PC.')
                parser = NewtonIRParser(final, fetch_mode='helper')
                parser.feed(prepare_html(rendered, final))
                parser.close()
                doc = parser.build_document()
                state = reading_state(doc)
                if state == 'blocked':
                    return search_error_document(url, blocked) if google_search else reading_error(url, final, blocked)
            if state == 'empty':
                return reading_error(url, final, 'No readable content was found. Try a snapshot or open this page on the PC.')
        doc.update(version=2,sourceURL=url,canonicalURL=final,status='redirected' if final!=url else 'ok')
        if reading_sections:
            from reader_document import paginate
            return paginate(doc, bool(headers.get('X-Oboe-Partial')),text_budget=text_budget)
        return fit_document(doc, bool(headers.get('X-Oboe-Partial')),text_budget=text_budget)
    except urllib.error.HTTPError as e:
        if e.code==403 and reading_sections and urlsplit(url).hostname in ARS_HOSTS:
            from xml.etree.ElementTree import ParseError
            try:
                doc=ars_feed_document(url,text_budget)
                if doc is not None:return doc
            except (OSError,ValueError,LookupError,http.client.HTTPException,ParseError):
                pass
        if reading_sections and e.code in (401, 403, 429) and urlsplit(url).hostname not in {'google.com','www.google.com'}:
            message = {401: 'Sign-in required. Open this page on the PC.',
                       403: 'The site refused access. Open this page on the PC.',
                       429: 'The site is limiting requests. Try again later.'}
            return reading_error(url, e.geturl() or url, f'HTTP {e.code}. {message[e.code]}')
        if e.code!=404:return search_error_document(url,'HTTP '+str(e.code))
        return error_document(url,'notFound','HTTP 404')
    except (OSError,ValueError,LookupError,http.client.HTTPException,urllib.error.URLError) as e:
        doc=search_error_document(url,str(e))
        # The recovery form must retain the original Google query URL on reload,
        # rather than turning the challenge token into the current page address.
        if getattr(e,'final_url',None) and not doc.get('forms'):doc['canonicalURL']=e.final_url
        return doc


def fit_document(doc, partial=False, text_budget=None):
    """Keep a coherent readable prefix within Newton's shared document limits."""
    from copy import deepcopy
    from wire_v2 import encode, link_position
    doc = deepcopy(doc)
    links = {item['id']: item for item in doc['links']}
    referenced = {ref for b in doc['blocks'] for ref in b.get('linkRefs', [])}
    kept_blocks, kept_links = [], []
    # A native link/input needs substantially more heap than plain painted text.
    # Trade text for interactive controls rather than admitting the worst of both.
    visible_fields=sum(f.get('type') not in {'hidden','submit'} for form in doc['forms'] for f in form['fields'])
    control_reserve=min(8192,len(doc['links'])*96)+min(4096,visible_fields*256)
    if doc.get('selectedImage'):control_reserve+=4096
    budget=HELPER_NEWTON_TEXT_BYTES if text_budget is None else max(HELPER_TEXT_MIN,min(HELPER_TEXT_MAX,int(text_budget)))
    block_limit=HELPER_NEWTON_BLOCKS; link_limit=HELPER_NEWTON_LINKS
    if budget>=HELPER_HIGH_THRESHOLD:
        block_limit=HELPER_NEWTON_HIGH_BLOCKS; link_limit=HELPER_NEWTON_HIGH_LINKS
    remaining, fields = max(HELPER_TEXT_MIN,min(DOCUMENT_BYTES,budget)-256-control_reserve), 0
    forms = {f['id']: f for f in doc['forms']}
    kept_forms = []
    for block in doc['blocks']:
        if len(kept_blocks) >= min(BLOCKS, block_limit)-2 or remaining <= 0:
            partial = True; break
        raw = block['text'].encode('utf-8')
        text = raw[:remaining].decode('utf-8', errors='ignore')
        if text != block['text']:
            partial = True
            for ref, at in block.get('starts', {}).items():
                if ref in links and at < len(text) < at + len(links[ref]['label']):
                    if at:
                        text = text[:at]
                    else:
                        links[ref]['label'] = text
                    break
        block['text'] = text
        refs, start = [], 0
        for ref in block.get('linkRefs', []):
            link = links.get(ref)
            if link is None: continue
            offset = link_position(block, ref, link['label'], start)
            if offset < 0 or len(kept_links) >= min(LINKS, link_limit):
                partial = True; continue
            refs.append(ref); kept_links.append(link); start = offset+len(link['label'])
        block['linkRefs'] = refs
        if block['kind'] == 'form':
            form = forms.get(block['id'])
            if form is None: continue
            # Never silently alter submitted values or hidden controls.
            if fields+len(form['fields']) > FIELDS:
                partial = True; continue
            fields += len(form['fields']); kept_forms.append(form)
        kept_blocks.append(block); remaining -= len(text.encode('utf-8'))
    # Links without block references are also valid document actions.
    for link in doc['links']:
        if link['id'] not in referenced and len(kept_links) < min(LINKS, link_limit): kept_links.append(link)
    if len(kept_links) != len(doc['links']): partial = True
    doc.update(blocks=kept_blocks, links=kept_links, forms=kept_forms)
    doc['title'] = doc['title'][:256]
    doc['warnings'] = doc['warnings'][:12]
    # URL-heavy pages can reach the wire budget before the text budget.
    while True:
        if partial and not any(b['id']=='oboe-partial' for b in doc['blocks']):
            doc['blocks'].append(dict(id='oboe-partial',kind='paragraph',text='Partial page: remaining content exceeds Newton limits.',styleHints=['body'],linkRefs=[]))
        try:
            if len(encode(doc).encode('utf-8')) > HELPER_NEWTON_WIRE_BYTES-2048: raise ValueError('Newton wire display limit')
            return doc
        except ValueError as exc:
            if 'limit' not in str(exc).lower(): raise
            partial = True
            candidates = [b for b in doc['blocks'] if b['id'] != 'oboe-partial']
            if not candidates: raise
            removed = candidates[-1]; doc['blocks'].remove(removed)
            gone = set(removed.get('linkRefs', []))
            doc['links'] = [l for l in doc['links'] if l['id'] not in gone]
            doc['forms'] = [f for f in doc['forms'] if f['id'] != removed['id']]

def image_bytes(data, max_width=IMAGE_WIDTH, max_height=IMAGE_HEIGHT, preview=False, reading=False):
    from PIL import Image
    if len(data)>HELPER_IMAGE_BYTES: raise ValueError('Image exceeds helper byte limit')
    if not 1<=max_width<=(PREVIEW_WIDTH if preview else IMAGE_WIDTH) or not 1<=max_height<=(PREVIEW_HEIGHT if preview else (365 if reading else IMAGE_HEIGHT)):
        raise ValueError('Invalid image viewport')
    with Image.open(io.BytesIO(data)) as original:
        if original.format not in {'GIF','PNG','JPEG','WEBP'}: raise ValueError('Unsupported image format')
        if original.width*original.height>HELPER_IMAGE_SOURCE_PIXELS: raise ValueError('Image dimensions exceed helper limit')
        original.seek(0)
        # Composite transparency against the white Newton document background.
        if original.mode in ('RGB', 'L') and 'transparency' not in original.info:
            grey = original.convert('L')
        else:
            rgba = original.convert('RGBA')
            white = Image.new('RGBA', rgba.size, 'white')
            white.alpha_composite(rgba)
            grey = white.convert('L')
        # Match the Newton decoder's integer sizing and centre samples exactly.
        sw,sh=grey.size;w,h=sw,sh
        if w>max_width:h=max(1,h*max_width//w);w=max_width
        if h>max_height:w=max(1,w*max_height//h);h=max_height
        if reading:
            # Keep tall pictures within the same packed budget as 320 x 240.
            while ((w+7)//8)*4*h > HELPER_PAGE_RASTER_BYTES-10:
                h -= 1
                w = max(1,sw*h//sh)
            from PIL import ImageOps
            grey=grey.resize((w,h),Image.Resampling.LANCZOS)
            lo,hi=grey.getextrema()
            if hi-lo>=80: grey=ImageOps.autocontrast(grey,cutoff=1)
        elif (w,h)!=(sw,sh):
            sampled=Image.new('L',(w,h))
            for y in range(h):
                for x in range(w):sampled.putpixel((x,y),grey.getpixel(((2*x+1)*sw//(2*w),(2*y+1)*sh//(2*h))))
            grey=sampled
        w,h=grey.size;stride=((w+7)//8)*4;packed=bytearray(stride*h)
        for y in range(h):
            for x in range(w):
                # Ordered thresholds break up banding on the 16-grey display.
                threshold=((0,8,2,10),(12,4,14,6),(3,11,1,9),(15,7,13,5))[y%4][x%4] if reading else 8
                v=min(15,(255-grey.getpixel((x,y))+threshold)//17)
                packed[y*stride+x//2] |= v << (4 if x%2==0 else 0)
        return b'OBI2'+struct.pack('>HHH',w,h,stride)+bytes(packed)
