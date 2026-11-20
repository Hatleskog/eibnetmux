#!/bin/bash
# security_check.sh <eibnetmux> [outdir]: -S security file test on loopback (fake gateway, eibnetmux -s -t -u -e)
# 2.0.12: once a section has rules, unmatched addresses are refused in all three servers; a missing or empty
# section is open; SIGHUP and SIGUSR1 reload the file and close existing connections the new rules deny;
# the unix socket is checked with the [clients] rules as 127.0.0.1
B=$1; D=${2:-$(mktemp -d)}; mkdir -p $D; T=$(dirname "$0"); GW=${GW_PORT:-25791}; EIB=${EIB_PORT:-25790}; TCP=${TCP_PORT:-25794}; EIBD=${EIBD_PORT:-25795}; U=$D/enmx.sock
cat > $D/a.conf <<'X'
# test rules (loopback addresses)
[eibnetip]
allow: 127.0.0.10 / 255.255.255.255
write: 127.0.0.11 / 255.255.255.255
read:  127.0.0.12 / 255.255.255.255
deny:  127.0.0.13 / 255.255.255.255
deny:  127.0.0.14
read:  127.0.0.0 / 255.255.255.0
[clients]
deny:  127.0.0.13 / 255.255.255.255
allow: 127.0.0.0 / 255.255.255.0
[eibd]
deny:  127.0.0.13 / 255.255.255.255
allow: 127.0.0.0 / 255.255.255.0
[users]
someone: 1,0123456789abcdef0123456789abcdef
X
cat > $D/b.conf <<'X'
[eibnetip]
deny:  127.0.0.10 / 255.255.255.255
allow: 127.0.0.0 / 255.255.255.0
[clients]
deny:  127.0.0.20 / 255.255.255.255
allow: 127.0.0.21 / 255.255.255.255
[eibd]
deny:  127.0.0.20 / 255.255.255.255
allow: 127.0.0.21 / 255.255.255.255
X
printf '# sections without rules: open\n[eibnetip]\n[clients]\n' > $D/c.conf
cat > $D/e.conf <<'X'
# management: only .30 is admin; 127.0.0.1 (and so the unix socket) is plain allow
[eibnetip]
allow: 127.0.0.10
write: 127.0.0.11
read:  127.0.0.12
[clients]
admin: 127.0.0.30
allow: 127.0.0.0 / 255.255.255.0
[eibd]
write: 127.0.0.30
allow: 127.0.0.0 / 255.255.255.0
X
sed 's/^admin: 127.0.0.30$/admin: 127.0.0.30\nadmin: 127.0.0.1/' $D/e.conf > $D/f.conf      # + 127.0.0.1 (unix socket) admin
sed 's/^write: 127.0.0.30$/read:  127.0.0.30/' $D/f.conf > $D/g.conf                       # eibd .30: write -> read
sed 's/^allow: 127.0.0.10$/write: 127.0.0.10/' $D/g.conf > $D/h.conf                       # KNXnet/IP .10: allow -> write
cat > $D/i.conf <<'X'
# maxauth deny in [eibnetip] and [eibd]
[eibnetip]
allow: 127.0.0.10
maxauth: deny
[eibd]
allow: 127.0.0.0 / 255.255.255.0
maxauth: deny
[clients]
allow: 127.0.0.0 / 255.255.255.0
X
cp $D/a.conf $D/sec.conf
main() {
python3 $T/fake_knx_gateway.py $GW > $D/gw.log 2>&1 & G=$!; sleep 1
$B --eib_server=127.0.0.1:$EIB --tcp_server=127.0.0.1:$TCP --unix_server=$U --eibd_server=127.0.0.1:$EIBD --log_level=info,debug --log_dest=file:$D/e.log -S $D/sec.conf 127.0.0.1:$GW & M=$!; sleep 2
echo "### 1. [eibnetip]: .10 allow, .11 write, .12 read, .13 deny, .14 deny (no mask), .15 read via /24, 127.0.1.5 matches no rule"
python3 $T/sec_check.py $EIB 127.0.0.10 127.0.0.11 127.0.0.12 127.0.0.13 127.0.0.14 127.0.0.15 127.0.1.5
echo "### fake gateway (= what reached the bus):"; grep TUNNELLING_REQUEST $D/gw.log | sed 's/^[0-9:]* //'
echo "### 2. [clients] (TCP $TCP and unix socket = 127.0.0.1): .13 deny, 127.0.0.0/24 allow, 127.0.1.5 matches no rule"
python3 $T/tcp_check.py $TCP 127.0.0.13 127.0.0.20 127.0.1.5
python3 $T/tcp_check.py $U unix
echo "### 3. [eibd] (TCP $EIBD): same rules"
python3 $T/tcp_check.py $EIBD 127.0.0.13 127.0.0.20 127.0.1.5
echo "### 4. SIGHUP reload while connected (from .10, .20, .21 and the unix socket): new rules deny .10 in [eibnetip],"
echo "###    allow only .21 in [clients] and [eibd] (so .10, .20 and the unix socket = 127.0.0.1 are refused there)"
python3 $T/sec_live.py $M HUP $D/b.conf $D/sec.conf $EIB $TCP $EIBD $U 127.0.0.10 127.0.0.20 127.0.0.21
echo "### new connections after the reload:"
python3 $T/sec_check.py $EIB 127.0.0.10 127.0.0.21 | head -2
python3 $T/tcp_check.py $TCP 127.0.0.20 127.0.0.21; python3 $T/tcp_check.py $U unix; python3 $T/tcp_check.py $EIBD 127.0.0.20 127.0.0.21
echo "### 5. SIGUSR1 reload to empty [eibnetip] and [clients] sections and no [eibd] section: everything open"
cp $D/c.conf $D/sec.conf; kill -USR1 $M; sleep 1
python3 $T/sec_check.py $EIB 127.0.1.5 | head -2
python3 $T/tcp_check.py $TCP 127.0.1.5; python3 $T/tcp_check.py $U unix; python3 $T/tcp_check.py $EIBD 127.0.1.5
python3 $T/sec_extra.py mgmt $TCP 127.0.1.5        # empty [clients]: management open
echo "### 6. SIGHUP reload back to the first rules: 127.0.1.5 refused again"
cp $D/a.conf $D/sec.conf; kill -HUP $M; sleep 1
python3 $T/sec_check.py $EIB 127.0.1.5 127.0.0.10 | head -2
python3 $T/tcp_check.py $TCP 127.0.1.5; python3 $T/tcp_check.py $EIBD 127.0.1.5
echo "### 7. SIGHUP reload with an invalid line (CIDR mask): previous rules kept"
sed -i "/^\[eibnetip\]/a allow: 127.0.1.5 / 24" $D/sec.conf; kill -HUP $M; sleep 1
python3 $T/sec_check.py $EIB 127.0.1.5 | head -1
kill -0 $M 2>/dev/null && echo "eibnetmux still running after 3 x SIGHUP and 1 x SIGUSR1: yes" || echo "eibnetmux still running: NO"
echo "### 9. management commands need 'admin' in [clients] (.30 admin, .20 and 127.0.0.1/unix socket allow)"
cp $D/e.conf $D/sec.conf; kill -HUP $M; sleep 1
python3 $T/sec_extra.py mgmt $TCP 127.0.0.30 127.0.0.20
python3 $T/sec_extra.py mgmt $U unix
[ -n "$EIBSTATUS" ] && { echo "client library (eibstatus from 127.0.0.1, allow):"; timeout 10 $EIBSTATUS 127.0.0.1:$TCP 2>&1 | head -3; }
echo "### 9b. one unix socket connection across a reload that makes 127.0.0.1 admin"
python3 $T/sec_extra.py mgmt_live $M $D/f.conf $D/sec.conf $U
[ -n "$EIBSTATUS" ] && { echo "client library (eibstatus from 127.0.0.1, admin):"; timeout 10 $EIBSTATUS 127.0.0.1:$TCP 2>&1 | head -2; }
echo "### 10. eibd: a reload changes the rights of an open connection (.30 write -> read)"
python3 $T/sec_extra.py eibd_reload $M $EIBD 127.0.0.30 $D/g.conf $D/sec.conf $D/gw.log
echo "### 11. KNXnet/IP device management needs 'allow' (.10 allow, .11 write, .12 read, 127.0.1.5 no rule)"
python3 $T/sec_extra.py devmgmt $EIB 127.0.0.10 127.0.0.11 127.0.0.12 127.0.1.5
echo "### 11b. device management connection from .10 across a reload that makes .10 write"
python3 $T/sec_extra.py devmgmt_live $M $EIB $D/h.conf $D/sec.conf 127.0.0.10
echo "### 12. maxauth deny: reload while .10 is connected, then new requests"
python3 $T/sec_live.py $M HUP $D/i.conf $D/sec.conf $EIB $TCP $EIBD - 127.0.0.10
python3 $T/sec_check.py $EIB 127.0.0.10 | head -1
python3 $T/tcp_check.py $EIBD 127.0.0.10; python3 $T/tcp_check.py $TCP 127.0.0.10
kill -INT $M; wait $M; echo "eibnetmux exit status after SIGINT: $?"; kill $G; wait $G 2>/dev/null
echo "### eibnetmux log (security lines):"
grep -E "WRN|ERR|CRT|FAT|[Ss]ecurity|Blocked|closed: not allowed|closed: the reloaded|rights changed|Device management request|management command|Signal|signal" $D/e.log | grep -v "allowed due to rule" | sed 's/^[0-9/]* [0-9:.]* - //' | uniq -c
echo "### 8. reload without a security file:"
python3 $T/fake_knx_gateway.py $GW > /dev/null 2>&1 & G=$!; sleep 1
$B --eib_server=127.0.0.1:$EIB --log_level=info --log_dest=file:$D/e2.log 127.0.0.1:$GW & M=$!; sleep 2
kill -HUP $M; sleep 1; kill -0 $M 2>/dev/null && echo "running after SIGHUP: yes" || echo "running after SIGHUP: NO"
kill -INT $M; wait $M; echo "exit status $?"; kill $G; wait $G 2>/dev/null
grep -E "nothing to reload" $D/e2.log | sed 's/^[0-9/]* [0-9:.]* - //'
}
main 2>&1 | tee $D/out.txt
echo "### result: every expected line, in this order (ports, channels and the socket path normalised)"
cat > $D/expected.txt <<'X'
127.0.0.10  CONNECT: ok
127.0.0.11  CONNECT: ok
127.0.0.12  CONNECT: ok
127.0.0.13  CONNECT: no response (dropped)
127.0.0.14  CONNECT: no response (dropped)
127.0.0.15  CONNECT: ok
127.0.1.5   CONNECT: no response (dropped)
127.0.0.10  group write 0/0/1: ack 0x00 (ok)                group read 0/1/1: ack 0x00 (ok)                T_Connect 1.1.10: ack 0x00 (ok)
127.0.0.11  group write 0/0/2: ack 0x00 (ok)                group read 0/1/2: ack 0x00 (ok)                T_Connect 1.1.10: ack 0x05 (E_NOT_AUTHORIZED)
127.0.0.12  group write 0/0/3: ack 0x05 (E_NOT_AUTHORIZED)  group read 0/1/3: ack 0x00 (ok)                T_Connect 1.1.10: ack 0x05 (E_NOT_AUTHORIZED)
127.0.0.13  group write 0/0/4: -                            group read 0/1/4: -                            T_Connect 1.1.10: -
127.0.0.14  group write 0/0/5: -                            group read 0/1/5: -                            T_Connect 1.1.10: -
127.0.0.15  group write 0/0/6: ack 0x05 (E_NOT_AUTHORIZED)  group read 0/1/6: ack 0x00 (ok)                T_Connect 1.1.10: ack 0x05 (E_NOT_AUTHORIZED)
127.0.1.5   group write 0/0/7: -                            group read 0/1/7: -                            T_Connect 1.1.10: -
127.0.0.11  receives the group write 0/2/99 from 127.0.0.10: yes
127.0.0.12  receives the group write 0/2/99 from 127.0.0.10: yes
127.0.0.13  receives the group write 0/2/99 from 127.0.0.10: - (not connected)
127.0.0.14  receives the group write 0/2/99 from 127.0.0.10: - (not connected)
127.0.0.15  receives the group write 0/2/99 from 127.0.0.10: yes
127.0.1.5   receives the group write 0/2/99 from 127.0.0.10: - (not connected)
TUNNELLING_REQUEST seq=0 WRITE 0/0/1 data=81
TUNNELLING_REQUEST seq=1 READ 0/1/1 data=00
TUNNELLING_REQUEST seq=2 P2P 0.0.0 -> 1.1.10 tpdu=80
TUNNELLING_REQUEST seq=3 P2P 0.0.0 -> 1.1.10 tpdu=81
TUNNELLING_REQUEST seq=4 WRITE 0/0/2 data=81
TUNNELLING_REQUEST seq=5 READ 0/1/2 data=00
TUNNELLING_REQUEST seq=6 READ 0/1/3 data=00
TUNNELLING_REQUEST seq=7 READ 0/1/6 data=00
TUNNELLING_REQUEST seq=8 WRITE 0/2/99 data=81
127.0.0.13  TCP TCPPORT: closed by eibnetmux (refused)
127.0.0.20  TCP TCPPORT: accepted (kept open)
127.0.1.5   TCP TCPPORT: closed by eibnetmux (refused)
unix        unix SOCK: accepted (kept open)
127.0.0.13  TCP EIBDPORT: closed by eibnetmux (refused)
127.0.0.20  TCP EIBDPORT: accepted (kept open)
127.0.1.5   TCP EIBDPORT: closed by eibnetmux (refused)
127.0.0.10       KNXnet/IP channel before reload: open
127.0.0.20       KNXnet/IP channel before reload: open
127.0.0.21       KNXnet/IP channel before reload: open
127.0.0.10       KNXnet/IP after reload: DISCONNECT_REQUEST from eibnetmux (closed)
127.0.0.20       KNXnet/IP after reload: still open
127.0.0.21       KNXnet/IP after reload: still open
127.0.0.10 TCP   after reload: closed by eibnetmux
127.0.0.10 eibd  after reload: closed by eibnetmux
127.0.0.20 TCP   after reload: closed by eibnetmux
127.0.0.20 eibd  after reload: closed by eibnetmux
127.0.0.21 TCP   after reload: still open
127.0.0.21 eibd  after reload: still open
unix socket      after reload: closed by eibnetmux
eibnetmux still running after SIGHUP: yes
127.0.0.10  CONNECT: no response (dropped)
127.0.0.21  CONNECT: ok
127.0.0.20  TCP TCPPORT: closed by eibnetmux (refused)
127.0.0.21  TCP TCPPORT: accepted (kept open)
unix        unix SOCK: closed by eibnetmux (refused)
127.0.0.20  TCP EIBDPORT: closed by eibnetmux (refused)
127.0.0.21  TCP EIBDPORT: accepted (kept open)
127.0.1.5   CONNECT: ok
127.0.1.5   group write 0/0/1: ack 0x00 (ok)                group read 0/1/1: ack 0x00 (ok)                T_Connect 1.1.10: ack 0x00 (ok)
127.0.1.5   TCP TCPPORT: accepted (kept open)
unix        unix SOCK: accepted (kept open)
127.0.1.5   TCP EIBDPORT: accepted (kept open)
127.0.1.5   version: ok     get log level: ok (191)                       set block level: ok                             close connection 99: refused E_PARAMETER (0x09)
127.0.1.5   CONNECT: no response (dropped)
127.0.0.10  CONNECT: ok
127.0.1.5   TCP TCPPORT: closed by eibnetmux (refused)
127.0.1.5   TCP EIBDPORT: closed by eibnetmux (refused)
127.0.1.5   CONNECT: no response (dropped)
eibnetmux still running after 3 x SIGHUP and 1 x SIGUSR1: yes
127.0.0.30  version: ok     get log level: ok (191)                       set block level: ok                             close connection 99: refused E_PARAMETER (0x09)
127.0.0.20  version: ok     get log level: refused E_UNAUTHORISED (0x06)  set block level: refused E_UNAUTHORISED (0x06)  close connection 99: refused E_UNAUTHORISED (0x06)
unix        version: ok     get log level: refused E_UNAUTHORISED (0x06)  set block level: refused E_UNAUTHORISED (0x06)  close connection 99: refused E_UNAUTHORISED (0x06)
unix before version: ok     get log level: refused E_UNAUTHORISED (0x06)  set block level: refused E_UNAUTHORISED (0x06)  close connection 99: refused E_UNAUTHORISED (0x06)
unix after  version: ok     get log level: ok (191)                       set block level: ok                             close connection 99: refused E_PARAMETER (0x09)
127.0.0.30  eibd EIB_OPEN_GROUPCON: ok
127.0.0.30  before reload: group write 0/3/1 on the bus: yes  group read 0/3/2 on the bus: yes
127.0.0.30  after reload (same connection, open): group write 0/3/3 on the bus: no   group read 0/3/4 on the bus: yes
127.0.0.10  device management CONNECT: ok                             M_PropRead: answered
127.0.0.11  device management CONNECT: status 0x22 (E_CONNECTION_TYPE) M_PropRead: -
127.0.0.12  device management CONNECT: status 0x22 (E_CONNECTION_TYPE) M_PropRead: -
127.0.1.5   device management CONNECT: no response (dropped)          M_PropRead: -
127.0.0.10  device management CONNECT: ok                             M_PropRead: answered
127.0.0.10  device management connection after reload: DISCONNECT_REQUEST from eibnetmux (closed)
127.0.0.10       KNXnet/IP channel before reload: open
127.0.0.10       KNXnet/IP after reload: DISCONNECT_REQUEST from eibnetmux (closed)
127.0.0.10 TCP   after reload: still open
127.0.0.10 eibd  after reload: closed by eibnetmux
eibnetmux still running after SIGHUP: yes
127.0.0.10  CONNECT: no response (dropped)
127.0.0.10  TCP EIBDPORT: closed by eibnetmux (refused)
127.0.0.10  TCP TCPPORT: accepted (kept open)
eibnetmux exit status after SIGINT: 0
INF - 98 - TCP Server - Blocked request from the unix socket (as 127.0.0.1, no matching rule)
CRT - 18 - Main - Error in new security definitions - keeping current set
INF - 104 - TCP Server - Connection N from 127.0.0.20: management command refused (needs 'admin' in [clients])
INF - 104 - TCP Server - Connection N from 127.0.0.1: management command refused (needs 'admin' in [clients])
INF - 100 - EIBD Server - Connection N from 127.0.0.30: rights changed from write to read by the reloaded security rules
INF - 101 - EIBnet/IP Server - Device management request from 127.0.0.11 refused: needs 'allow', has 'write'
INF - 101 - EIBnet/IP Server - Device management request from 127.0.0.12 refused: needs 'allow', has 'read'
INF - 102 - EIBnet/IP Server - Device management connection N from 127.0.0.10 closed: the reloaded security rules do not give it 'allow'
INF - 99 - EIBnet/IP Server - Blocked request from 127.0.0.10:PORT (maxauth deny)
INF - 99 - EIBD Server - Blocked request from 127.0.0.10:PORT (maxauth deny)
running after SIGHUP: yes
exit status 0
INF - 96 - Main - Reload requested, but no security file was given (-S) - nothing to reload
X
sed -E "s/(CONNECT: ok), channel .*/\1/; s|$U|SOCK|; s/TCP $TCP:/TCP TCPPORT:/; s/TCP $EIBD:/TCP EIBDPORT:/; s/^ *[0-9]+ ([A-Z]{3} - )/\1/; s/(Connection|connection) [0-9]+ from/\1 N from/; s/(Blocked request from [0-9.]+):[0-9]+/\1:PORT/" $D/out.txt > $D/out.norm
awk 'NR==FNR { e[++n]=$0; next } i<n && $0==e[i+1] { i++ } END { if( i==n ) print "RESULT: PASS"; else { print "RESULT: FAIL - expected line " i+1 " not found (in order): " e[i+1]; exit 1 } }' $D/expected.txt $D/out.norm
R=$?
echo "(files in $D)"
exit $R
