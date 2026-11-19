#!/usr/bin/env python3
# mgmt_probe.py <host> <port> [--nat] [--bind IP] [--resend]
# KNXnet/IP device management (CRI 02 03) probe for eibnetmux 2.0.7: M_PropRead/M_PropWrite via DEVICE_CONFIGURATION_REQUEST,
# sequence counters, acks, no repeat after ack, duplicate handling, optional repeat-after-10s check. Prints all frames in hex.
import socket, struct, sys, time
args = sys.argv[1:]; host, port = args[0], int(args[1]); NAT = '--nat' in args
BIND = args[args.index('--bind') + 1] if '--bind' in args else '0.0.0.0'
DST = (host, port); FAIL = []
def hx(b): return b.hex(' ')
def hdr(svc, b): return struct.pack('>BBHH', 6, 0x10, svc, 6 + len(b)) + b
def fail(m): FAIL.append(m); print('  FAIL:', m)
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind((BIND, 0))
lip, lport = s.getsockname()
if lip == '0.0.0.0': lip = '127.0.0.1' if host.startswith('127.') else socket.gethostbyname(socket.gethostname())
hpai = bytes(8 * [0]) if NAT else bytes([8, 1]) + socket.inet_aton(lip) + struct.pack('>H', lport)
if NAT: hpai = bytes([8, 1, 0, 0, 0, 0, 0, 0])
TUN = [0]
def recv(t=3):
    # eibnetmux (all versions) also forwards bus traffic as TUNNELLING_REQUESTs to device management connections;
    # acknowledge them like ETS does and skip them here
    end = time.time() + t
    while True:
        s.settimeout(max(0.01, end - time.time()))
        try: p, a = s.recvfrom(1024)
        except socket.timeout: return None
        if p[2:4] == b'\x04\x20':
            TUN[0] += 1; s.sendto(hdr(0x0421, bytes([4, p[7], p[8], 0])), DST); continue
        return p
def send(p, label): print('  >', label.ljust(26), hx(p)); s.sendto(p, DST)
print('%s device management probe from %s:%d to %s:%d' % ('NAT' if NAT else 'non-NAT', lip, lport, host, port))
send(hdr(0x0205, hpai + hpai + bytes([2, 3])), 'CONNECT_REQUEST')
p = recv(); print('  <', 'CONNECT_RESPONSE'.ljust(26), hx(p))
ch, st = p[6], p[7]
if st: fail('connect status %d' % st); sys.exit(1)
print('  channel %d, data HPAI %s' % (ch, hx(p[8:16])))
if NAT and p[8:16] != bytes([8, 1, 0, 0, 0, 0, 0, 0]): fail('NAT data HPAI not 0.0.0.0:0')
rseq = 0; sseq = 0
def mgmt(cemi, label, expect, ack=True, dup=False):
    global rseq, sseq
    seq = (sseq - 1) & 0xff if dup else sseq
    send(hdr(0x0310, bytes([4, ch, seq, 0]) + cemi), label)
    a = recv()
    print('  <', 'DEVICE_CONFIGURATION_ACK'.ljust(26), hx(a) if a else None)
    if not a or a[2:4] != b'\x03\x11' or a[8] != seq or a[9] != 0: fail('no/bad ack for seq %d' % seq)
    if not dup: sseq = (sseq + 1) & 0xff
    c = recv(2 if dup else 3)
    if dup:
        if c: fail('duplicate request was answered again: ' + hx(c))
        else: print('  (no answer to the repeated request: ok)')
        return
    print('  <', 'DEVICE_CONFIGURATION_REQ'.ljust(26), hx(c) if c else None)
    if not c or c[2:4] != b'\x03\x10': fail('no .con'); return
    if c[8] != rseq: fail('con sequence %d, expected %d' % (c[8], rseq))
    if c[10:] != expect: fail('con cEMI %s, expected %s' % (hx(c[10:]), hx(expect)))
    else: print('  cEMI ok:', hx(c[10:]), '(seq %d)' % c[8])
    if ack:
        send(hdr(0x0311, bytes([4, ch, c[8], 0])), 'DEVICE_CONFIGURATION_ACK'); rseq = (rseq + 1) & 0xff
    return c
# ETS's request: M_PropRead.req IOT 0 OI 1 PID 56 NoE 1 SIX 1 -> PID_MAX_APDULENGTH 15
mgmt(bytes.fromhex('fc0000013810 01'.replace(' ', '')), 'PropRead PID 56', bytes.fromhex('fb000001381001000f'))
t = time.time(); x = recv(5.0)
if x: fail('frame within 5 s after ack: ' + hx(x))
else: print('  no repeat within 5 s after ack: ok')
mgmt(bytes.fromhex('fc000001991001'), 'PropRead PID 0x99', bytes.fromhex('fb00000199000107'))
mgmt(bytes.fromhex('fc000001381000'), 'PropRead PID 56 SIX 0', bytes.fromhex('fb0000013810000001'))
mgmt(bytes.fromhex('fc0000010b1001'), 'PropRead PID 11 serial', bytes.fromhex('fb0000010b1001') + bytes([0, 1, 0x11, 0x11, 0x11, 0x11]))
mgmt(bytes.fromhex('fc000001381002'), 'PropRead PID 56 SIX 2', bytes.fromhex('fb00000138000209'))
mgmt(bytes.fromhex('fc000801331001'), 'PropRead cEMI PID 51', bytes.fromhex('fb000801331001 0002'.replace(' ', '')))
mgmt(bytes.fromhex('f6000801341001 00'.replace(' ', '')), 'PropWrite cEMI PID 52 =0', bytes.fromhex('f5000801341001'))
mgmt(bytes.fromhex('f60000013810010020'), 'PropWrite PID 56 (ro)', bytes.fromhex('f500000138000105'))
mgmt(bytes.fromhex('fc000001381001'), 'PropRead PID 56 again', bytes.fromhex('fb000001381001000f'))
mgmt(bytes.fromhex('fc000001381001'), 'repeat of last request', None, dup=True)
send(hdr(0x0310, bytes([4, ch, sseq, 0]) + bytes([0xf1])), 'M_Reset.req'); a = recv()
print('  <', 'DEVICE_CONFIGURATION_ACK'.ljust(26), hx(a) if a else None); sseq += 1
c = recv(2); print('  M_Reset.req answer:', hx(c) if c else 'none (ignored, nothing reset): ok')
if '--resend' in args:
    c = mgmt(bytes.fromhex('fc000001381001'), 'PropRead, no ack', bytes.fromhex('fb000001381001000f'), ack=False)
    t0 = time.time(); r = recv(13)
    if r and r[8] == c[8] and r[10:] == c[10:]: print('  repeated once after %.1f s: %s' % (time.time() - t0, hx(r)))
    else: fail('no repeat after 10 s')
    send(hdr(0x0311, bytes([4, ch, r[8], 0])), 'DEVICE_CONFIGURATION_ACK'); rseq += 1
    x = recv(12); print('  after ack:', hx(x) if x else 'nothing more: ok')
    if x: fail('frame after acked repeat')
send(hdr(0x0207, bytes([ch, 0]) + hpai), 'CONNECTIONSTATE_REQUEST'); p = recv(); print('  <', 'CONNECTIONSTATE_RESPONSE'.ljust(26), hx(p) if p else None)
if not p or p[7] != 0: fail('connectionstate')
send(hdr(0x0209, bytes([ch, 0]) + hpai), 'DISCONNECT_REQUEST'); p = recv(); print('  <', 'DISCONNECT_RESPONSE'.ljust(26), hx(p) if p else None)
if not p or p[7] != 0: fail('disconnect')
print('(bus TUNNELLING_REQUESTs received on this device management connection and acked: %d)' % TUN[0])
print('RESULT:', 'PASS' if not FAIL else 'FAIL %s' % FAIL)
sys.exit(1 if FAIL else 0)
