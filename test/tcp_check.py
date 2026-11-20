#!/usr/bin/env python3
# tcp_check.py <port|unix-socket-path> <client-ip> ...: is a TCP connection from this source address (or, for a
# unix socket path, one connection; the client ip argument is then only a label) accepted and kept open (1 s)?
import socket, sys, time
target = sys.argv[1]
for ip in sys.argv[2:]:
    if target.startswith('/'):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); dst = target; label = 'unix %s' % target
    else:
        s = socket.socket(); s.bind((ip, 0)); dst = ('127.0.0.1', int(target)); label = 'TCP %s' % target
    s.settimeout(1.0)
    try:
        s.connect(dst)
        try: d = s.recv(10); r = 'closed by eibnetmux (refused)' if d == b'' else 'data'
        except socket.timeout: r = 'accepted (kept open)'
        except ConnectionResetError: r = 'reset (refused)'
    except Exception as e: r = 'connect failed: %s' % e
    print('%-11s %s: %s' % (ip, label, r)); s.close()
