#!/usr/bin/env python3
# sec_extra.py: security file checks added in 2.0.12 (used by security_check.sh)
#   mgmt <tcp port|unix path> <ip>...        management commands of the socket protocol from each client: get log
#                                            level, set access block level (to 3 = allow, no effect), close a
#                                            connection that does not exist; plus a normal command (version)
#   mgmt_live <pid> <new> <cur> <unix path>  one unix socket connection: management before and after a SIGHUP reload
#   eibd_reload <pid> <eibd port> <ip> <new> <cur> <gateway log>
#                                            eibd group socket from <ip>: group write and read before and after a
#                                            SIGHUP reload; which of them reached the bus
#   devmgmt <eib port> <ip>...               KNXnet/IP device management connection (CRI 02 03) and M_PropRead
#   devmgmt_live <pid> <eib port> <new> <cur> <ip>...
#                                            device management connections open across a SIGHUP reload
import os, shutil, signal, socket, struct, sys, time
def hdr(svc, b): return struct.pack('>BBHH', 6, 0x10, svc, 6 + len(b)) + b
ERR = {6: 'E_UNAUTHORISED', 9: 'E_PARAMETER', 4: 'E_CMD_UNKNOWN'}
def sock_open(target, ip):
    if target.startswith('/'):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(2); s.connect(target); return s, 'unix'
    s = socket.socket(); s.bind((ip, 0)); s.settimeout(2); s.connect(('127.0.0.1', int(target))); return s, ip
def recvn(s, n):
    b = b''
    while len(b) < n:
        d = s.recv(n - len(b))
        if not d: raise EOFError
        b += d
    return b
def cmd(s, c, addr=0, extra=b''):
    s.sendall(struct.pack('>cH', c.encode(), addr) + extra)
    try: st, v = struct.unpack('>cH', recvn(s, 3))
    except (EOFError, ConnectionResetError, socket.timeout) as e: return 'connection closed' if not isinstance(e, socket.timeout) else 'no answer'
    if st == b'E': return 'refused %s (0x%02x)' % (ERR.get(v, '?'), v)
    return 'ok (%d)' % v if c in 'l' else 'ok'
def mgmt_line(s, label):
    v = cmd(s, 'V'); l = cmd(s, 'l'); b = cmd(s, 'B', 3); c = cmd(s, 'c', 1, struct.pack('>I', 99))
    print('%-11s version: %-6s get log level: %-30s set block level: %-30s close connection 99: %s' % (label, v, l, b, c))
def gwlines(path):
    try: return open(path).read()
    except OSError: return ''
def ga(main, sub, n): return struct.pack('>H', (main << 11) | (sub << 8) | n)
mode = sys.argv[1]; a = sys.argv[2:]
if mode == 'mgmt':
    for ip in a[1:]:
        try: s, label = sock_open(a[0], ip)
        except Exception as e: print('%-11s connect failed: %s' % (ip, e)); continue
        mgmt_line(s, label); s.close()
elif mode == 'mgmt_live':
    pid, new, cur, path = int(a[0]), a[1], a[2], a[3]
    s, label = sock_open(path, None)
    mgmt_line(s, 'unix before')
    shutil.copyfile(new, cur); os.kill(pid, signal.SIGHUP); time.sleep(1.5)
    mgmt_line(s, 'unix after'); s.close()
elif mode == 'eibd_reload':
    pid, port, ip, new, cur, gw = int(a[0]), int(a[1]), a[2], a[3], a[4], a[5]
    s = socket.socket(); s.bind((ip, 0)); s.settimeout(2); s.connect(('127.0.0.1', port))
    s.sendall(struct.pack('>HH', 5, 0x0026) + b'\x00\x00\x00')
    r = recvn(s, 4); print('%-11s eibd EIB_OPEN_GROUPCON: %s' % (ip, 'ok' if r[2:4] == b'\x00\x26' else r.hex()))
    def send(n, write):
        s.sendall(struct.pack('>HH', 6, 0x0027) + ga(0, 3, n) + (b'\x00\x81' if write else b'\x00\x00'))
    def bus(n, write): time.sleep(0.7); return '%s 0/3/%d' % ('WRITE' if write else 'READ', n) in gwlines(gw)
    send(1, True); send(2, False)
    print('%-11s before reload: group write 0/3/1 on the bus: %-3s  group read 0/3/2 on the bus: %s' % (ip, 'yes' if bus(1, True) else 'no', 'yes' if bus(2, False) else 'no'))
    shutil.copyfile(new, cur); os.kill(pid, signal.SIGHUP); time.sleep(1.5)
    try:
        send(3, True); send(4, False)
        w, r = bus(3, True), bus(4, False)
        s.settimeout(0.3)
        try: d = s.recv(100); state = 'closed by eibnetmux' if d == b'' else 'open'
        except socket.timeout: state = 'open'
    except (BrokenPipeError, ConnectionResetError): w = r = False; state = 'closed by eibnetmux'
    print('%-11s after reload (same connection, %s): group write 0/3/3 on the bus: %-3s  group read 0/3/4 on the bus: %s' % (ip, state, 'yes' if w else 'no', 'yes' if r else 'no'))
    s.close()
elif mode in ('devmgmt', 'devmgmt_live'):
    if mode == 'devmgmt': port = int(a[0]); ips = a[1:]
    else: pid, port, new, cur = int(a[0]), int(a[1]), a[2], a[3]; ips = a[4:]
    DST = ('127.0.0.1', port); conns = []
    def recv(u, t):
        end = time.time() + t
        while True:
            u.settimeout(max(0.01, end - time.time()))
            try: p, _ = u.recvfrom(1024)
            except socket.timeout: return None
            if p[2:4] == b'\x04\x20': u.sendto(hdr(0x0421, bytes([4, p[7], p[8], 0])), DST); continue
            return p
    for ip in ips:
        u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.bind((ip, 0))
        hp = bytes([8, 1]) + socket.inet_aton(ip) + struct.pack('>H', u.getsockname()[1])
        u.sendto(hdr(0x0205, hp + hp + bytes([2, 3])), DST); p = recv(u, 2)
        if p is None: res = 'no response (dropped)'; ch = None
        elif p[7] != 0: res = 'status 0x%02x%s' % (p[7], ' (E_CONNECTION_TYPE)' if p[7] == 0x22 else ''); ch = None
        else: ch = p[6]; res = 'ok'
        prop = '-'
        if ch is not None:
            u.sendto(hdr(0x0310, bytes([4, ch, 0, 0]) + bytes.fromhex('fc000001381001')), DST)
            ack = recv(u, 2); con = recv(u, 2)
            prop = 'answered' if ack and con and con[2:4] == b'\x03\x10' else 'no answer'
            if con: u.sendto(hdr(0x0311, bytes([4, ch, con[8], 0])), DST)
        print('%-11s device management CONNECT: %-30s M_PropRead: %s' % (ip, res, prop))
        conns.append((ip, u, ch, hp))
    if mode == 'devmgmt_live':
        shutil.copyfile(new, cur); os.kill(pid, signal.SIGHUP); time.sleep(1.5)
    for ip, u, ch, hp in conns:
        if ch is None: continue
        if mode == 'devmgmt_live':
            got = False
            while True:
                p = recv(u, 0.3)
                if p is None: break
                if p[2:4] == b'\x02\x09': got = True
            print('%-11s device management connection after reload: %s' % (ip, 'DISCONNECT_REQUEST from eibnetmux (closed)' if got else 'still open'))
            if got: continue
        u.sendto(hdr(0x0209, bytes([ch, 0]) + hp), DST); recv(u, 0.5)
