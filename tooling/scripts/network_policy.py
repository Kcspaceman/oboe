"""Network boundaries used by the production service and its disposable workers."""
import ipaddress
import os
import socket
from urllib.parse import urlsplit

LAN = tuple(map(ipaddress.ip_network, ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','fc00::/7')))
def local_peer(host):
    ip = ipaddress.ip_address(host)
    return ip.is_loopback or any(ip in net for net in LAN)

def allowed(address, port):
    ip = ipaddress.ip_address(address)
    ip = getattr(ip, 'ipv4_mapped', None) or ip
    if ip.is_global and not ip.is_multicast and not ip.is_reserved:
        return True
    return local_peer(str(ip)) and f'{ip}:{port}' in os.environ.get('OBOE_LAN_TARGETS','').split(',')

def check(url):
    if os.environ.get('OBOE_RESTRICT_NETWORK') != '1':
        return
    parts = urlsplit(url)
    port = parts.port or (443 if parts.scheme=='https' else 80)
    try:
        results = socket.getaddrinfo(parts.hostname,port,type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError('Could not resolve destination') from exc
    if not results or not all(allowed(row[4][0],port) for row in results):
        raise ValueError('Private destination not allowed by helper settings')

def configure(root):
    path = root/'oboe-intranet.txt'
    values = []
    if path.exists():
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            value = line.partition('#')[0].strip()
            if not value:
                continue
            host, _, port = value.rpartition(':')
            if not local_peer(host) or not 1 <= int(port) <= 65535:
                raise ValueError('Expected a private IP:port in oboe-intranet.txt')
            values.append(f'{ipaddress.ip_address(host)}:{int(port)}')
    os.environ['OBOE_LAN_TARGETS'] = ','.join(values)
    os.environ['OBOE_RESTRICT_NETWORK'] = '1'

def connect(address, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, source_address=None):
    # Check the exact address passed to connect, even if DNS has changed.
    host, port = address
    failure = OSError('No permitted address')
    for family, kind, proto, _, dest in socket.getaddrinfo(host,port,type=socket.SOCK_STREAM):
        if not allowed(dest[0],port):
            raise ValueError('Destination blocked')
        sock = socket.socket(family,kind,proto)
        try:
            if timeout is not socket._GLOBAL_DEFAULT_TIMEOUT:
                sock.settimeout(timeout)
            if source_address:
                sock.bind(source_address)
            sock.connect(dest)
            return sock
        except OSError as exc:
            sock.close()
            failure = exc
    raise failure


def browser_options():
    """Per-worker SOCKS5 TCP relay. Resolve at connect time, including redirects."""
    if os.environ.get('OBOE_RESTRICT_NETWORK') != '1':
        return {}
    import select
    import socketserver
    import threading

    class Relay(socketserver.StreamRequestHandler):
        rbufsize = 0
        timeout = 10

        def take(self, count):
            data = bytearray()
            while len(data) < count:
                piece = self.request.recv(count-len(data))
                if not piece:
                    raise EOFError()
                data.extend(piece)
            return bytes(data)

        def handle(self):
            try:
                protocol, count = self.take(2)
                if protocol != 5 or 0 not in self.take(count):
                    return
                self.request.sendall(b'\x05\x00')
                if self.take(3) != b'\x05\x01\x00':
                    return
                kind = self.take(1)[0]
                if kind == 3:
                    host = self.take(self.take(1)[0]).decode('ascii')
                elif kind in (1,4):
                    host = str(ipaddress.ip_address(self.take(4 if kind==1 else 16)))
                else:
                    return
                port = int.from_bytes(self.take(2),'big')
                with connect((host,port),10) as remote:
                    self.request.sendall(b'\x05\x00\x00\x01'+bytes(6))
                    while True:
                        ready = select.select([self.request,remote],[],[],10)[0]
                        if not ready:
                            return
                        for source in ready:
                            chunk = source.recv(32768)
                            if not chunk:
                                return
                            (remote if source is self.request else self.request).sendall(chunk)
            except (OSError,ValueError,EOFError):
                return

    server = socketserver.ThreadingTCPServer(('127.0.0.1',0),Relay)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever,daemon=True).start()
    return dict(proxy=dict(server='socks5://127.0.0.1:'+str(server.server_address[1]),bypass='<-loopback>'),
                args=['--force-webrtc-ip-handling-policy=disable_non_proxied_udp','--disable-quic'])
