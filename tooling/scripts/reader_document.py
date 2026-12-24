"""Semantic HTML preparation and bounded, lossless reading sections for live pages.

General main/navigation landmarks, GET controls, rows, lists and hidden content
drive the reduction. Wikipedia has a small structural reading adapter.
"""
from html import escape
from html.parser import HTMLParser
from copy import deepcopy
import re
import json
import secrets
import threading
import time
from urllib.parse import urldefrag, urlsplit, parse_qs, unquote

def preferred_srcset(value):
    """Keep commas inside a URL. Descriptors end at the next comma."""
    pos = 0
    best = None
    score = -1
    while pos < len(value):
        while pos < len(value) and value[pos] in " ,\t\r\n\f":
            pos += 1
        start = pos
        while pos < len(value) and value[pos] not in " \t\r\n\f":
            pos += 1
        url = value[start:pos]
        descriptor = ""
        if url.endswith(","):
            url = url.rstrip(",")
        else:
            end = value.find(",", pos)
            if end < 0:
                end = len(value)
            descriptor = value[pos:end].strip()
            pos = end + 1
        if not url or url.lower().startswith("data:"):
            continue
        if descriptor and not re.fullmatch(r"(?:[0-9]+w|(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)x)", descriptor):
            continue
        weight = float(descriptor[:-1]) if descriptor else 1
        if weight > score and weight > 0:
            best, score = url, weight
    return best


class Node:
    def __init__(self, tag='', attrs=()):
        self.tag, self.attrs, self.children = tag, dict(attrs), []
    def text(self):
        return ''.join(c if isinstance(c, str) else c.text() for c in self.children)

VOID = {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
DROP = {'script','style','iframe','canvas','svg','object','embed','video','audio','noscript','template'}
class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root=Node(); self.stack=[self.root]; self.overflow=[]
    def handle_starttag(self, tag, attrs):
        # Flatten pathological nesting before recursive semantic walks. Keep text
        # and balance overflow end tags without closing a real ancestor early.
        if self.overflow or len(self.stack)>=128:
            if tag not in VOID: self.overflow.append(tag)
            return
        if tag=='li' and self.stack[-1].tag=='li': self.stack.pop()
        n=Node(tag,attrs); self.stack[-1].children.append(n)
        if tag not in VOID: self.stack.append(n)
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID: self.handle_endtag(tag)
    def handle_endtag(self, tag):
        if self.overflow:
            for i in range(len(self.overflow)-1,-1,-1):
                if self.overflow[i]==tag:
                    del self.overflow[i:]; break
            return
        for i in range(len(self.stack)-1,0,-1):
            if self.stack[i].tag==tag:
                del self.stack[i:]; break
    def handle_data(self, data):
        if not any(tag in DROP for tag in self.overflow): self.stack[-1].children.append(data)

def walk_nodes(root):
    if isinstance(root,str):return
    yield root
    for child in root.children:yield from walk_nodes(child)

def reading_landmarks(root,url):
    """Prefer article/search content to MediaWiki chrome; keep a compact portal."""
    host=(urlsplit(url).hostname or '').lower()
    if host!='wikipedia.org' and not host.endswith('.wikipedia.org'):return
    nodes=list(walk_nodes(root))
    classes=lambda n:set((n.attrs.get('class') or '').split())
    heads=[n for n in nodes if n.tag=='head']
    search=next((n for n in nodes if n.tag=='form' and ('search' in (n.attrs.get('id') or '').lower() or n.attrs.get('role')=='search')),None)
    content=next((n for n in nodes if 'mw-search-results' in classes(n)),None)
    if content is None:
        # Indicators such as the good-article badge have their own parser output.
        outputs=[n for n in nodes if 'mw-parser-output' in classes(n)]
        content=max(outputs,key=lambda n:len(n.children),default=None)
    if content is not None:
        root.attrs['oboe-reader-article']='1'
        heading=next((n for n in nodes if n.attrs.get('id')=='firstHeading'),None)
        # Article infoboxes are useful, but their long table should follow the
        # explanatory lead rather than consuming the entire first reading section.
        infoboxes=[]
        def defer_boxes(n):
            kept=[]
            for child in n.children:
                if isinstance(child,Node) and 'infobox' in classes(child):infoboxes.append(child)
                else:
                    if isinstance(child,Node):defer_boxes(child)
                    kept.append(child)
            n.children=kept
        defer_boxes(content)
        # Move one representative image out of the deferred infobox. Leave
        # icons, captions and subsequent images in their original positions.
        for box in infoboxes:
            cells = [cell for cell in walk_nodes(box) if 'infobox-image' in classes(cell)]
            lead = None
            for cell in cells or [box]:
                for parent in walk_nodes(cell):
                    for child in parent.children:
                        if not isinstance(child, Node) or child.tag != 'img':
                            continue
                        src = child.attrs.get('src') or ''
                        width = child.attrs.get('width') or ''
                        if not src or (width.isdigit() and int(width) < 100) or '.svg' in src.lower():
                            continue
                        lead = child
                        parent.children.remove(child)
                        break
                    if lead:
                        break
                if lead:
                    break
            if lead:
                content.children.insert(0, lead)
                break
        main=Node('main');main.children=([heading] if heading else [])+[content]+infoboxes
        root.children=heads+[main]+([search] if search else [])
    elif host in {'wikipedia.org','www.wikipedia.org'} and search:
        # Submit the portal's default language without creating a second
        # text field. The language links remain available in the site menu.
        for field in walk_nodes(search):
            if field.attrs.get('name') == 'language' and field.tag in ('select', 'input'):
                options = [o for o in walk_nodes(field) if o.tag == 'option']
                default = next((o for o in options if 'selected' in o.attrs), None)
                value = default.attrs.get('value') if default else field.attrs.get('value')
                field.tag = 'input'
                field.attrs = {'name': 'language', 'type': 'hidden', 'value': value or 'en'}
                field.children = []
        # Only the portal globe belongs above Search. Exclude donation badges.
        logo=next((n for n in nodes if n.tag=='img' and 'central-featured-logo' in classes(n)),None)
        main=Node('main')
        if logo:
            logo.attrs['alt']=''
            main.children=[logo,search]
        else:
            title=Node('h1');title.children=['Wikipedia'];main.children=[title,search]
        language=next((n for n in nodes if 'central-featured' in classes(n)),None)
        nav=Node('nav',{'aria-label':'Main site menu'}.items())
        if language:nav.children=[Node('a',{'href':n.attrs['href']}.items()) for n in walk_nodes(language) if n.tag=='a' and n.attrs.get('href')]
        if language:
            originals=[n for n in walk_nodes(language) if n.tag=='a' and n.attrs.get('href')]
            for new,old in zip(nav.children,originals):new.children=[old.attrs.get('title') or old.text().strip().split('\n')[0]]
        root.children=heads+[main,nav]


def link_product_roundups(root):
    """The Buyer's Guide chooser jumps into tabs that a reader cannot open."""
    sections = {n.attrs['id']: n for n in walk_nodes(root)
                if n.tag == 'div' and n.attrs.get('id')}
    targets = {}
    for link in walk_nodes(root):
        if link.tag != 'a':
            continue
        href = link.attrs.get('href') or ''
        if not href.startswith('#') or href[1:] not in sections:
            continue
        if href not in targets:
            heading = next((n for n in walk_nodes(sections[href[1:]]) if n.tag == 'h2'), None)
            targets[href] = {a.text().strip(): a.attrs['href'] for a in walk_nodes(heading)
                             if a.tag == 'a' and re.fullmatch(
                                 r'https://www\.macrumors\.com/roundup/[\w-]+/', a.attrs.get('href') or '')} if heading else {}
        label = link.text().strip()
        if label and label in targets[href]:
            link.attrs['href'] = targets[href][label]


def prepare_html(source,url=""):
    tree=Tree(); tree.feed(source); tree.close(); reading_landmarks(tree.root,url)
    # UNNA wraps directory rows in nested layout tables. Keep actual entries,
    # parent navigation and file names together without repeated menu icons.
    location=urlsplit(url)
    if location.hostname == "buyersguide.macrumors.com":
        link_product_roundups(tree.root)
    if location.hostname in {"www.unna.org","unna.org"} and location.path=="/view.php":
        entries=[]
        for node in walk_nodes(tree.root):
            if node.tag!="a":continue
            href=node.attrs.get("href") or ""
            if not href.startswith(("view.php?", "/view.php?", "/unna/")):continue
            label=node.text().strip()
            if not label:continue
            entries.append('<p><a href="'+escape(href,quote=True)+'">'+escape(label)+'</a></p>')
        if entries:
            folder=unquote(location.query).strip("/") or "Archive"
            return "<title>UNNA / "+escape(folder)+"</title>"+"".join(entries)
    if location.path.startswith("/unna/") and "Index of /unna" in source[:512]:
        source=re.sub(r'<a href="@eaDir/">.*?</a>[ \t]*','',source)
        source=re.sub(r'[ \t]+(?=\r?\n)', '', source)
        tree=Tree();tree.feed(source);tree.close()
    # Carry native-safe typography through landmark promotion and nesting.
    def annotate(n, family='', role=''):
        if isinstance(n,str): return
        a=n.attrs
        match=re.search(r'font-family\s*:\s*([^;]+)',a.get('style') or '',re.I)
        if match:
            font=match[1].lower()
            if re.search('sans|arial|helvetica|geneva|verdana',font): family='sans'
            elif re.search('serif|times|georgia|new york',font): family='serif'
        ident=' '.join(a.get(k) or '' for k in ('id','class','itemprop','rel')).lower()
        if re.search(r'\b(?:byline|author|username|poster|post-author|datepublished|published)\b',ident) or n.tag=='time':
            role='byline'
        elif n.tag in ('figcaption','caption'): role='caption'
        elif re.search(r'\b(?:result__a|result-title|search-result-title|mw-search-result-heading|result-link)\b',ident):
            role='result'
        elif re.search(r'\b(?:search-result|result|g|mw-search-result)\b',ident) and n.tag in ('li','div','article'):
            role='search'
        elif re.search(r'\b(?:forum-post|postbody|comment-body|message-body|post-content|comment|reply)\b',ident):
            role='post'
        elif n.tag=='blockquote': role='quote'
        elif n.tag=='article': role='article'
        if role=='search' and n.tag in ('h2','h3','h4','a'): role='result'
        if role=='search' and n.tag=='p': role='summary'
        if family:a['data-oboe-family']=family
        if role:a['data-oboe-role']=role
        for child in n.children:annotate(child,family,role)
    annotate(tree.root)
    promoted=[]; blocked=set()
    def landmarks(n,inside=False):
        if isinstance(n,str):return
        major=(n.tag=='main' or n.attrs.get('role')=='main') and len(n.text())>200
        if major and not inside:
            promoted.append(n);return
        for c in n.children:landmarks(c,inside or major)
    landmarks(tree.root)
    if not promoted:
        def articles(n):
            if isinstance(n,str):return
            if n.tag=='article' and len(n.text())>200:promoted.append(n);return
            for c in n.children:articles(c)
        articles(tree.root)
    menus=[]
    def navigation(n):
        if isinstance(n,str):return
        if n.tag=='nav' or n.attrs.get('role')=='navigation':menus.append(n);return
        for c in n.children:navigation(c)
    if promoted:navigation(tree.root)
    # Move navigation nested inside main out of the article reading stream too.
    # Use the first substantial site menu when authors did not label a primary one.
    def primary(n):
        return bool(re.search(r'global|primary|main|header|site', ' '.join(str(n.attrs.get(k) or '') for k in ('id','class','aria-label')),re.I))
    if menus and not tree.root.attrs.get('oboe-reader-article') and not any(primary(n) for n in menus):
        candidate=next((n for n in menus if sum(c.tag=='a' for c in walk_nodes(n))>=4),None)
        if candidate:candidate.attrs['aria-label']='Main site menu'
    overflow_menus=[]
    for menu in menus:
        links=[n for n in walk_nodes(menu) if n.tag=='a' and n.attrs.get('href')]
        if primary(menu) and len(links)>24:
            overflow=Node('nav',{'aria-label':'More site links'}.items());overflow.children=links[24:];overflow_menus.append(overflow)
            forms=[n for n in walk_nodes(menu) if n.tag=='form']
            menu.children=links[:24]+forms
    heads=[]
    def head_nodes(n):
        if isinstance(n,str):return
        if n.tag=="head":heads.append(n);return
        for c in n.children:head_nodes(c)
    if promoted:head_nodes(tree.root)
    blocked={id(n) for n in promoted+menus+heads}
    seen_menus=set()
    seen_searches=set()
    def emit(n, ordered=None, in_nav=False, in_anchor=False, literal=False, in_form=False, inline=False):
        if isinstance(n,str):
            if in_anchor or literal:return escape(n)
            parts=[];offset=0
            for match in re.finditer(r"""(?:https?://|www\.)[^\s<>"']+""",n):
                value=match.group(0);tail=''
                while value and value[-1] in '.,;!':tail=value[-1]+tail;value=value[:-1]
                try:
                    target=value if value.startswith(('http://','https://')) else 'http://'+value
                    parsed=urlsplit(target)
                    label=unquote(parsed.path.rstrip('/').rsplit('/',1)[-1]).replace('-',' ').replace('_',' ') or parsed.hostname or value
                    link='<a href=\"'+escape(target,quote=True)+'\">'+escape(label[:180])+'</a>'+escape(tail)
                except ValueError:link=escape(match.group(0))
                parts.extend([escape(n[offset:match.start()]),link]);offset=match.end()
            parts.append(escape(n[offset:]));return ''.join(parts)
        if id(n) in blocked:return ''
        a=n.attrs; tag=n.tag
        if re.search(r'(?:^|\s)(?:mw-editsection|vector-page-toolbar|vector-column-start|mw-jump-link)(?:\s|$)',a.get('class') or ''):return ''
        if tag in DROP or 'hidden' in a or a.get('aria-hidden')=='true' or re.search(r'display\s*:\s*none|visibility\s*:\s*hidden', a.get('style') or '', re.I): return ''
        # Only suppress an epoch sentinel on an explicitly marked time element.
        if tag=='time' and (a.get('datetime') or '').startswith('1970-01-01T00:00:00') and re.fullmatch(
                r'(?:January 1, 1970|Jan 1, 1970|1970-01-01)',n.text().strip()):
            return ''
        if tag=='form' and (a.get('method') or 'get').lower()!='get':return ''
        if tag=='form' and (a.get('method') or 'get').lower()=='get':
            def inputs(node):
                if isinstance(node,str):return []
                return ([node] if node.tag in {'input','textarea','select'} else [])+[field for child in node.children for field in inputs(child)]
            visible=[field for field in inputs(n) if field.attrs.get('type','text').lower() not in {'hidden','submit','button','reset'}]
            if visible and not any(field.attrs.get('name') for field in visible):return ''
            # Avoid promoting email signups into the search area of an article.
            if promoted and any(field.attrs.get('type')=='email' for field in visible) and re.search(
                    r'newsletter|subscribe|sign[-_ ]?up|marketing',str(a)+' '+n.text(),re.I):
                return ''
            if len(visible)==1 and (visible[0].attrs.get('type')=='search' or a.get('role')=='search'):
                key=(a.get('action'),tuple((field.tag,field.attrs.get('type'),field.attrs.get('name'),
                     field.attrs.get('value')) for field in inputs(n)))
                if key in seen_searches:return ''
                seen_searches.add(key)
        if a.get('role')=='tablist' and re.search(r'dotnav|carousel|gallery',a.get('class') or '',re.I):return ''
        attrs=lambda d: ''.join(' '+k+'="'+escape(str(v or ''),quote=True)+'"' for k,v in d.items())
        if tag=='head': return ''.join(emit(c) for c in n.children if isinstance(c,Node) and c.tag in {'title','base'})
        if tag=='textarea':
            return '<input'+attrs({**a,'type':'text','value':n.text(),'aria-label':a.get('aria-label') or a.get('placeholder') or a.get('name','')})+'>'
        if tag=='select':
            options=[c for c in n.children if isinstance(c,Node) and c.tag=='option']
            if not options: return ''
            selected=next((c for c in options if 'selected' in c.attrs),options[0])
            return '<input'+attrs({'name':a.get('name',''),'type':'text','value':selected.attrs.get('value',selected.text()),'aria-label':a.get('aria-label') or a.get('name','Choice')})+'>'
        if tag=='button':
            if not in_form:return ''
            if a.get('type','submit')=='submit': return '<input'+attrs({'type':'submit','name':a.get('name',''),'value':a.get('value') or n.text().strip() or 'Search'})+'>'
            return ''
        if tag=='img':
            # Prefer real/lazy sources over transparent placeholders; srcset's
            # largest declared width is still subject to actual pixel validation.
            src=a.get('data-src') or a.get('data-original') or a.get('src','')
            src=preferred_srcset(a.get('data-srcset') or a.get('srcset') or '') or src
            if not src or src.startswith('data:') or 'grey-placeholder.png' in src:return ''
            dimensions=re.search(r'/([0-9]{2,5})x([0-9]{2,5})/',src)
            if dimensions and not (a.get('width') and a.get('height')):
                a={**a,'width':dimensions[1],'height':dimensions[2]}
            a={**a,'src':src}
        if tag=='input':
            kind=(a.get('type') or 'text').lower()
            if kind in {'search','email','url','tel','number'}: a={**a,'type':'text'}
            a={**a,'aria-label':a.get('aria-label') or a.get('placeholder') or ''}
        identity=(a.get('class') or '')+' '+(a.get('id') or '')
        # Classes such as globalnav-link also occur on anchors and spans. Only
        # actual containers can become landmarks; never replace the link itself.
        is_nav=tag=='nav' or a.get('role') in {'navigation','menubar'} or (tag in {'div','ul','header'} and bool(re.search(r'\b(?:main|primary|global|site|header)[-_ ]?(?:nav|menu)(?:\s|$)',identity,re.I)))
        main_nav=is_nav and bool(re.search(r'global|primary|main|header|site',identity+' '+(a.get('aria-label') or ''),re.I))
        if is_nav and not in_nav:
            tag='nav'; a={'aria-label':'Main site menu' if main_nav else a.get('aria-label') or 'Site menu'}
        elif is_nav: tag='div'
        if tag=='ol':
            try: counter=[int(a.get('start','1'))]
            except ValueError: counter=[1]
        else: counter=ordered if tag not in {'ul'} else None
        content=''.join(emit(c,counter,in_nav or is_nav,in_anchor or tag=='a',literal or tag in {'code','title'},in_form or tag=='form',inline or tag in {'p','a','h1','h2','h3','h4','h5','h6','td','th','pre'}) for c in n.children)
        if is_nav and not in_nav:
            fingerprint=re.sub(r'\s+',' ',content).strip()
            if fingerprint in seen_menus:return ''
            seen_menus.add(fingerprint)
        if tag=='li' and a.get('data-oboe-role')!='search':
            if not re.sub(r'<[^>]+>','',content).strip() and '<img' not in content:return ''
            prefix=str(counter[0])+'. ' if counter else '* '
            if counter: counter[0]+=1
            content=prefix+content
        if not tag: return content
        if tag in VOID: return '<'+tag+attrs(a)+'>'
        if tag in {'td','th'}:
            return re.sub(r'</?p(?: [^>]*)?>',' ',content)+' | '
        if tag=='tr':
            role='tableHead' if any(isinstance(c,Node) and c.tag=='th' for c in n.children) else 'tableRow'
            return '<p data-oboe-role="'+role+'">'+content.rstrip().removesuffix('|').rstrip()+'</p>'
        role=a.get('data-oboe-role')
        if not inline and tag in {'div','figcaption','caption','span','time','cite'} and role in {'byline','caption','result','post','search'} and not re.search(r'<(?:p|div|h[1-6]|ul|ol|li)\b',content):
            tag='p'
        if tag=='a':
            href=a.get('href') or ''; parsed=urlsplit(href)
            if (parsed.hostname or '').lower() in {'google.com','www.google.com'} and parsed.path=='/url':
                target=(parse_qs(parsed.query).get('q') or parse_qs(parsed.query).get('url') or [''])[0]
                if target.startswith(('http://','https://')):a={**a,'href':target}
            label=re.sub(r'\s+',' ',re.sub(r'<[^>]+>','',content)).strip()
            if not label or re.match(r'^(?:https?://|www\.)',label):
                if not label and '<img' in content:
                    # Keep an image-only link usable without printing hidden alt text or a file path.
                    return '<a'+attrs(a)+'>'+content+escape(a.get('aria-label') or a.get('title') or 'Open link')+'</a> '
                friendly=a.get('aria-label') or a.get('title')
                if not friendly:
                    path=urlsplit(a.get('href') or label)
                    friendly=unquote(path.path.rstrip('/').rsplit('/',1)[-1]).replace('-',' ').replace('_',' ') or path.hostname or n.attrs.get('aria-label') or label
                if friendly:content=(content if '<img' in content else '')+escape(friendly[:180])
            if not inline and role=='result' and not in_nav and not in_anchor:
                address=urlsplit(a.get('href') or '').hostname
                if address and not re.search('<h[1-6]',content):
                    return '<p data-oboe-role="result"><a'+attrs(a)+'>'+content+'</a></p><p data-oboe-role="source">'+escape(address)+'</p>'
            return '<a'+attrs(a)+'>'+content+'</a> '
        return '<'+tag+attrs(a)+'>'+content+'</'+tag+'>'
    def render_promoted(n):
        blocked.discard(id(n));value=emit(n);blocked.add(id(n));return value
    if not promoted:return emit(tree.root)
    # Keep native navigation accessible, then reading content, then ancillary
    # material. No article text is discarded; later sections retain the rest.
    return ''.join(render_promoted(n) for n in heads)+''.join(render_promoted(n) for n in menus if primary(n))+''.join(render_promoted(n) for n in promoted)+''.join(render_promoted(n) for n in menus if not primary(n))+''.join(emit(n) for n in overflow_menus)+emit(tree.root)

class ReadingSections:
    """Memory-only helper cache: opaque continuation, expiration and byte/LRU caps."""
    def __init__(self, max_bytes=8*1024*1024, seconds=1800):
        self.max_bytes,self.seconds=max_bytes,seconds
        self.items={};self.lock=threading.Lock()
    def put(self, docs):
        from wire_v2 import encode
        token=secrets.token_hex(8)
        for i,d in enumerate(docs):
            links=[]
            for number,label in ((i-1,'Previous reading section'),(i+1,'Next reading section')):
                if 0<=number<len(docs):
                    ident='oboe-section-'+str(number)
                    links.append(dict(id=ident,label=label,href=urldefrag(d['canonicalURL'])[0]+'#oboe-section='+token+'.'+str(number),kind='page'))
            if links:
                d['blocks'].append(dict(id='oboe-section-links',kind='paragraph',text=' | '.join(l['label'] for l in links),styleHints=['body'],linkRefs=[l['id'] for l in links]))
                d['links'].extend(links)
            if len(docs)>1: d['title']=d['title'][:220]+' ('+str(i+1)+'/'+str(len(docs))+')'
        if len(docs)==1: return docs[0]  # No continuation to retain.
        # Metadata is not transmitted, but still occupies helper memory.
        cost=len(json.dumps(docs,ensure_ascii=False).encode('utf-8'))
        if cost>self.max_bytes: raise ValueError('Page exceeds helper reading-section cache budget')
        with self.lock:
            now=time.monotonic()
            self.items={k:v for k,v in self.items.items() if now-v[0]<self.seconds}
            while self.items and sum(v[2] for v in self.items.values())+cost>self.max_bytes:
                del self.items[next(iter(self.items))]
            self.items[token]=(now,deepcopy(docs),cost)
        return docs[0]
    def get(self,url,text_budget=None):
        base,frag=urldefrag(url)
        if not frag.startswith('oboe-section='): return None
        try:
            token,index=frag[13:].split('.'); index=int(index)
            with self.lock:
                created,docs,_=self.items[token]
                if time.monotonic()-created>=self.seconds:
                    del self.items[token]; raise KeyError(token)
                if index<0 or index>=len(docs) or urldefrag(docs[index]['canonicalURL'])[0]!=base: raise KeyError(token)
                doc=deepcopy(docs[index]); doc['sourceURL']=url
            previous_budget=doc.get('metadata',{}).get('readingBudget',16384)
            if text_budget is not None and int(text_budget)<previous_budget:
                # Reflow this section only; its original next/previous actions
                # remain explicit at the end, so none of its text is discarded.
                prefix='oboe-original-'+secrets.token_hex(4)+'-'
                for link in doc['links']:
                    if link['id'].startswith('oboe-section-'):
                        link['id']=prefix+link['id'];link['label']='Continue page' if link['label']=='Next reading section' else 'Previous section group'
                for block in doc['blocks']:
                    if block['id']=='oboe-section-links':
                        block['id']=prefix+'navigation';block['linkRefs']=[prefix+ref for ref in block['linkRefs']]
                        block['text']=' | '.join(l['label'] for l in doc['links'] if l['id'].startswith(prefix))
                doc['title']=doc.get('metadata',{}).get('readingTitle',doc['title'])
                if 'figures' in doc['metadata']:
                    doc['metadata']['imageCandidates']=doc['metadata']['figures']
                return paginate(doc,text_budget=text_budget)
            return doc
        except (KeyError,ValueError,IndexError):
            raise ValueError('Reading section expired. Reload the original page.')

sections=ReadingSections()

def collapse_headlines(doc):
    """Merge adjacent desktop/mobile headlines only when destinations agree."""
    links={link['id']:link['href'] for link in doc['links']}
    blocks=[]
    unused=set()
    aliases={}
    for block in doc['blocks']:
        prev=blocks[-1] if blocks else None
        if (prev and 'heading' in (prev['kind'],block['kind'])
                and prev['kind'] in ('heading','paragraph') and block['kind'] in ('heading','paragraph')
                and len(block['text'])>=12 and prev['text'].strip()==block['text'].strip()
                and not prev.get('faces') and not block.get('faces')):
            a,b=prev['linkRefs'],block['linkRefs']
            if len(a)<=1 and len(b)<=1 and (a or b) and (not a or not b or links[a[0]]==links[b[0]]):
                kept,dropped=(prev,block) if a else (block,prev)
                if dropped['kind']=='heading':
                    kept['kind']='heading'
                    kept['styleHints']=dropped['styleHints']
                aliases[dropped['id']]=kept['id']
                unused.update(dropped['linkRefs'])
                blocks[-1]=kept
                continue
        blocks.append(block)
    if aliases:
        for image in doc.get('metadata',{}).get('imageCandidates',[]):
            while image.get('after') in aliases:
                image['after']=aliases[image['after']]
        doc['blocks']=blocks
        unused.difference_update(ref for block in blocks for ref in block['linkRefs'])
        doc['links']=[link for link in doc['links'] if link['id'] not in unused]


def paginate(doc, partial=False, text_budget=None):
    from fetch_document import fit_document
    from oboe_limits import HELPER_HIGH_THRESHOLD,HELPER_NEWTON_HIGH_LINKS,HELPER_NEWTON_LINKS
    link_limit=HELPER_NEWTON_HIGH_LINKS if text_budget is not None and int(text_budget)>=HELPER_HIGH_THRESHOLD else HELPER_NEWTON_LINKS
    original=deepcopy(doc)
    collapse_headlines(original)
    # Keep forms available even if a long language/navigation list precedes them.
    get_forms={f['id'] for f in original['forms'] if f['method'].lower()=='get'}
    forms=[b for b in original['blocks'] if b['kind']=='form' and b['id'] in get_forms]
    pending=forms+[b for b in original['blocks'] if b not in forms]
    expanded=[]
    by_id={l['id']:l for l in original['links']}
    for b in pending:
        refs=b.get('linkRefs',[])
        if len(refs)>70:
            if 'starts' not in b:
                cursor = 0
                b['starts'] = {}
                for ref in refs:
                    label = by_id[ref]['label']
                    at = b['text'].find(label, cursor)
                    if at >= 0:
                        b['starts'][ref] = at
                        cursor = at + len(label)
            offset=0
            for start in range(0,len(refs),70):
                part=refs[start:start+70];end=len(b['text'])
                if start+70<len(refs):
                    end=b['starts'].get(refs[start+70],end)
                piece=b.copy();piece['id']+='-'+str(start);piece['linkRefs']=part
                piece['starts']={ref:b['starts'][ref]-offset for ref in part if ref in b['starts']}
                piece['text']=b['text'][offset:end]
                piece['faces']=[(max(0,l-offset),min(end,r)-offset,v) for l,r,v in b.get('faces',[]) if r>offset and l<end]
                offset=end
                expanded.append(piece)
            for image in original.get('metadata',{}).get('imageCandidates',[]):
                if image.get('after')==b['id']: image['after']=piece['id']
        else: expanded.append(b)
    # Keep images in document order across sections, with the existing six
    # view limit per Newton document. Group by anchor before cutting the text.
    from helper_images import ImageSelection
    pictures = {}
    for im in ImageSelection().candidates(original, in_order=True):
        if len(im['src'])<=1024 and max(im.get('width') or 0, im.get('height') or 0)<=100000:
            anchor=im.get('after') or ''
            pictures[anchor]=pictures.get(anchor,0)+1
    pending=expanded
    original['blocks']=pending
    referenced={r for b in pending for r in b.get('linkRefs',[])}
    docs=[]
    while pending and len(docs)<128:
        candidate=original.copy()  # fit_document copies the bounded candidate before mutation
        selected=[];refs=0
        slots = 0 if docs else pictures.get('',0)
        for b in pending:
            count_images=pictures.get(b['id'],0)
            if selected and slots+count_images>6:break
            slots+=count_images
            count=len(b.get('linkRefs',[]))
            if selected and refs+count>link_limit-6:break
            selected.append(b);refs+=count
        candidate['blocks']=selected
        wanted={r for b in selected for r in b.get('linkRefs',[])}
        candidate['links']=[l for l in original['links'] if l['id'] in wanted or (not docs and l['id'] not in referenced)]
        fitted=fit_document(candidate,partial,text_budget=text_budget)
        from oboe_limits import HELPER_TEXT_MIN,HELPER_TEXT_MAX,HELPER_NEWTON_TEXT_BYTES
        fitted.setdefault('metadata',{})['readingBudget']=HELPER_NEWTON_TEXT_BYTES if text_budget is None else max(HELPER_TEXT_MIN,min(HELPER_TEXT_MAX,int(text_budget)))
        fitted['metadata']['readingTitle']=original.get('metadata',{}).get('readingTitle',original['title'])
        ids={b['id'] for b in fitted['blocks'] if b['id']!='oboe-partial'}
        if not ids: raise ValueError('Unable to fit a reading section')
        fitted['blocks']=[b for b in fitted['blocks'] if b['id']!='oboe-partial']
        # fit_document can split a very long block. Continue its remainder with
        # rebased link labels rather than silently discarding the rest.
        consumed={b['id']:b for b in fitted['blocks']}
        rest=[]
        for b in pending:
            c=consumed.get(b['id'])
            if c is None: rest.append(b);continue
            if len(c['text'])<len(b['text']):
                tail=deepcopy(b);tail['text']=b['text'][len(c['text']):]
                cut=len(c['text'])
                tail['faces']=[(max(0,l-cut),r-cut,v) for l,r,v in b.get('faces',[]) if r>cut]
                used=set(c.get('linkRefs',[]));tail['linkRefs']=[r for r in tail.get('linkRefs',[]) if r not in used]
                tail['starts']={r:at-len(c['text']) for r,at in b.get('starts',{}).items() if r not in used}
                for ref in used:
                    link=by_id[ref]
                    length=b.get('starts',{}).get(ref,0)+len(link['label'])-len(c['text'])
                    if length>0 and ref in b.get('starts',{}):
                        link['label']=link['label'][-length:]
                        tail['linkRefs'].insert(0,ref)
                        tail['starts'][ref]=0
                rest.append(tail)
        pending=rest
        if docs:
            fitted['selectedImage']=None;fitted.pop('alternateImages',None)
            fitted.get('metadata',{}).pop('imageCandidates',None)
        # A split paragraph keeps its ID. Attach pictures only after its final piece.
        ids.difference_update(b['id'] for b in rest)
        fitted['metadata']['multiplePictures']=len(original.get('metadata',{}).get('imageCandidates',[]))>1
        fitted['metadata']['figures']=[im for im in original.get('metadata',{}).get('imageCandidates',[])
            if (im.get('after') in ids or (not docs and not im.get('after')))]
        docs.append(fitted)
    if pending: docs[-1]['warnings'].append('Remaining content exceeds the helper reading-section budget.')
    if not docs: docs=[fit_document(original,partial,text_budget=text_budget)]
    if partial:
        message='Partial page: the source exceeded the helper input limit.'
        docs[0]['warnings'].append(message)
        docs[0]['blocks'].insert(0,dict(id='oboe-source-partial',kind='paragraph',text=message,styleHints=['body'],linkRefs=[]))
    return sections.put(docs)
