"""The OBOE-DOC 2 contract. Empty fields and semantic references are significant."""
from __future__ import annotations
from copy import deepcopy
from urllib.parse import urlsplit
from oboe_limits import WIRE_BYTES, DOCUMENT_BYTES, BLOCKS, LINKS, FIELDS, IMAGE_ALTERNATIVES

def escape(value):
    return str('' if value is None else value).replace('\\','\\\\').replace('\t','\\t').replace('\r','\\r').replace('\n','\\n')

def unescape(value):
    out=[]; i=0
    while i<len(value):
        if value[i]=='\\':
            i+=1
            if i==len(value) or value[i] not in 'nrt\\': raise ValueError('Invalid wire escape')
            out.append({'n':'\n','r':'\r','t':'\t','\\':'\\'}[value[i]])
        else: out.append(value[i])
        i+=1
    return ''.join(out)

def utf16_length(value): return len(value.encode("utf-16-le"))//2

def row(kind,*fields): return '\t'.join([kind,*(escape(f) for f in fields)])

def link_position(block, ref, label, cursor):
    at = block.get("starts", {}).get(ref)
    if at is None:  # historical fixtures and synthetic navigation
        return block["text"].find(label, cursor)
    return at if at >= cursor and block["text"].startswith(label, at) else -1


def encode(doc):
    lines=['OBOE-DOC\t2',row('TITLE',doc['title']),row('URL',doc['sourceURL']),
           row('CANON',doc['canonicalURL']),row('STATUS',doc['status']),row('FETCH',doc['fetchMode'])]
    for b in doc['blocks']:
        lines.append(row('BLOCK',b['id'],b['kind'],','.join(b.get('styleHints',[])),b['text']))
        for start,end,face in b.get('faces',()):
            if start<min(end,len(b['text'])):
                lines.append(row('FACE',b['id'],utf16_length(b['text'][:start]),utf16_length(b['text'][:end]),face))
    for im in doc.get('figures',()):
        lines.append(row('FIG',im.get('after',''),im['src'],im.get('alt','')[:120],im.get('width') or 0,im.get('height') or 0,im.get('format','')))
        if im and im.get('tapURL'): lines.append(row('TAP','figure',im['tapURL']))
    positions={}
    by_id={l['id']:l for l in doc['links']}
    for b in doc['blocks']:
        start=0
        for ref in b.get('linkRefs',[]):
            label=by_id[ref]['label']; offset=link_position(b,ref,label,start)
            if offset < 0: raise ValueError('Invalid link location')
            positions[ref]=(b['id'],utf16_length(b['text'][:max(0,offset)]),utf16_length(label)); start=max(start,offset+len(label))
    for l in doc['links']:
        block,offset,length=positions.get(l['id'],('',0,0))
        lines.append(row('LINK',l['id'],block,offset,length,l['label'],l['href'],l['kind']))
    for f in doc['forms']:
        lines.append(row('FORM',f['id'],f['method'].upper(),f['action'],f.get('submitLabel','Submit')))
        for field in f['fields']:
            lines.append(row('FIELD',f['id'],field['id'],field.get('name',''),field['type'],field.get('label') or '',field.get('value',''),int(bool(field.get('checked')))))
    im=doc.get('selectedImage')
    if im: lines.append(row('IMAGE',im.get('alt',''),im['src'],im.get('width') or 0,im.get('height') or 0,im.get('format',''),im.get('storageRef','')))
    if im and im.get('tapURL'): lines.append(row('TAP','image',im['tapURL']))
    for im in doc.get('alternateImages', []):
        lines.append(row('IMAGEALT', im.get('alt',''),im['src'],im.get('width') or 0,im.get('height') or 0,im.get('format',''),im.get('storageRef','')))
    if doc.get('downloadURL'): lines.append(row('DOWNLOAD', doc['downloadURL']))
    if doc.get('imageState')=='error': lines.append(row('IMAGESTATUS','error',doc.get('imageMessage','Image unavailable. Tap Retry.')))
    lines.extend(row('WARN',w) for w in doc['warnings']);lines.append('END')
    value='\n'.join(lines)+'\n'
    decode(value)  # validate producer output too
    return value

def decode(value):
    if len(value.encode('utf-8'))>WIRE_BYTES: raise ValueError('Wire response exceeds limit')
    lines=value.split('\n')
    if lines[0]!='OBOE-DOC\t2': raise ValueError('Unsupported wire version')
    doc={'version':2,'blocks':[],'links':[],'forms':[],'selectedImage':None,'warnings':[],'metadata':{}}
    seen=set();blocks={};forms={};ids=set();ended=False
    counts={'TAP':2,'FIG':6,'FACE':4,'TITLE':1,'URL':1,'CANON':1,'STATUS':1,'FETCH':1,'BLOCK':4,'LINK':7,'FORM':4,'FIELD':7,'IMAGE':6,'IMAGEALT':6,'DOWNLOAD':1,'IMAGESTATUS':2,'WARN':1}
    keys={'TITLE':'title','URL':'sourceURL','CANON':'canonicalURL','STATUS':'status','FETCH':'fetchMode'}
    def integer(s):
        if not s.isascii() or not s.isdigit(): raise ValueError('Invalid integer')
        return int(s)
    for line in lines[1:]:
        if ended:
            if line: raise ValueError('Data after END')
            continue
        if line=='END': ended=True;continue
        if not line: continue
        parts=line.split('\t');kind=parts.pop(0);f=[unescape(s) for s in parts]
        if kind not in counts: doc['warnings'].append('Ignored optional record: '+kind);continue
        if len(f)!=counts[kind]: raise ValueError('Malformed '+kind)
        if kind in keys:
            if kind in seen: raise ValueError('Duplicate '+kind)
            seen.add(kind);doc[keys[kind]]=f[0]
        elif kind=='FACE':
            block=blocks.get(f[0])
            start,end,face=map(integer,f[1:])
            if not block or not 0<=start<end<=utf16_length(block['text']) or not 1<=face<=15:raise ValueError('Invalid text style')
            raw=block['text'].encode('utf-16-le')
            block.setdefault('faces',[]).append((len(raw[:start*2].decode('utf-16-le')),len(raw[:end*2].decode('utf-16-le')),face))
        elif kind=='TAP':
            picture=doc['figures'][-1] if f[0]=='figure' else doc['selectedImage']
            picture['tapURL']=f[1]
        elif kind=='FIG':
            if len(doc.setdefault('figures',[]))>=6 or not f[1].startswith(('http://','https://')):raise ValueError('Invalid figure')
            doc['figures'].append(dict(after=f[0],src=f[1],alt=f[2],width=integer(f[3]),height=integer(f[4]),format=f[5]))
        elif kind=='BLOCK':
            if f[0] in blocks: raise ValueError('Duplicate block')
            b={'id':f[0],'kind':f[1],'styleHints':f[2].split(',') if f[2] else [],'text':f[3],'linkRefs':[]}
            blocks[f[0]]=b;doc['blocks'].append(b)
        elif kind=='LINK':
            if f[0] in ids: raise ValueError('Duplicate link')
            ids.add(f[0]);start=integer(f[2]);length=integer(f[3])
            if f[1]:
                if f[1] not in blocks or start+length>utf16_length(blocks[f[1]]['text']): raise ValueError('Invalid link location')
                blocks[f[1]]['linkRefs'].append(f[0])
            doc['links'].append({'id':f[0],'blockID':f[1],'start':start,'length':length,'label':f[4],'href':f[5],'kind':f[6]})
        elif kind=='FORM':
            if f[0] in forms: raise ValueError('Duplicate form')
            form={'id':f[0],'method':f[1].lower(),'action':f[2],'submitLabel':f[3],'fields':[]}
            forms[f[0]]=form;doc['forms'].append(form)
        elif kind=='FIELD':
            if f[0] not in forms or f[6] not in ['0','1']: raise ValueError('Invalid field')
            form=forms[f[0]]
            if any(x['id']==f[1] for x in form['fields']): raise ValueError('Duplicate field')
            form['fields'].append({'id':f[1],'name':f[2],'type':f[3],'label':f[4],'value':f[5],'checked':f[6]=='1'})
        elif kind=='IMAGE':
            if doc['selectedImage'] is not None: raise ValueError('Duplicate image')
            doc['selectedImage']={'alt':f[0],'src':f[1],'width':integer(f[2]),'height':integer(f[3]),'format':f[4],'storageRef':f[5]}
        elif kind=='IMAGEALT':
            images = doc.setdefault('alternateImages', [])
            if len(images) >= IMAGE_ALTERNATIVES: raise ValueError('Image alternatives limit')
            images.append({'alt':f[0],'src':f[1],'width':integer(f[2]),'height':integer(f[3]),'format':f[4],'storageRef':f[5]})
        elif kind=='DOWNLOAD':
            if 'downloadURL' in doc: raise ValueError('Duplicate download')
            if urlsplit(f[0]).scheme not in {'http', 'https'}: raise ValueError('Invalid download URL')
            doc['downloadURL'] = f[0]
        elif kind=='IMAGESTATUS':
            if f[0]!='error' or 'imageState' in doc: raise ValueError('Invalid image status')
            doc.update(imageState=f[0],imageMessage=f[1])
        elif kind=='WARN': doc['warnings'].append(f[0])
    selected = doc['selectedImage']
    for image in doc.get('alternateImages', []):
        if not selected or not image['width'] or not image['height']:
            raise ValueError('Invalid image choice')
    if not ended or seen!=set(keys): raise ValueError('Incomplete wire document')
    if any(b['kind']=='form' and b['id'] not in forms for b in doc['blocks']): raise ValueError('Missing form for block')
    if doc['status'] not in {'ok','redirected','notFound','networkError','unsupportedContent','parseError'}: raise ValueError('Invalid status')
    if doc['fetchMode'] not in {'direct','helper'}: raise ValueError('Invalid fetch mode')
    if len(doc['blocks'])>BLOCKS or len(doc['links'])>LINKS or sum(len(f['fields']) for f in doc['forms'])>FIELDS: raise ValueError('Document complexity limit')
    if sum(len(b['text'].encode('utf-8')) for b in doc['blocks'])>DOCUMENT_BYTES: raise ValueError('Document text limit')
    return doc
