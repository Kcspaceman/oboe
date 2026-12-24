"""Small LAN discovery protocol; HTTP health verification precedes selection."""
import ipaddress
import json
import re
import secrets
import socket
import threading
import time
from urllib.request import build_opener, ProxyHandler, Request

DISCOVERY_PORT = 19880
NEWTON_GROUP = '239.255.198.80'


def local_addresses():
    addresses = set()
    try:
        addresses.update(item[4][0] for item in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET))
    except OSError:
        pass
    return sorted((a for a in addresses if not ipaddress.ip_address(a).is_loopback and not ipaddress.ip_address(a).is_link_local),
                  key=lambda a: (not ipaddress.ip_address(a).is_private, a))


def healthy(address):
    try:
        request = Request(address.rstrip('/')+'/health', headers={'User-Agent':'OboeDiscovery/1'})
        with build_opener(ProxyHandler({})).open(request, timeout=1) as response:
            payload = json.loads(response.read(4096))
        return payload.get('service') == 'oboe-helper' and payload.get('ok') is True
    except (OSError, ValueError):
        return False


class DiscoveryResponder:
    def __init__(self, http_port, bind='0.0.0.0', port=DISCOVERY_PORT):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.bind((bind, port))
        self.socket.settimeout(.25)
        self.port = self.socket.getsockname()[1]
        self.http_port = http_port
        self.addresses = local_addresses() if bind == '0.0.0.0' else [bind]
        # Some emulator network backends cannot forward limited broadcasts.
        if bind == '0.0.0.0':
            from network_policy import local_peer
            for address in self.addresses:
                if local_peer(address):
                    try:
                        membership = socket.inet_aton(NEWTON_GROUP) + socket.inet_aton(address)
                        self.socket.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, membership)
                    except OSError:
                        pass  # Broadcast discovery still works on this interface.
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        last = 0
        while not self.stopped.is_set():
            try:
                data, peer = self.socket.recvfrom(1024)
                from network_policy import local_peer
                if not local_peer(peer[0]): continue
                # Only advertise the interface that would reply to this Newton.
                match = re.fullmatch(rb'OboeFind1\|([0-9-]{3,32})', data)
                if match:
                    if time.monotonic()-last < .1:
                        continue
                    last = time.monotonic()
                    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
                        route.connect(peer)
                        address = route.getsockname()[0]
                    if local_peer(address):
                        reply = b'OboeHere1|' + match[1] + f'|{address}|{self.http_port}'.encode()
                        self.socket.sendto(reply, peer)
                    continue
                request = json.loads(data)
                if not isinstance(request, dict): continue
                nonce = request.get('nonce', '')
                if request.get('query') != 'oboe-helper-v1' or not isinstance(nonce,str) or len(nonce) != 16:
                    continue
                if time.monotonic()-last < .1:
                    continue
                last = time.monotonic()
                body = dict(service='oboe-helper', nonce=nonce, port=self.http_port, addresses=self.addresses)
                self.socket.sendto(json.dumps(body).encode(), peer)
            except socket.timeout:
                pass
            except (OSError, ValueError, TypeError):
                if self.stopped.is_set(): break

    def close(self):
        self.stopped.set()
        self.thread.join(timeout=1)
        self.socket.close()


def discover(timeout=1.0, port=DISCOVERY_PORT, targets=None, allow_loopback=False):
    nonce = secrets.token_hex(8)
    query = json.dumps(dict(query='oboe-helper-v1', nonce=nonce)).encode()
    candidates = set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        probe.bind(('0.0.0.0', 0))
        for target in targets or ['127.0.0.1', '255.255.255.255']:
            try: probe.sendto(query, (target, port))
            except OSError: pass
        deadline = time.monotonic()+timeout
        while time.monotonic() < deadline:
            probe.settimeout(max(.01, deadline-time.monotonic()))
            try:
                data, peer = probe.recvfrom(2048)
                payload = json.loads(data)
                if not isinstance(payload, dict): continue
                if payload.get('nonce') != nonce or payload.get('service') != 'oboe-helper': continue
                http_port = payload.get('port')
                if not isinstance(http_port, int) or not 1 <= http_port <= 65535: continue
                addresses = payload.get('addresses', []) if ipaddress.ip_address(peer[0]).is_loopback else [peer[0]]
                for address in addresses[:16]:
                    ip = ipaddress.ip_address(address)
                    if ip.version != 4 or ip.is_unspecified or ip.is_multicast: continue
                    if ip.is_loopback and not allow_loopback: continue
                    candidates.add('http://'+str(ip)+':'+str(http_port))
            except socket.timeout:
                break
            except (OSError, ValueError, TypeError):
                continue
    return [address for address in sorted(candidates) if healthy(address)]
