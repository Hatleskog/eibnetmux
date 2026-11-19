import socket, struct, sys, time
DST = ('127.0.0.1', int(sys.argv[1]))
def hdr(svc, b): return struct.pack('>BBHH', 6, 0x10, svc, 6 + len(b)) + b
class C:
    def __init__(s):
        s.sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.sk.bind(('127.0.0.1', 0)); ip, port = s.sk.getsockname()
        s.h = bytes([8, 1]) + socket.inet_aton(ip) + struct.pack('>H', port); s.sk.settimeout(5)
        s.sk.sendto(hdr(0x0205, s.h + s.h + bytes([4, 4, 2, 0])), DST); p = s.sk.recv(1024); s.ch = p[6]; s.seq = 0; s.sk.settimeout(0.05)
    def send(s, dst, tpdu):
        cemi = bytes([0x11, 0, 0xb0, 0x60, 0, 0]) + struct.pack('>H', dst) + bytes([len(tpdu) - 1]) + tpdu
        s.sk.sendto(hdr(0x0420, bytes([4, s.ch, s.seq & 0xff, 0]) + cemi), DST); s.seq += 1; s.drain()
    def drain(s):
        end = time.time() + 0.1
        while time.time() < end:
            try: p = s.sk.recv(1024)
            except socket.timeout: continue
            if p[2:4] == b'\x04\x20': s.sk.sendto(hdr(0x0421, bytes([4, p[7], p[8], 0])), DST)
    def close(s): s.sk.sendto(hdr(0x0209, bytes([s.ch, 0]) + s.h), DST)
A = C(); B = C(); D = 0x1E01
A.send(D, bytes([0x80]))
for i in range(15): B.send(D, bytes([0x80]))
t = time.time()
while time.time() - t < 61:
    A.send(D, bytes([0x80])); A.drain(); B.drain(); time.sleep(2.5)
B.send(D, bytes([0x80])); time.sleep(0.5); A.send(D, bytes([0x81])); A.close(); B.close(); print('done')
