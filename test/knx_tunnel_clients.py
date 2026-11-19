#!/usr/bin/env python3
"""Two (three) concurrent KNXnet/IP tunnelling clients against eibnetmux's EIBnet/IP server (--eib_server).
 - 'ETS'     : point-to-point device management with the simulated device 1.1.10 of fake_knx_gateway.py
               (T_Connect, T_Data_Connected with sequence numbers, T_ACK, DeviceDescriptor/Memory/Property
               read+write, T_Disconnect), measures T_ACK and response latency, checks order
 - 'openHAB' : group writes/reads in a loop, checks L_Data.con and GroupValueResponses
 - 'ghost'   : connects and then vanishes without DISCONNECT (optional)
All on 127.0.0.1.  usage: knx_tunnel_clients.py <mux_eib_port> [seconds] [--ghost] [--nat]
--nat: the ETS client (and the ghost) use KNXnet/IP NAT mode like ETS behind NAT: all HPAIs 0.0.0.0:0,
       sent from a random source port; eibnetmux must answer to the datagram's source address"""
import socket, struct, sys, threading, time, queue, random

MUX = ('127.0.0.1', int(sys.argv[1])); SECS = float(sys.argv[2]) if len(sys.argv) > 2 else 30
GHOST = '--ghost' in sys.argv; IDLE = '--idle' in sys.argv; NAT = '--nat' in sys.argv
import os; HB = float(os.environ.get('HB', '10'))
DEV = 0x110A
fails = []
def fail(msg): fails.append(msg); print('FAIL', msg, flush=True)
def hdr(svc, body): return struct.pack('>BBHH', 6, 0x10, svc, 6 + len(body)) + body
def ga(m, mi, s): return (m << 11) | (mi << 8) | s
def ia(x): return '%d.%d.%d' % (x >> 12, (x >> 8) & 15, x & 0xff)

class Tunnel:
    def __init__(self, name, hb=15.0, nat=False):
        self.name = name; self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); self.s.bind(('127.0.0.1', 0))
        self.hpai = bytes([8, 1]) + socket.inet_aton('127.0.0.1') + struct.pack('>H', self.s.getsockname()[1])
        if nat: self.hpai = bytes([8, 1, 0, 0, 0, 0, 0, 0])      # route back: answer to the source of the datagram
        self.seq = 0; self.acks = queue.Queue(); self.ind = queue.Queue(); self.ctl = queue.Queue()
        self.rx_seq = None; self.stop = False; self.hb = hb; self.hb_ok = 0; self.hb_bad = 0; self.hb_sent = 0; self.dup = 0; self.alive = True
        self.s.sendto(hdr(0x0205, self.hpai + self.hpai + bytes([4, 4, 2, 0])), MUX)
        self.s.settimeout(5); pkt = self.s.recv(1024); self.s.settimeout(None)
        assert struct.unpack('>H', pkt[2:4])[0] == 0x0206, pkt
        self.ch, st = pkt[6], pkt[7]
        if st != 0: raise RuntimeError('%s CONNECT status %d' % (name, st))
        self.ia = struct.unpack('>H', pkt[18:20])[0]
        dip, dport = socket.inet_ntoa(pkt[10:14]), struct.unpack('>H', pkt[14:16])[0]
        if nat:                                                    # 2.0.6: route-back data endpoint, like KNX IP interfaces
            if dip != '0.0.0.0' or dport != 0: fail('%s CONNECT_RESPONSE data endpoint %s:%d (NAT mode expects 0.0.0.0:0)' % (name, dip, dport))
        elif dip == '0.0.0.0' or dport != MUX[1]: fail('%s CONNECT_RESPONSE data endpoint %s:%d' % (name, dip, dport))
        print('%s: connected channel %d, individual address %s%s, server data endpoint %s:%d, local port %d' % (name, self.ch, ia(self.ia), ' (NAT mode)' if nat else '', dip, dport, self.s.getsockname()[1]), flush=True)
        threading.Thread(target=self.rx, daemon=True).start()
        threading.Thread(target=self.heartbeat, daemon=True).start()
    def rx(self):
        while not self.stop:
            try: pkt = self.s.recv(1024)
            except OSError: return
            if not self.alive: continue                      # ghost: swallow everything, never answer
            svc = struct.unpack('>H', pkt[2:4])[0]; b = pkt[6:]
            if svc == 0x0420:
                self.s.sendto(hdr(0x0421, bytes([4, self.ch, b[2], 0])), MUX)
                if self.rx_seq is not None and b[2] == self.rx_seq: self.dup += 1; continue   # repeated frame
                self.rx_seq = b[2]; self.ind.put((time.monotonic(), bytes(b[4:])))
            elif svc == 0x0421: self.acks.put((b[2], b[3]))
            elif svc == 0x0208:
                if b[1] == 0: self.hb_ok += 1
                else: self.hb_bad += 1; fail('%s CONNECTIONSTATE_RESPONSE status 0x%02x' % (self.name, b[1]))
            elif svc == 0x020A: self.ctl.put((svc, b[1]))
    def heartbeat(self):
        while not self.stop:
            time.sleep(self.hb)
            if self.stop or not self.alive: return
            self.s.sendto(hdr(0x0207, bytes([self.ch, 0]) + self.hpai), MUX); self.hb_sent += 1
    def send(self, cemi):
        for attempt in (1, 2):
            t0 = time.monotonic()
            self.s.sendto(hdr(0x0420, bytes([4, self.ch, self.seq, 0]) + cemi), MUX)
            try:
                sq, st = self.acks.get(timeout=1.0)
                if sq != self.seq: fail('%s ack seq %d != %d' % (self.name, sq, self.seq))
                if st != 0: fail('%s ack status %d' % (self.name, st))
                self.seq = (self.seq + 1) & 0xff; return time.monotonic() - t0
            except queue.Empty: pass
        fail('%s no TUNNELLING_ACK' % self.name); self.seq = (self.seq + 1) & 0xff
    def disconnect(self):
        self.s.sendto(hdr(0x0209, bytes([self.ch, 0]) + self.hpai), MUX)
        try:
            while True:
                svc, st = self.ctl.get(timeout=3)
                if svc == 0x020A: print('%s: DISCONNECT_RESPONSE status %d' % (self.name, st)); break
        except queue.Empty: fail('%s no DISCONNECT_RESPONSE' % self.name)
        self.stop = True

def ldata(dst, tpdu, group):
    return bytes([0x11, 0, 0xBC if group else 0xB0, 0xE0 if group else 0x60, 0, 0]) + struct.pack('>H', dst) + bytes([len(tpdu) - 1]) + tpdu

def parse(cemi):
    al = cemi[1]; f = cemi[2 + al:]
    return dict(code=cemi[0], group=bool(f[1] & 0x80), src=struct.unpack('>H', f[2:4])[0], dst=struct.unpack('>H', f[4:6])[0], tpdu=f[7:])

def ets_job(t, stats):
    """ETS-like device session repeated until time is up"""
    end = time.monotonic() + SECS; sessions = 0; other = []; pend = []
    def wait_dev(pred, what, timeout=3.0, quiet=False):
        for i, (ts, x) in enumerate(pend):              # frames that arrived early (out of order) - like a real
            if pred(x): del pend[i]; return ts, x       # transport layer, accept them
        lim = time.monotonic() + timeout
        while True:
            r = lim - time.monotonic()
            if r <= 0:
                if not quiet: fail('ETS timeout waiting for %s' % what)
                return None
            try: ts, c = t.ind.get(timeout=r)
            except queue.Empty: continue
            p = parse(c)
            if p['code'] == 0x2E:
                if not p['group'] and p['dst'] == DEV: stats['con'] += 1
                continue                                      # L_Data.con
            if p['group']:
                if p['tpdu'][1] & 0xC0 == 0x80: stats['group_ind'] += 1   # openHAB's group writes (indications of each other)
                continue
            if p['src'] == DEV and pred(p['tpdu']): return ts, p['tpdu']
            if p['src'] == DEV: pend.append((ts, p['tpdu']))
            other.append(p['tpdu'].hex())
    while time.monotonic() < end:
        tseq = 0; t.send(ldata(DEV, bytes([0x80]), False))    # T_Connect
        ops = [('devdesc', bytes([0x43, 0x00]))]
        a = random.randrange(0x100, 0x1000); data = bytes(random.randrange(256) for _ in range(12))
        ops += [('memwrite', bytes([0x42, 0x80 | len(data)]) + struct.pack('>H', a) + data),
                ('memread', bytes([0x42, 0x00 | len(data)]) + struct.pack('>H', a)),
                ('propwrite', bytes([0x43, 0xD7, 0x00, 0x36, 0x10, 0x01, 0x42])),
                ('propread', bytes([0x43, 0xD5, 0x00, 0x36, 0x10, 0x01]))]
        for name, tp in ops:
            tp = bytes([(tp[0] & 0x03) | 0x40 | (tseq << 2)]) + tp[1:]
            t0 = time.monotonic(); r = None
            for rep_ in range(4):                       # like ETS: repeat after 3 s without T_ACK, max 3 repetitions
                if rep_: stats['repeats'] += 1
                t.send(ldata(DEV, tp, False))
                r = wait_dev(lambda x: x[0] == (0xC2 | (tseq << 2)), 'T_ACK seq %d (%s)' % (tseq, name), quiet=rep_ < 3)
                if r is not None: break
            if r is None: break
            stats['tack'].append(r[0] - t0); tseq = (tseq + 1) & 15
            if name == 'memwrite': continue                   # no response for A_Memory_Write
            r2 = wait_dev(lambda x: x[0] & 0xC0 == 0x40, 'response to %s' % name)
            if r2 is None: break
            stats['resp'].append(r2[0] - t0); stats['op'].append(time.monotonic() - t0); x = r2[1]; rseq = (x[0] >> 2) & 15
            if stats['dev_seq'] is not None and rseq != stats['dev_seq']: fail('device response seq %d, expected %d' % (rseq, stats['dev_seq']))
            stats['dev_seq'] = (rseq + 1) & 15
            t.send(ldata(DEV, bytes([0xC2 | (rseq << 2)]), False))         # our T_ACK
            apci = ((x[0] & 3) << 8) | x[1]
            if name == 'memread':
                if apci & 0x3C0 != 0x240 or x[4:] != data: fail('memory read-back mismatch %s vs %s' % (x[4:].hex(), data.hex()))
                else: stats['mem_ok'] += 1
            if name == 'propread' and (apci != 0x3D6 or x[6:] != bytes([0x42])): fail('property read-back mismatch %s' % x.hex())
            if name == 'devdesc' and (apci != 0x340 or x[2:4] != bytes([0x07, 0xB0])): fail('device descriptor %s' % x.hex())
        t.send(ldata(DEV, bytes([0x81]), False))             # T_Disconnect
        stats['dev_seq'] = None; sessions += 1
        time.sleep(0.2)
    time.sleep(1.5)
    while not t.ind.empty():
        ts, c = t.ind.get(); p = parse(c)
        if p['code'] == 0x29 and p['group'] and p['tpdu'][1] & 0xC0 == 0x80: stats['group_ind'] += 1
    stats['sessions'] = sessions; stats['unexpected_p2p'] = other[:5]

def ohab_job(t, stats):
    end = time.monotonic() + SECS; n = 0
    while time.monotonic() < end:
        g = ga(1, 1, n % 200)
        if n % 4 == 3:
            t.send(ldata(ga(2, 0, n % 50), bytes([0x00, 0x00]), True)); stats['reads'] += 1
        else:
            t.send(ldata(g, bytes([0x00, 0x80 | (n & 1)]), True)); stats['writes'] += 1
        n += 1; time.sleep(0.05)
    time.sleep(1.5)
    while not t.ind.empty():
        ts, c = t.ind.get(); p = parse(c)
        if p['code'] == 0x2E: stats['con'] += 1
        elif p['group'] and p['tpdu'][1] & 0xC0 == 0x40: stats['responses'] += 1
        elif not p['group']: stats['p2p_seen'] += 1           # ETS session frames (shared tunnel address)

def pct(v, q): v = sorted(v); return v[min(len(v) - 1, int(len(v) * q))] if v else float('nan')

ets = Tunnel('ETS', hb=HB, nat=NAT); oh = Tunnel('openHAB', hb=HB)
idle = Tunnel('idle', hb=HB) if IDLE else None
es = dict(tack=[], resp=[], op=[], repeats=0, con=0, group_ind=0, dev_seq=None, mem_ok=0); os_ = dict(reads=0, writes=0, con=0, responses=0, p2p_seen=0)
th = [threading.Thread(target=ets_job, args=(ets, es)), threading.Thread(target=ohab_job, args=(oh, os_))]
for x in th: x.start()
if GHOST:
    time.sleep(SECS * 0.25); g = Tunnel('ghost', hb=HB, nat=NAT); g.alive = False
    if g.ch in (ets.ch, oh.ch): fail('ghost got channel %d of an active client' % g.ch)
    print('ghost: connected and vanished without DISCONNECT at t=%.0fs' % (SECS * 0.25), flush=True)
for x in th: x.join()
if idle:   # only heartbeats for the whole run: must still be connected and able to send
    d = idle.send(ldata(ga(3, 0, 1), bytes([0x00, 0x81]), True))
    print('idle client: %d heartbeats sent, %d ok, %d bad; group write after %.0f s idle -> %s' % (idle.hb_sent, idle.hb_ok, idle.hb_bad, SECS, 'ACK ok' if d is not None else 'NO ACK'))
    idle.disconnect()
for t_ in (ets, oh):
    print('%s: %d heartbeats sent, %d ok, %d bad' % (t_.name, t_.hb_sent, t_.hb_ok, t_.hb_bad))
    if t_.hb_ok < t_.hb_sent - 1: fail('%s: only %d of %d CONNECTIONSTATE_RESPONSEs' % (t_.name, t_.hb_ok, t_.hb_sent))
ets.disconnect(); oh.disconnect()
print('ETS: %d T_Data_Connected repetitions after 3 s T_ACK timeout; slowest request->response %.0f ms' % (es['repeats'], max(es['op'] or [0]) * 1e3))
if es['repeats']: fail('%d repetitions were needed (frames lost or late)' % es['repeats'])
print('ETS: %d device sessions, %d T_ACKs, T_ACK latency median %.1f ms / p99 %.1f ms / max %.1f ms; response latency median %.1f ms / max %.1f ms; memory read-backs ok %d; L_Data.con %d; group indications from openHAB seen %d; duplicates %d'
      % (es['sessions'], len(es['tack']), pct(es['tack'], .5) * 1e3, pct(es['tack'], .99) * 1e3, max(es['tack'] or [0]) * 1e3,
         pct(es['resp'], .5) * 1e3, max(es['resp'] or [0]) * 1e3, es['mem_ok'], es['con'], es['group_ind'], ets.dup))
if es['unexpected_p2p']: print('ETS unexpected p2p frames:', es['unexpected_p2p'])
print('openHAB: %d writes, %d reads, L_Data.con %d, GroupValueResponses %d, ETS p2p frames seen on shared address %d, duplicates %d'
      % (os_['writes'], os_['reads'], os_['con'], os_['responses'], os_['p2p_seen'], oh.dup))
if os_['con'] < os_['writes'] + os_['reads']: fail('openHAB missing L_Data.con: %d < %d' % (os_['con'], os_['writes'] + os_['reads']))
if os_['responses'] < os_['reads']: fail('openHAB missing responses %d < %d' % (os_['responses'], os_['reads']))
if es['group_ind'] < os_['writes'] * 0.98: fail('ETS saw only %d of %d openHAB writes' % (es['group_ind'], os_['writes']))
if max(es['tack'] or [9]) > 3.0: fail('T_ACK slower than 3 s')
print('RESULT:', 'PASS' if not fails else 'FAIL (%d)' % len(fails))
