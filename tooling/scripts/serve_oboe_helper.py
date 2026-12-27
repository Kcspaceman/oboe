from __future__ import annotations

import http.client
from html import escape
import argparse
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse

from export_newton_wire import document_to_wire
from fetch_document import fetch_document, fetch_bytes, image_bytes
from helper_state import HelperState, VERSION
from helper_discovery import DiscoveryResponder, DISCOVERY_PORT, local_addresses
from preview_renderer import PreviewRenderer, PreviewError
from helper_images import ImageJobs, ImageSelection
import re
import sys
import base64
import os
import threading
import struct
import oboe_limits as limits
import oboe_updates
import network_policy
from release_feed import Feed, CONFIG
from update_alerts import Alerts, github_release
from oboe_limits import HELPER_IMAGE_BYTES, IMAGE_WIDTH, IMAGE_HEIGHT
from urllib.parse import quote
from reduce_fixture import reduce_html_file


def page_bundle(doc, raster):
    """Enforce the Newton limit after image preparation and continuation links."""
    doc = dict(doc)
    peers = list(doc.get('alternateImages', ()))
    doc['alternateImages'] = peers
    wire = document_to_wire(doc).encode('utf-8')
    if doc.get('figures'):
        doc['figures']=list(doc['figures'])
        while doc['figures'] and len(wire)>limits.HELPER_NEWTON_WIRE_BYTES:
            doc['figures'].pop()
            wire=document_to_wire(doc).encode('utf-8')
    if len(wire) > limits.HELPER_NEWTON_WIRE_BYTES:
        # The Newton requests images by src; an extra copy of that address
        # is optional. Keep the primary image and as many peers as fit.
        for index, peer in enumerate(peers):
            peers[index] = {**peer, 'storageRef': ''}
        if doc.get('selectedImage') and not doc['selectedImage'].get('storageRef','').startswith('oboe-image:'):
            doc['selectedImage'] = {**doc['selectedImage'], 'storageRef': ''}
        wire = document_to_wire(doc).encode('utf-8')
        while peers and len(wire) > limits.HELPER_NEWTON_WIRE_BYTES:
            peers.pop()
            wire = document_to_wire(doc).encode('utf-8')
    if len(wire) > limits.HELPER_NEWTON_WIRE_BYTES and doc.get('selectedImage'):
        doc['selectedImage'] = None
        doc.pop('imageState', None)
        raster = b''
        wire = document_to_wire(doc).encode('utf-8')
    if len(wire) > limits.HELPER_NEWTON_WIRE_BYTES or len(raster) > limits.HELPER_PAGE_RASTER_BYTES:
        raise ValueError('Prepared page exceeds the Newton bundle limit')
    return b'OBP2' + struct.pack('>II', len(wire), len(raster)) + wire + raster


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Serve reduced Newton Document IR over local HTTP.")
    parser.add_argument("--bind", default="127.0.0.1", help="Address to bind")
    parser.add_argument("--port", type=int, default=8080, help="Port to listen on")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "fixtures/sites",
        help="Fixture directory to reduce",
    )
    parser.add_argument(
        "--base-url",
        default="http://fixtures.local/",
        help="Base URL used in emitted documents",
    )
    parser.add_argument("--preview", action="store_true", help="Enable optional Chromium snapshots")
    parser.add_argument("--discovery-port", type=int, default=DISCOVERY_PORT, help="LAN discovery UDP port; 0 disables discovery")
    parser.add_argument("--updates-dir", type=Path,
                        help="Optional private Oboe release folder (also OBOE_UPDATE_DIR)")
    parser.add_argument("--watch-stdin", action="store_true", help=argparse.SUPPRESS)
    parser.set_defaults(development=False)
    if Path(__file__).with_name("chatgpt_session.py").is_file():
        parser.add_argument("--development", action="store_true", help="Enable repository fixtures and experimental chat")
    return parser.parse_args()


def make_handler(root: Path, base_url: str, state=None, renderer=None, chat=None, updates_dir=None, development=False, feed=None, home=None) -> type[BaseHTTPRequestHandler]:
    state = state or HelperState()
    renderer = renderer or PreviewRenderer()
    fetch_slots = threading.BoundedSemaphore(6)
    transfers = set()
    transfer_lock = threading.Lock()
    staging = threading.Lock()
    switching = threading.Event()
    switch_key = os.environ.pop("OBOE_TRAY_UPGRADE","")
    tray = bool(re.fullmatch("[0-9a-f]{32}",switch_key))
    def notify(message):
        print('OBOE_NOTICE_'+switch_key+' '+message,flush=True)
    alerts = Alerts(home,updates_dir,feed,lambda:state.snapshot()['newtonClients'],
                    notify if tray else None, lookup=github_release) if home else None
    image_selection = ImageSelection()
    image_jobs = ImageJobs(image_selection)
    if development and chat is None:
        from chatgpt_session import ChatGPTSession
        chat = ChatGPTSession()
    class OboeHelperHandler(BaseHTTPRequestHandler):
        scheduler = alerts
        metrics = state
        preview_renderer = renderer
        chat_session = chat
        fixture_root = root
        public_base_url = base_url.rstrip("/") + "/"

        def send_response(self, code, message=None):
            # NHttpLib parses response headers in NewtonScript. Avoid the
            # Python version banner and clock field on private Oboe RPCs.
            if getattr(self, "headers", {}).get("User-Agent", "").endswith(" Oboe/3"):
                self.log_request(code)
                self.send_response_only(code, message)
            else:
                super().send_response(code, message)

        def end_headers(self):
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            super().end_headers()

        def local_admin(self):
            host = self.headers.get("Host", "")
            port = self.server.server_port
            return (self.client_address[0] in ("127.0.0.1", "::1") and
                    host in (f"127.0.0.1:{port}",f"localhost:{port}"))

        def handle(self):
            self.connection.settimeout(30)
            if not network_policy.local_peer(self.client_address[0]) and self.client_address[0]!=self.connection.getsockname()[0]:
                return
            try:
                super().handle()
            except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
                pass  # A browser may cancel a superseded navigation.

        def helper_origin(self):
            address,port=self.connection.getsockname()[:2]
            return "http://"+address+":"+str(port)

        def do_POST(self):
            if self.path.startswith('/api/') and self.path!='/api/chatgpt/connect':
                if (not self.local_admin() or self.headers.get('Origin')!='http://'+self.headers.get('Host','')
                        or self.headers.get('Content-Type')!='application/json'):
                    return self.write_json(403,dict(error='Local dashboard only'))
                try:
                    size=int(self.headers.get('Content-Length','0'))
                    if not 0<size<=512:
                        raise ValueError()
                    data=json.loads(self.rfile.read(size))
                    if self.path=='/api/clear':
                        from reader_document import sections
                        if state.snapshot()['activeRequests']:
                            return self.write_json(409,dict(error='Wait for transfers to finish'))
                        with image_jobs.lock:
                            if any(not task.done() for _,_,task in image_jobs.items.values()):
                                return self.write_json(409,dict(error='Wait for image jobs to finish'))
                            image_jobs.items.clear()
                        with sections.lock: sections.items.clear()
                        with image_selection.lock: image_selection.alternates.clear()
                        with renderer.cache_lock: renderer.cache.clear()
                        with state.lock:
                            state.newtons.clear()
                            state.recent.clear()
                        return self.write_json(200,dict(cleared=True))
                    if alerts and self.path=='/api/automatic' and type(data['enabled']) is bool:
                        return self.write_json(200,alerts.set_enabled(data['enabled']))
                    if feed and self.path=='/api/stage' and data.get('approved') is True:
                        if switching.is_set() or not staging.acquire(blocking=False):
                            return self.write_json(409,dict(error='Already preparing an update'))
                        try:
                            dest=feed.stage(data['tag'])
                            restart=tray and bool(data.get('restart')) and (dest/'Oboe Helper.exe').is_file()
                            if restart:
                                with transfer_lock: switching.set()
                                with image_jobs.lock:
                                    busy=any(not job.done() for _,_,job in image_jobs.items.values())
                                if busy or state.snapshot()['activeRequests'] or renderer.lock.locked() or transfers:
                                    switching.clear()
                                    return self.write_json(409,dict(error='Finish transfers before restarting'))
                                path=base64.b64encode(str(dest).encode()).decode()
                                version=feed.info()['helper']
                                self.write_json(200,dict(restarting=True))
                                print('OBOE_SWITCH_'+switch_key+' '+path+' '+version,flush=True)
                                return
                            return self.write_json(200,dict(folder=str(dest),restarting=restart))
                        except Exception:
                            switching.clear()
                            raise
                        finally:
                            staging.release()
                except Exception:
                    return self.write_json(400,dict(error='Could not verify or stage this release'))
                return self.write_json(404,dict(error='Option unavailable'))
            if not chat:
                self.write_json(404, {"error": "not_found"})
                return
            # Opening a logged-in browser is an explicit, same-origin PC action.
            origin=self.headers.get("Origin", "")
            expected="http://"+self.headers.get("Host", "")
            local=self.client_address[0] in {"127.0.0.1","::1",*local_addresses()}
            if self.path!="/api/chatgpt/connect" or not local or origin!=expected or self.headers.get("Content-Type")!="application/json":
                self.write_json(403,{"error":"Connect ChatGPT from the dashboard on this PC."});return
            self.write_json(200,chat.start())

        def do_GET(self) -> None:
            transfer = urlparse(self.path).path in ('/fetch','/image','/preview','/download','/updates/download')
            if not transfer:
                return self.serve_get()
            with transfer_lock:
                if switching.is_set():
                    return self.write_text(503,'Helper restarting')
                transfers.add(self)
            try:
                return self.serve_get()
            finally:
                with transfer_lock:
                    transfers.discard(self)

        def serve_get(self):
            if self.path.startswith('/api/') and not self.local_admin():
                return self.write_json(403,dict(error='Open the dashboard on the helper PC'))
            agent = self.headers.get("User-Agent", "")
            parsed = urlparse(self.path)
            if "Oboe/" in agent:
                version = parse_qs(parsed.query).get("clientVersion", [""])[0]
                if not re.fullmatch(r"\d{1,3}\.\d{1,3}\.\d{1,3}(-(?:beta|rc)\.\d{1,4}(\.\d{1,3})?)?", version):
                    version = ""
                if state.newton_contact(self.client_address[0], version):
                    print("Newton contact confirmed", flush=True)
            # Oboe already knows the binary format at these private endpoints.
            # Keep no-store and explicit framing, including pair negotiation.
            self.compact = agent.endswith(" Oboe/3") and (
                parsed.path.startswith("/bench/") or
                parsed.path == "/image" or
                (parsed.path == "/fetch" and parse_qs(parsed.query).get("bundle") == ["1"]))
            if parsed.path in ("/bench/32", "/bench/64"):
                size = 32768 if parsed.path == "/bench/32" else 65536
                self.write_binary(200, bytes(range(256)) * (size // 256), "application/octet-stream")
                return
            if parsed.path in ("/bench/fixed", "/bench/chunked", "/bench/close"):
                # Deterministic local data only. One byte past the receive slab.
                payload = bytes(range(256)) * 64 + b"\0"
                if parsed.path == "/bench/fixed" and self.headers.get("Connection", "").lower() == "keep-alive":
                    self.write_binary(200, payload, "application/octet-stream", pair=True)
                    return
                self.send_response(200)
                if not self.compact:
                    self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Cache-Control", "no-store")
                if not self.compact:
                    self.send_header("Connection", "close")
                self.close_connection = True
                if parsed.path == "/bench/fixed":
                    self.send_header("Content-Length", str(len(payload)))
                elif parsed.path == "/bench/chunked":
                    self.send_header("Transfer-Encoding", "chunked")
                    payload = b"4000\r\n" + payload[:-1] + b"\r\n1\r\n\0\r\n0\r\n\r\n"
                self.end_headers()
                self.wfile.write(payload)
                return
            if chat and parsed.path in {"/chat","/chat/send"}:
                query=parse_qs(parsed.query);job=(query.get("job") or [None])[0];error=None
                try:
                    if parsed.path=="/chat/send":
                        submitted=chat.submit(self.client_address[0],(query.get("token") or [""])[0],(query.get("nonce") or [""])[0],(query.get("prompt") or [""])[0]);job=submitted["id"]
                    base=self.helper_origin()
                    body=chat.html(self.client_address[0],base,job_id=job)
                    self.write_binary(200,body.encode(),"text/html; charset=utf-8")
                except ValueError as exc:
                    body="<html><head><title>ChatGPT</title></head><body><h1>ChatGPT</h1><p>"+escape(str(exc))+"</p><p><a href="+escape(self.helper_origin()+"/chat",quote=True)+">Return to conversation</a></p></body></html>"
                    self.write_binary(200,body.encode(),"text/html; charset=utf-8")
                return
            if parsed.path in {"/updates/check", "/updates/download"}:
                query = parse_qs(parsed.query)
                field = 'installed' if parsed.path.endswith('/check') else 'release'
                value = (query.get(field) or [''])[0]
                if not 1<=len(value)<=7 or not value.isascii() or not value.isdigit():
                    self.write_text(HTTPStatus.BAD_REQUEST, 'Invalid release number')
                elif field=='installed':
                    self.write_binary(HTTPStatus.OK, feed.check(int(value)) if feed else oboe_updates.check(updates_dir, int(value)), 'text/plain; charset=utf-8')
                else:
                    try:
                        digest = (query.get('sha256') or [''])[0]
                        body = feed.download(int(value),digest) if feed else oboe_updates.download(updates_dir,int(value),digest)
                    except (ValueError,OSError,KeyError,TypeError):
                        self.write_text(HTTPStatus.GONE,'Release unavailable. Check for updates again.')
                    else:
                        self.write_binary(HTTPStatus.OK,body,'application/x-newton-compatible-pkg')
                return
            if parsed.path in {"/fetch", "/image", "/preview", "/download"}:
                if not fetch_slots.acquire(blocking=False):
                    return self.write_text(503,"Helper busy")
                try: self.handle_fetch(parsed)
                finally: fetch_slots.release()
                return
            if parsed.path == "/":
                body = Path(__file__).with_name("helper_dashboard.html").read_bytes()
                self.write_binary(200, body, "text/html; charset=utf-8")
                return
            if parsed.path == "/assets/newton-2100.png":
                asset = Path(__file__).resolve().parents[2]/"helper/assets/newton-2100.png"
                self.write_binary(200, asset.read_bytes(), "image/png")
                return
            if parsed.path == "/api/diagnostics":
                snapshot = state.snapshot()
                report = {key: snapshot[key] for key in (
                    "version", "uptimeSeconds", "counts", "meanMilliseconds",
                    "activeRequests", "imageFailures", "returnedBytes", "imageSourceBytes", "imageReturnedBytes")}
                report.update(previews=renderer.available, newtonSeen=bool(snapshot["newtonClients"]))
                self.write_json(200, report)
                return
            if alerts and parsed.path in ("/api/feed","/api/release"):
                return self.write_json(200,alerts.check() if parsed.path=="/api/release" else alerts.info())
            if parsed.path == "/api/feed":
                return self.write_json(200,dict(feed.info(),tray=tray) if feed else dict(channel='private'))
            if parsed.path == "/api/release":
                if feed:
                    feed.refresh(True)
                    return self.write_json(200,dict(feed.info(),tray=tray))
                fields = oboe_updates.check(updates_dir, 0).decode("ascii").split("\t")
                result = dict(status=fields[1])
                if fields[1] == "available":
                    result.update(version=fields[3], bytes=int(fields[4]))
                self.write_json(200, result)
                return
            if parsed.path == "/api/status":
                payload = state.snapshot()
                bind, port = self.server.server_address
                addresses = local_addresses() if bind == "0.0.0.0" else ([] if bind.startswith("127.") else [bind])
                payload.update(service="oboe-helper", helperAddresses=["http://"+ip+":"+str(port) for ip in addresses], listeningAddress=list(self.server.server_address),
                               preview=renderer.status(), imageFormats=["GIF", "PNG", "JPEG", "WebP"],
                               limits={k: v for k, v in vars(limits).items() if k.isupper() and isinstance(v, int)})
                self.write_json(HTTPStatus.OK, payload)
                return
            if parsed.path == "/health":
                self.write_json(HTTPStatus.OK, {"ok": True, "service": "oboe-helper", "version": VERSION, "preview": renderer.status()})
                return
            if development and parsed.path == "/reduce":
                self.handle_reduce(parsed)
                return
            if development and parsed.path == "/reduce-wire":
                self.handle_reduce_wire(parsed)
                return
            if development and parsed.path == "/index":
                self.handle_index()
                return
            self.write_json(
                HTTPStatus.NOT_FOUND,
                {"error": "not_found", "message": f"No endpoint for {parsed.path}"},
            )

        def handle_fetch(self, parsed):
            query = parse_qs(parsed.query)
            url = (query.get('url') or [''])[0]
            kind = parsed.path[1:]
            started = state.begin()
            ok = False
            error = ''
            original = returned = 0
            try:
                job = (query.get('image_token') or [''])[0] if kind == 'image' else ''
                if not url and not job:
                    raise PreviewError('Provide an HTTP(S) URL', 400)
                if kind == 'download':
                    data, _, _ = fetch_bytes(url, limits.PACKAGE_DOWNLOAD_BYTES)
                    if len(data)<52 or data[:8] not in {b'package0', b'package1'} or struct.unpack_from('>I',data,28)[0]!=len(data):
                        raise ValueError('Invalid or truncated Newton package')
                    directory, parts = struct.unpack_from('>II', data, 44)
                    if not 1 <= parts <= 1024 or not 52+32*parts <= directory <= len(data):
                        raise ValueError('Invalid Newton package directory')
                    original = returned = len(data)
                    self.write_binary(200, data, 'application/x-newton-compatible-pkg')
                    ok = True
                elif job:
                    if len(job) != 32:
                        raise ValueError('Invalid image job')
                    image_doc, raster = image_jobs.result(job, self.client_address[0])
                    url = image_doc['sourceURL']
                    body = page_bundle(image_doc, raster)
                    returned = len(body)
                    original = image_doc['metadata'].get('imageSourceBytes', 0)
                    self.write_binary(200, body, 'application/x-oboe-bundle')
                    ok = bool(raster)
                    if not ok: error = image_doc.get('imageMessage', 'No usable image was available')
                elif kind in {'image', 'preview'}:
                    width = int((query.get('width') or [IMAGE_WIDTH])[0])
                    height = int((query.get('height') or [IMAGE_HEIGHT])[0])
                    if kind == 'preview':
                        session=(query.get('session') or [''])[0]
                        if session: session=self.client_address[0]+'|'+session
                        body = renderer.for_session(url,width,height,session) if session else renderer.capture(url,width,height)
                    else:
                        if query.get('figure')==['1']:
                            data,_,_=fetch_bytes(url,limits.HELPER_IMAGE_BYTES,seconds=8)
                            body=image_bytes(data,width,height,reading=True)
                            original=len(data)
                        else:
                            body, original = image_selection.retry(url,width,height)
                    returned = len(body)
                    self.write_binary(200, body, 'application/x-oboe-image')
                    ok = True
                else:
                    bundled=(query.get('bundle') or [''])[0]=='1'
                    budget=int((query.get('textBudget') or [limits.HELPER_NEWTON_TEXT_BYTES])[0])
                    if chat and urlparse(url).hostname in {'chatgpt.com','www.chatgpt.com'}:
                        from reader_document import prepare_html,paginate
                        from reduce_fixture import NewtonIRParser
                        parser=NewtonIRParser(url,fetch_mode='helper')
                        parser.feed(prepare_html(chat.html(self.client_address[0],self.helper_origin())));parser.close()
                        doc=parser.build_document();doc['version']=2
                        doc=paginate(doc,text_budget=budget)
                    else:
                        doc = fetch_document(url, reading_sections=bundled, text_budget=budget,
                                             browser_enabled=renderer.available)
                    if bundled and query.get('reading')==['1']:
                        # Keep the normal single-image bundle fast path for older clients
                        # and pages with only one image. Multi-image pages fetch on sight.
                        pool=doc.get('metadata',{}).get('figures',[])
                        metadata=doc.setdefault('metadata',{})
                        metadata['readingRaster']=True
                        if metadata.get('multiplePictures'):
                            metadata['imageCandidates']=pool
                        figures=image_selection.candidates({'metadata':{'imageCandidates':pool}}, in_order=True)
                        figures=[im for im in figures if len(im['src'])<=1024 and max(im.get('width') or 0,im.get('height') or 0)<=100000]
                        if len(figures)>1 or (figures and not doc.get('selectedImage')) or (
                                doc.get('metadata',{}).get('multiplePictures') and
                                (not figures or figures[0]['src']!=doc['selectedImage']['src'])):
                            doc['figures']=sorted(figures[:6],key=lambda im:im['order'])
                            doc['selectedImage']=None
                            doc.pop('alternateImages',None)
                    if query.get("imageLinks")==["1"]:
                        for picture in doc.get("figures", []):
                            target=picture.get("href","")
                            if target.startswith(("http://","https://")) and len(target)<=1024:
                                picture["tapURL"]=target
                        if doc.get("selectedImage"):
                            for candidate in doc.get("metadata",{}).get("imageCandidates",[]):
                                target=candidate.get("href","")
                                if candidate.get("src")==doc["selectedImage"]["src"] and target.startswith(("http://","https://")) and len(target)<=1024:
                                    doc["selectedImage"]["tapURL"]=target
                                if target.startswith(("http://","https://")) and len(target)<=1024:
                                    candidate["tapURL"]=target
                    if doc.get("figures") and query.get("images")==["1"]:
                        image_selection.measure(doc["figures"])
                    image_selection.remember(doc)
                    raster=b''
                    if bundled and (query.get('images') or ['1'])[0]=='1' and doc.get('selectedImage'):
                        width=int((query.get('width') or [IMAGE_WIDTH])[0]);height=int((query.get('height') or [IMAGE_HEIGHT])[0])
                        if query.get('reading')==['1'] and not doc['blocks'] and not doc['forms'] and not doc['links']:
                            width=min(IMAGE_WIDTH,int(query.get('fitWidth',[width])[0]))
                            height=min(365,int(query.get('fitHeight',[height])[0]))
                        if (query.get('imageFollow') or ['0'])[0]=='1':
                            raster=image_jobs.prepare(doc,width,height,self.client_address[0])
                        else:
                            raster=image_selection.render(doc,width,height)
                    session=(query.get('session') or [''])[0]
                    if session: session=self.client_address[0]+'|'+session
                    if bundled and session and doc['status'] in {'ok','redirected'} and renderer.available:
                        pw=int((query.get('previewWidth') or [292])[0]);ph=int((query.get('previewHeight') or [357])[0])
                        if (query.get('previewSiteMenu') or ['0'])[0]=='1':
                            if any(block['kind']=='menu' and 'mainNav' in block.get('styleHints',[]) for block in doc['blocks']):
                                ph -= limits.PREVIEW_MENU_INSET
                            ph = min(ph, limits.PREVIEW_HEIGHT)
                        renderer.warm(doc['canonicalURL'],pw,ph,session)
                    if doc.get('selectedImage') and not doc['selectedImage'].get('storageRef','').startswith('oboe-image:'):
                        doc['selectedImage']['storageRef'] = '/image?url=' + quote(doc['selectedImage']['src'], safe='')
                    if (query.get('imageChoices') or ['0'])[0]!='1' and doc.get('alternateImages'):
                        selected=doc.get('selectedImage');area=(selected.get('width',0)*selected.get('height',0)) if selected else 0
                        doc['alternateImages']=[im for im in doc['alternateImages'] if im['width']*im['height']==area]
                    if bundled:
                        body=page_bundle(doc,raster)
                        returned=len(body)
                        pair = (self.request_version == "HTTP/1.1"
                                and self.headers.get("Connection", "").lower() == "keep-alive"
                                and query.get("pair") == ["1"]
                                and (doc.get("selectedImage") or {}).get("storageRef", "").startswith("oboe-image:"))
                        self.write_binary(HTTPStatus.OK, body, 'application/x-oboe-bundle', pair=pair)
                        raster_bytes=struct.unpack_from('>I',body,8)[0]
                        if raster_bytes:
                            state.embedded_image(doc.get('metadata',{}).get('imageSourceBytes',0),raster_bytes)
                    else:
                        text=document_to_wire(doc)
                        returned=len(text.encode('utf-8'))
                        self.write_text(HTTPStatus.OK,text)
                    ok = doc['status'] in {'ok', 'redirected'}
                    if not ok:
                        error = '; '.join(doc.get('warnings', [])) or doc['status']
            except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
                error='Newton disconnected before completion'
            except (OSError, ValueError, http.client.HTTPException) as exc:
                error = str(exc)
                self.write_json(getattr(exc, 'status', HTTPStatus.BAD_GATEWAY), {'error': error})
            except Exception as exc:
                # An internal preparation fault must still produce a terminated
                # document, rather than leave Newton waiting on a dead connection.
                error='Helper could not prepare this page ('+type(exc).__name__+'). Retry or check the helper dashboard.'
                if development:
                    import traceback
                    traceback.print_exc()
                if kind=='fetch':
                    from fetch_document import error_document
                    wire=document_to_wire(error_document(url,'networkError',error)).encode('utf-8')
                    if (query.get('bundle') or [''])[0]=='1':
                        body=b'OBP2'+struct.pack('>II',len(wire),0)+wire
                        self.write_binary(HTTPStatus.OK, body, 'application/x-oboe-bundle')
                    else:self.write_text(HTTPStatus.OK,wire.decode('utf-8'))
                else:self.write_json(HTTPStatus.INTERNAL_SERVER_ERROR,{'error':error})
            finally:
                state.finish(started, kind, url, ok, error, original, returned)

        def write_binary(self, status, body, content_type, pair=False):
            self.send_response(status)
            if pair:
                self.connection.settimeout(30)
                self.close_connection = False
                self.send_header("Connection", "keep-alive")
                self.send_header("X-Oboe-Pair", "1")
            if not self.compact:
                self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def handle_index(self) -> None:
            entries = []
            for html_path in sorted(self.fixture_root.rglob("*.html")):
                rel = html_path.relative_to(self.fixture_root).as_posix()
                entries.append(
                    {
                        "path": f"/{rel}",
                        "reduceURL": f"/reduce?path=/{rel}",
                        "wireURL": f"/reduce-wire?path=/{rel}",
                    }
                )
            self.write_json(
                HTTPStatus.OK,
                {
                    "service": "oboe-helper",
                    "endpoints": [
                        "/health",
                        "/index",
                        "/reduce?path=/basic-html/index.html",
                        "/reduce-wire?path=/basic-html/index.html",
                    ],
                    "fixtures": entries,
                },
            )

        def handle_reduce(self, parsed) -> None:
            query = parse_qs(parsed.query)
            relative_path = (query.get("path") or [None])[0]
            if not relative_path:
                self.write_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "missing_path", "message": "Provide ?path=/basic-html/index.html"},
                )
                return

            target = self.resolve_fixture_path(relative_path)
            if target is None or not target.exists() or not target.is_file():
                self.write_json(
                    HTTPStatus.NOT_FOUND,
                    {"error": "fixture_not_found", "message": f"Unknown fixture: {relative_path}"},
                )
                return

            source_url = urljoin(self.public_base_url, relative_path.lstrip("/"))
            document = reduce_html_file(target, source_url=source_url)
            document["fetchMode"] = "helper"
            self.write_json(HTTPStatus.OK, document)

        def handle_reduce_wire(self, parsed) -> None:
            query = parse_qs(parsed.query)
            relative_path = (query.get("path") or [None])[0]
            if not relative_path:
                self.write_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "missing_path", "message": "Provide ?path=/basic-html/index.html"},
                )
                return

            target = self.resolve_fixture_path(relative_path)
            if target is None or not target.exists() or not target.is_file():
                self.write_json(
                    HTTPStatus.NOT_FOUND,
                    {"error": "fixture_not_found", "message": f"Unknown fixture: {relative_path}"},
                )
                return

            source_url = urljoin(self.public_base_url, relative_path.lstrip("/"))
            document = reduce_html_file(target, source_url=source_url)
            document["fetchMode"] = "helper"
            self.write_text(HTTPStatus.OK, document_to_wire(document))

        def resolve_fixture_path(self, relative_path: str) -> Path | None:
            candidate = (self.fixture_root / relative_path.lstrip("/")).resolve()
            try:
                candidate.relative_to(self.fixture_root.resolve())
            except ValueError:
                return None
            return candidate

        def log_message(self, format: str, *args) -> None:  # noqa: A003
            if getattr(self,"path","").partition("?")[0] in {"/api/status","/health"}: return
            # Never log request targets or user-supplied error text.
            code = args[1] if format.startswith('"%s"') and len(args)>1 else None
            print(self.log_date_time_string(), "HTTP", code if str(code).isdigit() else "request error")

        def write_json(self, status: HTTPStatus, payload: dict) -> None:
            body = json.dumps(payload, indent=2).encode("utf-8")
            self.send_response(status)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def write_text(self, status: HTTPStatus, payload: str) -> None:
            body = payload.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return OboeHelperHandler


def main() -> int:
    args = parse_args()
    root = args.root.resolve()
    if args.development and not root.exists():
        raise SystemExit(f"Fixture root does not exist: {root}")

    home = Path(__file__).resolve().parents[2]
    network_policy.configure(home)
    updates_dir = args.updates_dir or oboe_updates.configured_folder(home)
    feed = None
    if (home/CONFIG).is_file() and (updates_dir is None or updates_dir==home/'releases'):
        feed = Feed(home)
        updates_dir = None
    handler = make_handler(root, args.base_url, renderer=PreviewRenderer(args.preview), updates_dir=updates_dir, development=args.development, feed=feed, home=home)
    server = ThreadingHTTPServer((args.bind, args.port), handler)
    handler.scheduler.start()
    discovery = None
    if args.discovery_port:
        try:
            discovery = DiscoveryResponder(server.server_port, args.bind, args.discovery_port)
            print("LAN discovery ready on UDP "+str(discovery.port), flush=True)
        except OSError as error:
            print("LAN discovery unavailable: "+str(error)+"; HTTP still works.", flush=True)
    print("Oboe helper "+VERSION, flush=True)
    print("Update channel: "+(feed.channel if feed else "local package"), flush=True)
    addresses = local_addresses() if args.bind == "0.0.0.0" else [args.bind]
    for address in addresses:
        print("Newton helper address: http://"+address+":"+str(server.server_port), flush=True)
    dashboard_host = "127.0.0.1" if args.bind == "0.0.0.0" else args.bind
    print("Dashboard on this PC: http://"+dashboard_host+":"+str(server.server_port)+"/", flush=True)
    capability = handler.preview_renderer.status()
    print("Live preview: "+("ready" if capability['available'] else capability['reason']), flush=True)
    print("Waiting for a Newton request. Contact will be confirmed here.", flush=True)
    if args.watch_stdin:
        def watch_parent():
            sys.stdin.readline()
            server.shutdown()
        threading.Thread(target=watch_parent, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if handler.chat_session: handler.chat_session.close()
        if discovery: discovery.close()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
