#!/usr/bin/env python3
# tc_owner_check.py <host> <port> <device e.g. 1.1.10> [--ga M/MI/S] [--many LINE e.g. 1.14] [--count N]
# eibnetmux 2.0.9/2.0.10 transport connection ownership: client A (ETS-like, NAT mode) opens a transport connection to the
# device (T_Connect, DeviceDescriptorRead 43 00, T_ACK, T_Disconnect). Client B (Calimero-like) answers every
# connection-oriented frame it gets with T_Disconnect to the frame's source, and also actively sends T_Disconnect to
# the device and to the tunnel address during A's session. B must see none of A's session; A's session must complete.
# (c) 2.0.10 busy rejection: while A holds the device, B's T_Connect gets a positive L_Data.con and at once a
#     T_Disconnect from the device (A does not see it); A's session goes on (next sequence number acked).
# (e) 2.0.10 release after 6 s idle: B's T_Connect 4 s after A's last frame is still rejected, 6.5 s after it
#     is accepted (B's DeviceDescriptorRead is answered).
# (f) 2.0.10 no 32-entry limit: A opens transport connections to --count (default 40) addresses LINE.1 .. LINE.N
#     (default line 1.14, should not exist on a real bus), B's T_Connect to each must be rejected; after A's
#     T_Disconnects B's T_Connect to LINE.1 is accepted.
# --ga: group read from A and from B (each gets L_Data.con, the other the L_Data.ind, both the response).
import socket, struct, sys, time, threading
a = sys.argv[1:]; DST = (a[0], int(a[1]))
def pia(s): x = list(map(int, s.split('.'))); return (x[0] << 12) | (x[1] << 8) | x[2]
def ias(x): return '%d.%d.%d' % (x >> 12, (x >> 8) & 15, x & 0xff)
DEV = pia(a[2]); GA = a[a.index('--ga') + 1] if '--ga' in a else None
MANY = a[a.index('--many') + 1] if '--many' in a else '1.14'
COUNT = int(a[a.index('--count') + 1]) if '--count' in a else 40
FAIL = []
def fail(m): FAIL.append(m); print('  FAIL:', m, flush=True)
def ok(m): print('  ok:', m, flush=True)
def hdr(svc, b): return struct.pack('>BBHH', 6, 0x10, svc, 6 + len(b)) + b
NATH = bytes([8, 1, 0, 0, 0, 0, 0, 0])
def co(c): return len(c) >= 10 and c[1] == 0 and not (c[3] & 0x80) and (c[9] & 0xc0) != 0
def tname(t):
    if t & 0xc0 == 0x40: return 'T_Data_Connected'
    return {0x80: 'T_Connect', 0x81: 'T_Disconnect', 0xc2: 'T_ACK', 0xc3: 'T_NAK'}.get(t & 0xc3, 'T_?')

class Client:
    def __init__(s, name, nat, calimero=False):
        s.name = name; s.calimero = calimero; s.sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.sk.bind((DST[0] if DST[0].startswith('127.') else '0.0.0.0', 0))
        ip, port = s.sk.getsockname()
        s.h = NATH if nat else bytes([8, 1]) + socket.inet_aton(ip) + struct.pack('>H', port)
        s.sk.settimeout(5); s.sk.sendto(hdr(0x0205, s.h + s.h + bytes([4, 4, 2, 0])), DST)
        p = s.sk.recv(1024); assert p[2:4] == b'\x02\x06' and p[7] == 0, p.hex()
        s.ch = p[6]; s.ia = struct.unpack('>H', p[18:20])[0]; s.seq = 0
        s.ind = []; s.con = []; s.auto = 0; s.lock = threading.Lock(); s.stop = False; s.ctl = []
        print('%s: channel %d, tunnel address %s%s' % (name, s.ch, ias(s.ia), ' (NAT)' if nat else ''), flush=True)
        s.sk.settimeout(None); threading.Thread(target=s.rx, daemon=True).start()
    def rx(s):
        while not s.stop:
            try: p = s.sk.recv(1024)
            except OSError: return
            if p[2:4] == b'\x04\x20':
                s.sk.sendto(hdr(0x0421, bytes([4, p[7], p[8], 0])), DST)
                c = p[10:]; t = time.monotonic()
                with s.lock: (s.con if c[0] == 0x2e else s.ind).append((t, c))
                if s.calimero and c[0] == 0x29 and co(c) and struct.unpack('>H', c[6:8])[0] == s.ia:
                    src = struct.unpack('>H', c[4:6])[0]; s.auto += 1
                    s.send(src, bytes([0x81]))              # Calimero: unexpected transport frame -> T_Disconnect to its source
            elif p[2:4] in (b'\x04\x21', b'\x02\x08', b'\x02\x0a'): s.ctl.append(p)
    def send(s, dst, tpdu, group=False):
        cemi = bytes([0x11, 0, 0xb0 if not group else 0xbc, 0xe0 if group else 0x60]) + struct.pack('>HH', s.ia, dst) + bytes([len(tpdu) - 1]) + tpdu
        s.sk.sendto(hdr(0x0420, bytes([4, s.ch, s.seq & 0xff, 0]) + cemi), DST); s.seq += 1
    def wait(s, pred, t=3, lst='ind'):
        end = time.monotonic() + t
        while time.monotonic() < end:
            with s.lock:
                for x in getattr(s, lst):
                    if pred(x[1]): return x[1]
            time.sleep(0.02)
        return None
    def close(s):
        s.ctl.clear(); s.sk.sendto(hdr(0x0209, bytes([s.ch, 0]) + s.h), DST)
        end = time.time() + 3
        while time.time() < end and not any(p[2:4] == b'\x02\x0a' for p in s.ctl): time.sleep(0.05)
        st = [p[7] for p in s.ctl if p[2:4] == b'\x02\x0a']; s.stop = True; return st[0] if st else None

A = Client('A', True); B = Client('B', False, calimero=True)
d16 = struct.pack('>H', DEV)
def fromdev(c): return c[0] == 0x29 and c[4:6] == d16
print('(a) A: transport connection to %s; B behaves like Calimero' % ias(DEV))
t0 = time.monotonic()
A.send(DEV, bytes([0x80]))
(ok if A.wait(lambda c: c[6:8] == d16 and c[9] == 0x80, lst='con') else fail)('A got L_Data.con for T_Connect')
# B (not the owner) actively disturbs the session: T_Disconnect to the device and to the tunnel address
B.send(DEV, bytes([0x81])); B.send(B.ia, bytes([0x81]))
(ok if B.wait(lambda c: c[6:8] == d16 and c[9] == 0x81, lst='con') else fail)('B got (positive) L_Data.con for its T_Disconnect to %s (not forwarded)' % ias(DEV))
time.sleep(0.3)
A.send(DEV, bytes([0x43, 0x00]))                           # T_Data_Connected seq 0, A_DeviceDescriptor_Read
ack = A.wait(lambda c: fromdev(c) and c[9] == 0xc2, 4)
(ok if ack else fail)('A got T_ACK from %s' % ias(DEV))
rsp = A.wait(lambda c: fromdev(c) and (c[9] & 0xc0) == 0x40 and (c[9] & 3) == 3 and c[10] & 0xc0 == 0x40, 4)
(ok if rsp else fail)('A got DeviceDescriptorResponse %s' % (rsp[9:].hex(' ') if rsp else None))
if rsp: A.send(DEV, bytes([0xc2 | (rsp[9] & 0x3c)]))      # T_ACK with the device's sequence number
time.sleep(0.3)
A.send(DEV, bytes([0x81]))
(ok if A.wait(lambda c: c[6:8] == d16 and c[9] == 0x81, lst='con') else fail)('A got L_Data.con for T_Disconnect')
discon = A.wait(lambda c: fromdev(c) and c[9] == 0x81, 0.5)
(fail if discon else ok)('device did not disconnect A during the session' if not discon else 'device sent T_Disconnect to A: ' + discon.hex(' '))
time.sleep(1.0)
with B.lock: bco = [c for t, c in B.ind if t >= t0 and co(c) and (c[4:6] == d16 or c[6:8] == d16 or c[4:6] == c[6:8])]
print('  A session frames: %s' % ', '.join('%s %s' % (('dev' if fromdev(c) else 'con'), tname(c[9])) for t, c in A.ind + A.con if t >= t0))
(ok if not bco else fail)('B saw %d connection-oriented frames of A\'s session%s; B auto T_Disconnects: %d' % (len(bco), (': ' + '; '.join(c.hex(' ') for c in bco[:4])) if bco else '', B.auto))
def rejected(X, dev16, t, w=0.5):
    """T_Disconnect from dev to X's tunnel address received after t (within w seconds)"""
    return X.wait(lambda c: c[0] == 0x29 and c[4:6] == dev16 and c[6:8] == struct.pack('>H', X.ia) and c[9] == 0x81, w)
def lat(X, dev16, t):
    with X.lock:
        x = [tt for tt, c in X.ind if tt >= t and c[0] == 0x29 and c[4:6] == dev16 and c[9] == 0x81]
    return (x[0] - t) * 1000 if x else None
def clear(*cs):
    for c in cs:
        with c.lock: c.ind.clear(); c.con.clear()
def dd_read(X, seq, label):
    """DeviceDescriptorRead with sequence number seq: T_ACK seq and the response; acks the response"""
    X.send(DEV, bytes([0x43 | (seq << 2), 0x00]))
    ack = X.wait(lambda c: fromdev(c) and c[9] == (0xc2 | (seq << 2)), 4)
    rsp = X.wait(lambda c: fromdev(c) and (c[9] & 0xc0) == 0x40 and (c[9] & 3) == 3 and c[10] & 0xc0 == 0x40, 4)
    if rsp: X.send(DEV, bytes([0xc2 | (rsp[9] & 0x3c)]))
    (ok if ack and rsp else fail)('%s: DeviceDescriptorRead seq %d -> T_ACK %s, response %s' % (label, seq, bool(ack), rsp[9:].hex(' ') if rsp else None))
    return ack and rsp
def poscon(X, dev16, tp):
    c = X.wait(lambda c: c[6:8] == dev16 and c[9] == tp, lst='con')
    return c is not None and (c[2] & 0x01) == 0

print('(c) busy rejection: B T_Connect while A holds %s' % ias(DEV))
B.calimero = False      # from here on B is a well-behaved second tool (ETS, eibnetmux client)
clear(A, B); time.sleep(0.3)
A.send(DEV, bytes([0x80])); (ok if poscon(A, d16, 0x80) else fail)('A got positive L_Data.con for T_Connect')
time.sleep(0.2)
dd_read(A, 0, 'A')
time.sleep(0.2); clear(A, B)
t = time.monotonic(); B.send(DEV, bytes([0x80]))
(ok if poscon(B, d16, 0x80) else fail)('B got positive L_Data.con for its T_Connect')
r = rejected(B, d16, t)
(ok if r else fail)('B got T_Disconnect from %s at once (%s ms)' % (ias(DEV), ('%.1f' % lat(B, d16, t)) if r else 'none within 500'))
time.sleep(0.3)
(fail if rejected(A, d16, t, 0.01) else ok)('A did not get the T_Disconnect meant for B')
dd_read(A, 1, 'A after B\'s rejected T_Connect (device still in A\'s connection)')
A.send(DEV, bytes([0x81])); (ok if poscon(A, d16, 0x81) else fail)('A got L_Data.con for T_Disconnect')
time.sleep(0.3)

print('(e) owner released after 6 s without traffic')
clear(A, B)
tA = time.monotonic(); A.send(DEV, bytes([0x80])); poscon(A, d16, 0x80)
time.sleep(max(0, tA + 4.0 - time.monotonic()))
t = time.monotonic(); B.send(DEV, bytes([0x80]))
(ok if rejected(B, d16, t, 1.0) else fail)('B T_Connect %.1f s after A\'s T_Connect: rejected' % (t - tA))
time.sleep(max(0, tA + 6.5 - time.monotonic())); clear(A, B)
t = time.monotonic(); B.send(DEV, bytes([0x80]))
(ok if poscon(B, d16, 0x80) else fail)('B got positive L_Data.con for T_Connect')
r = rejected(B, d16, t, 1.0)
(fail if r else ok)('B T_Connect %.1f s after A\'s T_Connect: %s' % (t - tA, 'REJECTED' if r else 'accepted (no T_Disconnect)'))
time.sleep(0.2)
dd_read(B, 0, 'B (new owner)')
B.send(DEV, bytes([0x81])); poscon(B, d16, 0x81)
(ok if not rejected(A, d16, tA, 0.01) else fail)('A got no T_Disconnect meant for B')
time.sleep(0.5)

print('(f) %d transport connections at once (%s.1 .. %s.%d)' % (COUNT, MANY, MANY, COUNT))
ml = list(map(int, MANY.split('.'))); devs = [(ml[0] << 12) | (ml[1] << 8) | n for n in range(1, COUNT + 1)]
clear(A, B)
for d in devs: A.send(d, bytes([0x80])); time.sleep(0.03)
time.sleep(0.5)
t = time.monotonic()
for d in devs: B.send(d, bytes([0x80])); time.sleep(0.03)
time.sleep(1.0)
with B.lock: rj = set(c[4:6] for tt, c in B.ind if tt >= t and c[0] == 0x29 and c[9] == 0x81 and c[6:8] == struct.pack('>H', B.ia))
n = sum(1 for d in devs if struct.pack('>H', d) in rj)
(ok if n == COUNT else fail)('B\'s T_Connect rejected for %d of %d devices held by A (2.0.9: table of 32)' % (n, COUNT))
for d in devs: A.send(d, bytes([0x81])); time.sleep(0.03)
time.sleep(0.5); clear(B)
t = time.monotonic(); B.send(devs[0], bytes([0x80]))
r = rejected(B, struct.pack('>H', devs[0]), t, 1.0)
(fail if r else ok)('after A\'s T_Disconnects B\'s T_Connect to %s: %s' % (ias(devs[0]), 'REJECTED' if r else 'accepted'))
B.send(devs[0], bytes([0x81])); time.sleep(0.3)
if GA:
    print('(b) group reads')
    m, mi, s_ = map(int, GA.split('/')); g = (m << 11) | (mi << 8) | s_; g16 = struct.pack('>H', g)
    for X, Y in ((A, B), (B, A)):
        t1 = time.monotonic(); X.send(g, bytes([0, 0]), group=True)
        c1 = X.wait(lambda c: c[6:8] == g16 and c[10] == 0, lst='con')
        i1 = Y.wait(lambda c: c[6:8] == g16 and c[10] & 0xc0 == 0)
        r1 = X.wait(lambda c: c[6:8] == g16 and c[10] & 0xc0 == 0x40 and c[4:6] != struct.pack('>H', X.ia), 3)
        r2 = Y.wait(lambda c: c[6:8] == g16 and c[10] & 0xc0 == 0x40 and c[4:6] != struct.pack('>H', X.ia), 1)
        (ok if c1 and i1 and r1 and r2 else fail)('%s GroupValue_Read %s: con=%s, %s got ind=%s, response to %s=%s / %s=%s' % (
            X.name, GA, bool(c1), Y.name, bool(i1), X.name, r1[10:].hex() if r1 else None, Y.name, r2[10:].hex() if r2 else None))
        with X.lock: X.ind.clear(); X.con.clear()
        with Y.lock: Y.ind.clear(); Y.con.clear()
print('(d) cleanup')
for c in (A, B):
    st = c.close(); (ok if st == 0 else fail)('%s DISCONNECT channel %d -> %s' % (c.name, c.ch, st))
print('RESULT:', 'PASS' if not FAIL else 'FAIL (%d): %s' % (len(FAIL), '; '.join(FAIL)))
sys.exit(1 if FAIL else 0)
