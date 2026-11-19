#!/usr/bin/env python3
"""KNXnet/IP tunnelling sequence counter checks against eibnetmux --eib_server (loopback only).
usage: proto_check.py <mux_eib_port>"""
import socket, struct, sys, time
MUX = ('127.0.0.1', int(sys.argv[1]))
def hdr(svc, body): return struct.pack('>BBHH', 6, 0x10, svc, 6 + len(body)) + body
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(('127.0.0.1', 0))
hp = bytes([8, 1]) + socket.inet_aton('127.0.0.1') + struct.pack('>H', s.getsockname()[1])
s.sendto(hdr(0x0205, hp + hp + bytes([4, 4, 2, 0])), MUX); s.settimeout(3); p = s.recv(1024); ch = p[6]
print('connected channel %d status %d CRD individual address %d.%d.%d' % (ch, p[7], p[18] >> 4, p[18] & 15, p[19]))
def tun(seq, ga_sub):
    cemi = bytes([0x11, 0, 0xBC, 0xE0, 0, 0, 0x19, ga_sub, 1, 0, 0x81])      # write 3/1/<ga_sub> = 1
    s.sendto(hdr(0x0420, bytes([4, ch, seq, 0]) + cemi), MUX)
def acks(t=0.7):
    out = []; s.settimeout(t)
    try:
        while True:
            p = s.recv(1024); svc = struct.unpack('>H', p[2:4])[0]
            if svc == 0x0421: out.append((p[8], p[9]))
            elif svc == 0x0420: s.sendto(hdr(0x0421, bytes([4, ch, p[8], 0])), MUX)
    except socket.timeout: return out
tun(0, 1); print('seq 0 (new)          -> acks', acks())
tun(0, 1); print('seq 0 (repeated)     -> acks', acks(), '  (gateway must see 3/1/1 once)')
tun(7, 2); print('seq 7 (out of order) -> acks', acks(), '  (none: discarded without ack)')
tun(1, 3); print('seq 1 (next)         -> acks', acks())
s.sendto(hdr(0x0207, bytes([ch, 0]) + hp), MUX); s.settimeout(2); p = s.recv(1024)
print('CONNECTIONSTATE after the test -> status 0x%02x' % p[7])
s.sendto(hdr(0x0209, bytes([ch, 0]) + hp), MUX)
