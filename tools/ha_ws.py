"""Minimal HA websocket client (stdlib only; token z .mcp.json). Usage: python3 tools/ha_ws.py '<json cmd>' ...
   Např. přiřazení místnosti: {"type":"config/device_registry/update","device_id":"…","area_id":"koupelna_dolni"}"""
import base64, json, os, socket, struct, sys
TOK = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".mcp.json")))["mcpServers"]["homeassistant"]["headers"]["Authorization"].split()[-1]
HOST, PORT = 'homeassistant.local', 8123

def send(s, obj):
    data = json.dumps(obj).encode()
    hdr = bytearray([0x81])
    n = len(data)
    if n < 126: hdr.append(0x80 | n)
    elif n < 65536: hdr += bytes([0x80 | 126]) + struct.pack('>H', n)
    else: hdr += bytes([0x80 | 127]) + struct.pack('>Q', n)
    mask = os.urandom(4); hdr += mask
    s.sendall(bytes(hdr) + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

def recvn(s, n):
    b = b''
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c: raise EOFError
        b += c
    return b

def recv(s):
    msg = b''
    while True:
        h = recvn(s, 2); fin = h[0] & 0x80; op = h[0] & 0x0F; n = h[1] & 0x7F
        if n == 126: n = struct.unpack('>H', recvn(s, 2))[0]
        elif n == 127: n = struct.unpack('>Q', recvn(s, 8))[0]
        msg += recvn(s, n)
        if fin and op in (1, 0): return json.loads(msg)

s = socket.create_connection((HOST, PORT), timeout=15)
key = base64.b64encode(os.urandom(16)).decode()
s.sendall(f"GET /api/websocket HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
resp = b''
while b'\r\n\r\n' not in resp: resp += s.recv(1024)
assert b' 101 ' in resp.split(b'\r\n')[0], resp[:100]
recv(s)  # auth_required
send(s, {"type": "auth", "access_token": TOK}); a = recv(s); assert a['type'] == 'auth_ok', a
for i, cmd in enumerate(sys.argv[1:], start=1):
    c = json.loads(cmd); c['id'] = i; send(s, c)
    while True:
        r = recv(s)
        if r.get('id') == i: break
    print(json.dumps({'cmd': c.get('type'), 'success': r.get('success'), 'error': r.get('error'),
                      'result': (r.get('result') or {}).get('name_by_user') or (r.get('result') or {}).get('name') if isinstance(r.get('result'), dict) else None,
                      'area': (r.get('result') or {}).get('area_id') if isinstance(r.get('result'), dict) else None,
                      'disabled': (r.get('result') or {}).get('disabled_by') if isinstance(r.get('result'), dict) else None}, ensure_ascii=False))
s.close()
