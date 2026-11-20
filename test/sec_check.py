#!/usr/bin/env python3
# sec_check.py <eibnetmux port> <client-ip> ... : KNXnet/IP tunnelling clients from several loopback source addresses.
# Per client: CONNECT status, then group write, group read and a point-to-point T_Connect to 1.1.10 with the
# TUNNELLING_ACK status for each; finally an extra group write from the first client and which clients receive it.
import socket, struct, sys, time
PORT = int(sys.argv[1]); IPS = sys.argv[2:]; DST = ('127.0.0.1', PORT)
def hdr(svc, b): return struct.pack('>BBHH', 6, 0x10, svc, 6 + len(b)) + b
class C:
    def __init__(s, ip, n):
        s.ip = ip; s.n = n; s.sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.sk.bind((ip, 0))
        s.port = s.sk.getsockname()[1]; s.ch = None; s.seq = 0; s.ind = []
        s.hpai = bytes([8, 1]) + socket.inet_aton(ip) + struct.pack('>H', s.port)
    def recv(s, t):
        end = time.time() + t
        while True:
            s.sk.settimeout(max(0.01, end - time.time()))
            try: p, a = s.sk.recvfrom(1024)
            except (socket.timeout, BlockingIOError): return None
            if p[2:4] == b'\x04\x20':               # tunnelling request from eibnetmux: ack, remember L_Data.ind
                s.sk.sendto(hdr(0x0421, bytes([4, p[7], p[8], 0])), DST)
                if p[10] == 0x29: s.ind.append(p[10:].hex())
                continue
            return p
    def connect(s):
        s.sk.sendto(hdr(0x0205, s.hpai + s.hpai + bytes([4, 4, 2, 0])), DST)
        p = s.recv(2)
        if p is None: return 'no response (dropped)'
        if p[7] != 0: return 'status 0x%02x' % p[7]
        s.ch = p[6]; return 'ok, channel %d, data endpoint %s:%d' % (s.ch, socket.inet_ntoa(p[10:14]), struct.unpack('>H', p[14:16])[0])
    def tun(s, cemi):
        if s.ch is None: return '-'
        s.sk.sendto(hdr(0x0420, bytes([4, s.ch, s.seq, 0]) + cemi), DST)
        p = s.recv(2)
        while p is not None and p[2:4] != b'\x04\x21': p = s.recv(2)
        s.seq = (s.seq + 1) & 0xff
        if p is None: return 'no ack'
        return 'ack 0x%02x%s' % (p[9], ' (ok)' if p[9] == 0 else ' (E_NOT_AUTHORIZED)' if p[9] == 5 else '')
    def close(s):
        if s.ch is not None:
            s.sk.sendto(hdr(0x0209, bytes([s.ch, 0]) + s.hpai), DST); s.recv(1)
def gw(main, sub, n): return struct.pack('>H', (main << 11) | (sub << 8) | n)
cs = [C(ip, i + 1) for i, ip in enumerate(IPS)]
for c in cs:
    print('%-11s CONNECT: %s' % (c.ip, c.connect()))
for c in cs:
    w = c.tun(bytes([0x11, 0, 0xBC, 0xE0, 0, 0]) + gw(0, 0, c.n) + bytes([1, 0x00, 0x81]))
    r = c.tun(bytes([0x11, 0, 0xBC, 0xE0, 0, 0]) + gw(0, 1, c.n) + bytes([1, 0x00, 0x00]))
    p = c.tun(bytes([0x11, 0, 0xB0, 0x60, 0, 0, 0x11, 0x0A, 0, 0x80]))
    if p.startswith('ack 0x00'): c.tun(bytes([0x11, 0, 0xB0, 0x60, 0, 0, 0x11, 0x0A, 0, 0x81]))   # T_Disconnect again
    print('%-11s group write 0/0/%d: %-28s group read 0/1/%d: %-28s T_Connect 1.1.10: %s' % (c.ip, c.n, w, c.n, r, p))
time.sleep(0.5)
for c in cs: c.recv(0.3); c.ind.clear()
src = cs[0]
src.tun(bytes([0x11, 0, 0xBC, 0xE0, 0, 0]) + gw(0, 2, 99) + bytes([1, 0x00, 0x81]))
time.sleep(0.5)
for c in cs[1:]:
    c.recv(0.5)
    got = any(x.endswith('0263' + '0100' + '81') or '0263' in x for x in c.ind)
    print('%-11s receives the group write 0/2/99 from %s: %s' % (c.ip, src.ip, 'yes' if got else 'no' if c.ch is not None else '- (not connected)'))
for c in cs: c.close()
