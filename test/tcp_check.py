#!/usr/bin/env python3
# tcp_check.py <port> <client-ip> ...: is a TCP connection from this source address accepted and kept open (1 s)?
import socket, sys, time
port = int(sys.argv[1])
for ip in sys.argv[2:]:
    s = socket.socket(); s.bind((ip, 0)); s.settimeout(1.0)
    try:
        s.connect(('127.0.0.1', port))
        try: d = s.recv(10); r = 'closed by eibnetmux (refused)' if d == b'' else 'data'
        except socket.timeout: r = 'accepted (kept open)'
        except ConnectionResetError: r = 'reset (refused)'
    except Exception as e: r = 'connect failed: %s' % e
    print('%-11s TCP %d: %s' % (ip, port, r)); s.close()
