#!/usr/bin/env python3
# fwd_latency.py <host> <port> <group address M/MI/S> [--n N] [--gap SECONDS] [--limit SECONDS]
# eibnetmux 2.0.10 forwarder wake-up check: client A (real HPAIs) and client B (NAT mode) connect; A sends N
# GroupValue_Reads with short random gaps. Measured per read: A's L_Data.con (server forwarder -> originator),
# B's forwarded L_Data.ind (server forwarder -> other client) and the GroupValue_Response from the bus at A
# (client forwarder -> interface -> server forwarder). Fails if any latency exceeds --limit (default 1.0 s) or a
# frame is missing. Before 2.0.10 single frames waited for the forwarder's next timed wake-up (up to 5 s).
import socket, struct, sys, time, threading, random
a = sys.argv[1:]; DST = (a[0], int(a[1])); GA = a[2]
N = int(a[a.index('--n') + 1]) if '--n' in a else 100
GAP = float(a[a.index('--gap') + 1]) if '--gap' in a else 0.05
LIMIT = float(a[a.index('--limit') + 1]) if '--limit' in a else 1.0
m, mi, s_ = map(int, GA.split('/')); G = (m << 11) | (mi << 8) | s_; G16 = struct.pack('>H', G)
def hdr(svc, b): return struct.pack('>BBHH', 6, 0x10, svc, 6 + len(b)) + b
NATH = bytes([8, 1, 0, 0, 0, 0, 0, 0])
class Client:
    def __init__(s, name, nat):
        s.name = name; s.sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.sk.bind((DST[0] if DST[0].startswith('127.') else '0.0.0.0', 0)); ip, port = s.sk.getsockname()
        s.h = NATH if nat else bytes([8, 1]) + socket.inet_aton(ip) + struct.pack('>H', port)
        s.sk.settimeout(5); s.sk.sendto(hdr(0x0205, s.h + s.h + bytes([4, 4, 2, 0])), DST)
        p = s.sk.recv(1024); assert p[2:4] == b'\x02\x06' and p[7] == 0, p.hex()
        s.ch = p[6]; s.ia = struct.unpack('>H', p[18:20])[0]; s.seq = 0; s.ev = []; s.ctl = []; s.stop = False
        s.lock = threading.Lock(); s.sk.settimeout(None); threading.Thread(target=s.rx, daemon=True).start()
        print('%s: channel %d%s' % (name, s.ch, ' (NAT)' if nat else ''), flush=True)
    def rx(s):
        while not s.stop:
            try: p = s.sk.recv(1024)
            except OSError: return
            if p[2:4] == b'\x04\x20':
                s.sk.sendto(hdr(0x0421, bytes([4, p[7], p[8], 0])), DST); c = p[10:]
                if len(c) >= 11 and c[6:8] == G16:
                    with s.lock: s.ev.append((time.monotonic(), c))
            elif p[2:4] == b'\x02\x0a': s.ctl.append(p)
    def read(s):
        cemi = bytes([0x11, 0, 0xbc, 0xe0]) + struct.pack('>HH', 0, G) + bytes([1, 0, 0])
        s.sk.sendto(hdr(0x0420, bytes([4, s.ch, s.seq & 0xff, 0]) + cemi), DST); s.seq += 1
    def close(s):
        s.sk.sendto(hdr(0x0209, bytes([s.ch, 0]) + s.h), DST); end = time.time() + 3
        while time.time() < end and not s.ctl: time.sleep(0.05)
        s.stop = True; return s.ctl[0][7] if s.ctl else None
A = Client('A', False); B = Client('B', True)
time.sleep(0.5)
with A.lock: A.ev.clear()
with B.lock: B.ev.clear()
sent = []
for i in range(N):
    t = time.monotonic(); A.read(); sent.append(t)
    # wait for this read's confirmation, indication and response before the next one, so every frame can be
    # attributed (and a late one is measured, not hidden behind the next read)
    end = t + LIMIT + 5
    while time.monotonic() < end:
        with A.lock: con = [x for x in A.ev if x[1][0] == 0x2e and x[0] >= t]; rsp = [x for x in A.ev if x[1][0] == 0x29 and x[1][10] & 0xc0 == 0x40 and x[0] >= t]
        with B.lock: ind = [x for x in B.ev if x[1][0] == 0x29 and x[1][10] & 0xc0 == 0 and x[0] >= t]
        if con and ind and rsp: break
        time.sleep(0.002)
    with A.lock: A.ev = [x for x in A.ev if x[0] >= t]
    if i % 25 == 24: print('  %d reads' % (i + 1), flush=True)
    sent[-1] = (t, con[0][0] - t if con else None, ind[0][0] - t if ind else None, rsp[0][0] - t if rsp else None)
    if any(x is None or x > LIMIT for x in sent[-1][1:]):
        print('  slow/missing read %d sent %s: con %s ind %s rsp %s' % (i + 1, time.strftime('%H:%M:%S', time.localtime(time.time() - (time.monotonic() - t))) +
              '.%03d' % int(((time.time() - (time.monotonic() - t)) % 1) * 1000), *[('%.3f s' % x) if x is not None else 'missing' for x in sent[-1][1:]]), flush=True)
    with A.lock: A.ev.clear()
    with B.lock: B.ev.clear()
    time.sleep(random.uniform(0, GAP))
FAIL = []
for k, name in ((1, 'A L_Data.con'), (2, 'B L_Data.ind'), (3, 'A GroupValue_Response')):
    v = [x[k] for x in sent if x[k] is not None]; miss = sum(1 for x in sent if x[k] is None)
    v.sort(); slow = sum(1 for x in v if x > LIMIT)
    print('%-22s n=%d missing=%d median=%.1f ms p95=%.1f ms max=%.1f ms >%.1fs: %d' % (name, len(v), miss,
          1000 * v[len(v) // 2] if v else -1, 1000 * v[int(len(v) * 0.95)] if v else -1, 1000 * v[-1] if v else -1, LIMIT, slow), flush=True)
    if miss or slow: FAIL.append('%s: %d missing, %d slower than %.1f s' % (name, miss, slow, LIMIT))
for c in (A, B):
    st = c.close()
    if st != 0: FAIL.append('%s DISCONNECT -> %s' % (c.name, st))
print('RESULT:', 'PASS' if not FAIL else 'FAIL (%d): %s' % (len(FAIL), '; '.join(FAIL)))
sys.exit(1 if FAIL else 0)
