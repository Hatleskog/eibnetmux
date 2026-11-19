#!/usr/bin/env python3
# owner_check.py <host> <port> [--ga M/MI/S] [--wait SECONDS] [--reads N]
# eibnetmux 2.0.8 channel owner check: two tunnelling clients (A normal HPAIs, B NAT mode 0.0.0.0:0) connect and
# heartbeat; an intruder socket (other source port) heartbeats/disconnects/tunnels on A's channel and must get
# E_CONNECTION_ID (0x21) / no ack; heartbeat for a non-existent channel gets 0x21; A and B still work afterwards.
# --ga: A sends a GroupValue_Read to this group address: A must get L_Data.con, B the forwarded L_Data.ind.
# Without --ga: wait up to --wait seconds (default 60) for bus traffic on both A and B.
# 2.0.10, with --ga: (e) forwarder latency: A sends --reads (default 20) more GroupValue_Reads one after the other;
# A's L_Data.con and B's L_Data.ind must each arrive within 1 s (until 2.0.9 single frames waited up to 5 s).
import socket, struct, sys, time, threading, queue
a = sys.argv[1:]; DST = (a[0], int(a[1]))
GA = a[a.index('--ga') + 1] if '--ga' in a else None
WAIT = float(a[a.index('--wait') + 1]) if '--wait' in a else 60
READS = int(a[a.index('--reads') + 1]) if '--reads' in a else 20
FAIL = []
def fail(m): FAIL.append(m); print('  FAIL:', m, flush=True)
def ok(m): print('  ok:', m, flush=True)
def hdr(svc, b): return struct.pack('>BBHH', 6, 0x10, svc, 6 + len(b)) + b
def hpai_of(s): ip, port = s.getsockname(); return bytes([8, 1]) + socket.inet_aton(ip) + struct.pack('>H', port)
NATH = bytes([8, 1, 0, 0, 0, 0, 0, 0])

class Client:
    def __init__(self, name, nat):
        self.name = name; self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); self.s.bind((DST[0] if DST[0].startswith('127.') else '0.0.0.0', 0))
        self.h = NATH if nat else hpai_of(self.s); self.q = queue.Queue(); self.ind = []; self.con = []; self.seq = 0; self.tl = []
        self.s.settimeout(5)
        self.s.sendto(hdr(0x0205, self.h + self.h + bytes([4, 4, 2, 0])), DST)
        p = self.s.recv(1024); assert p[2:4] == b'\x02\x06', p.hex()
        self.ch, st = p[6], p[7]
        if st: raise SystemExit('%s connect status 0x%02x' % (name, st))
        print('%s: channel %d from local port %d%s' % (name, self.ch, self.s.getsockname()[1], ' (NAT)' if nat else ''), flush=True)
        self.s.settimeout(None); self.stop = False
        threading.Thread(target=self.rx, daemon=True).start()
    def rx(self):
        while not self.stop:
            try: p = self.s.recv(1024)
            except OSError: return
            svc = p[2:4]
            if svc == b'\x04\x20':
                self.s.sendto(hdr(0x0421, bytes([4, p[7], p[8], 0])), DST)
                cemi = p[10:]
                (self.con if cemi[0] == 0x2e else self.ind).append(cemi); self.tl.append((time.monotonic(), cemi))
            else: self.q.put(p)
    def wait(self, svc, t=3):
        end = time.time() + t
        while time.time() < end:
            try: p = self.q.get(timeout=max(0.01, end - time.time()))
            except queue.Empty: break
            if p[2:4] == svc: return p
        return None
    def heartbeat(self):
        self.s.sendto(hdr(0x0207, bytes([self.ch, 0]) + self.h), DST); p = self.wait(b'\x02\x08')
        return None if p is None else p[7]
    def disconnect(self):
        self.s.sendto(hdr(0x0209, bytes([self.ch, 0]) + self.h), DST); p = self.wait(b'\x02\x0a')
        self.stop = True; return None if p is None else p[7]

A = Client('A', False); B = Client('B', True)
print('(a) heartbeats from the owners')
for c in (A, B):
    st = c.heartbeat(); (ok if st == 0 else fail)('%s heartbeat channel %d -> %s' % (c.name, c.ch, st))

print('(b) intruder (other source port) on channel %d' % A.ch)
X = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); X.bind((DST[0] if DST[0].startswith('127.') else '0.0.0.0', 0)); X.settimeout(3)
def xreq(svc, body, rsvc):
    X.sendto(hdr(svc, body), DST)
    try:
        while True:
            p = X.recv(1024)
            if p[2:4] == rsvc: return p
    except socket.timeout: return None
p = xreq(0x0207, bytes([A.ch, 0]) + hpai_of(X), b'\x02\x08')
(ok if p and p[7] == 0x21 else fail)('intruder CONNECTIONSTATE_REQUEST channel %d -> %s' % (A.ch, p[6:8].hex() if p else None))
p = xreq(0x0207, bytes([A.ch, 0]) + NATH, b'\x02\x08')
(ok if p and p[7] == 0x21 else fail)('intruder CONNECTIONSTATE_REQUEST (NAT HPAI) channel %d -> %s' % (A.ch, p[6:8].hex() if p else None))
p = xreq(0x0209, bytes([A.ch, 0]) + hpai_of(X), b'\x02\x0a')
(ok if p and p[7] == 0x21 else fail)('intruder DISCONNECT_REQUEST channel %d -> %s' % (A.ch, p[6:8].hex() if p else None))
# tunnelling request from the intruder: L_Data.req GroupValue_Read to 0/0/0 is never sent - must not be acked or forwarded
p = xreq(0x0420, bytes([4, A.ch, 0, 0]) + bytes.fromhex('1100bce0000000000100'), b'\x04\x21')
(ok if p is None else fail)('intruder TUNNELLING_REQUEST channel %d -> %s' % (A.ch, 'no ack' if p is None else p.hex()))
st = A.heartbeat(); (ok if st == 0 else fail)('A heartbeat after intruder -> %s (channel still open)' % st)

print('(c) heartbeat for a non-existent channel')
for ch in (250,):
    p = xreq(0x0207, bytes([ch, 0]) + hpai_of(X), b'\x02\x08')
    (ok if p and p[7] == 0x21 else fail)('CONNECTIONSTATE_REQUEST channel %d -> %s' % (ch, p[6:8].hex() if p else None))
used = {A.ch, B.ch}; free = next(c for c in range(1, 9) if c not in used)
p = xreq(0x0207, bytes([free, 0]) + hpai_of(X), b'\x02\x08')
print('  info: channel %d (probably free or another client) -> %s' % (free, p[6:8].hex() if p else None))
if p and p[7] != 0x21: fail('foreign/free channel %d answered 0x%02x' % (free, p[7]))

print('(a) frames')
if GA:
    m, mi, s = map(int, GA.split('/')); g = (m << 11) | (mi << 8) | s
    A.s.sendto(hdr(0x0420, bytes([4, A.ch, A.seq, 0]) + bytes([0x11, 0, 0xbc, 0xe0, 0, 0]) + struct.pack('>H', g) + bytes([1, 0, 0])), DST); A.seq += 1
    ack = A.wait(b'\x04\x21'); (ok if ack and ack[9] == 0 else fail)('A TUNNELLING_ACK -> %s' % (ack[6:10].hex() if ack else None))
end = time.time() + (10 if GA else WAIT)
while time.time() < end and not ((A.con if GA else A.ind) and B.ind): time.sleep(0.2)
print('  A: %d L_Data.con, %d L_Data.ind; B: %d L_Data.ind' % (len(A.con), len(A.ind), len(B.ind)))
for c in A.con[:2] + A.ind[:2] + B.ind[:3]: print('   ', c.hex(' '))
if GA and not A.con: fail('A got no L_Data.con')
if not GA and not A.ind: fail('A got no bus frames')
if not B.ind: fail('B got no bus frames')
if GA:
    print('(e) forwarder latency: %d GroupValue_Reads to %s' % (READS, GA))
    g16 = struct.pack('>H', g); lc = []; li = []
    for i in range(READS):
        A.tl.clear(); B.tl.clear(); t = time.monotonic()
        A.s.sendto(hdr(0x0420, bytes([4, A.ch, A.seq & 0xff, 0]) + bytes([0x11, 0, 0xbc, 0xe0, 0, 0]) + g16 + bytes([1, 0, 0])), DST); A.seq += 1
        end = t + 6; c1 = i1 = None
        while time.monotonic() < end and not (c1 and i1):
            c1 = c1 or next((x[0] for x in list(A.tl) if x[1][0] == 0x2e and x[1][6:8] == g16), None)
            i1 = i1 or next((x[0] for x in list(B.tl) if x[1][0] == 0x29 and x[1][6:8] == g16 and x[1][10] & 0xc0 == 0), None)
            time.sleep(0.002)
        lc.append(c1 - t if c1 else None); li.append(i1 - t if i1 else None)
        time.sleep(0.02 * (i % 4))
    for name, v in (('A L_Data.con', lc), ('B L_Data.ind', li)):
        got = sorted(x for x in v if x is not None); slow = sum(1 for x in got if x > 1.0); miss = len(v) - len(got)
        (ok if got and not slow and not miss else fail)('%s: n=%d missing=%d median %.1f ms max %.1f ms, >1 s: %d' % (
            name, len(got), miss, 1000 * got[len(got) // 2] if got else -1, 1000 * got[-1] if got else -1, slow))
for c in (A, B):
    st = c.heartbeat(); (ok if st == 0 else fail)('%s heartbeat -> %s' % (c.name, st))
for c in (A, B):
    st = c.disconnect(); (ok if st == 0 else fail)('%s DISCONNECT channel %d -> %s' % (c.name, c.ch, st))
p = xreq(0x0207, bytes([A.ch, 0]) + hpai_of(X), b'\x02\x08')
print('  after disconnect: heartbeat channel %d -> %s' % (A.ch, p[6:8].hex() if p else None))
print('RESULT:', 'PASS' if not FAIL else 'FAIL (%d): %s' % (len(FAIL), '; '.join(FAIL)))
sys.exit(1 if FAIL else 0)
