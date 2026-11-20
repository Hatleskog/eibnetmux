#!/usr/bin/env python3
# sec_live.py <eibnetmux pid> <signal HUP|USR1> <new rules file> <rules file in use> <eib port> <tcp port> <eibd port>
#             <unix path> <ip>...
# Opens, from every <ip>, a KNXnet/IP tunnelling connection and TCP connections to the socket and eibd servers,
# plus one unix socket connection; then installs the new rules file and sends the signal to eibnetmux.
# Reports per connection whether eibnetmux closed it (KNXnet/IP: DISCONNECT_REQUEST received) or kept it open.
import os, shutil, signal, socket, struct, sys, time
pid, sig, new, cur = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
EIB, TCP, EIBD, UNIX = int(sys.argv[5]), int(sys.argv[6]), int(sys.argv[7]), sys.argv[8]
IPS = sys.argv[9:]
def hdr(svc, b): return struct.pack('>BBHH', 6, 0x10, svc, 6 + len(b)) + b
tun, streams = [], []
for ip in IPS:
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.bind((ip, 0))
    hp = bytes([8, 1]) + socket.inet_aton(ip) + struct.pack('>H', u.getsockname()[1])
    u.sendto(hdr(0x0205, hp + hp + bytes([4, 4, 2, 0])), ('127.0.0.1', EIB)); u.settimeout(2)
    try: p, _ = u.recvfrom(1024); ok = p[2:4] == b'\x02\x06' and p[7] == 0; ch = p[6]
    except socket.timeout: ok = False; ch = 0
    tun.append((ip, u, ok, ch))
    for port, name in ((TCP, 'TCP'), (EIBD, 'eibd')):
        s = socket.socket(); s.bind((ip, 0)); s.settimeout(1)
        try: s.connect(('127.0.0.1', port)); streams.append(('%s %s' % (ip, name), s))
        except Exception as e: print('%-16s connect failed: %s' % ('%s %s' % (ip, name), e))
if UNIX != '-':
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(1); s.connect(UNIX); streams.append(('unix socket', s))
time.sleep(0.5)
for ip, u, ok, ch in tun: print('%-16s KNXnet/IP channel before reload: %s' % (ip, 'open' if ok else 'not connected'))
shutil.copyfile(new, cur)
os.kill(pid, signal.SIGHUP if sig == 'HUP' else signal.SIGUSR1)
time.sleep(1.5)
for ip, u, ok, ch in tun:
    if not ok: continue
    got = False; u.settimeout(0.2)
    while True:
        try: p, _ = u.recvfrom(1024)
        except socket.timeout: break
        if p[2:4] == b'\x04\x20': u.sendto(hdr(0x0421, bytes([4, p[7], p[8], 0])), ('127.0.0.1', EIB))
        if p[2:4] == b'\x02\x09': got = True
    print('%-16s KNXnet/IP after reload: %s' % (ip, 'DISCONNECT_REQUEST from eibnetmux (closed)' if got else 'still open'))
    if not got:     # close it ourselves
        hp = bytes([8, 1]) + socket.inet_aton(ip) + struct.pack('>H', u.getsockname()[1])
        u.sendto(hdr(0x0209, bytes([ch, 0]) + hp), ('127.0.0.1', EIB))
for name, s in streams:
    s.settimeout(0.5)
    try: d = s.recv(10); r = 'closed by eibnetmux' if d == b'' else 'data'
    except socket.timeout: r = 'still open'
    except ConnectionResetError: r = 'reset by eibnetmux'
    print('%-16s after reload: %s' % (name, r)); s.close()
print('eibnetmux still running after SIG%s: %s' % (sig, 'yes' if os.path.exists('/proc/%d' % pid) else 'NO'))
