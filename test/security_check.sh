#!/bin/bash
# security_check.sh <eibnetmux> [outdir]: -S security file test on loopback (fake gateway, eibnetmux -s -t -e)
B=$1; D=${2:-$(mktemp -d)}; mkdir -p $D; T=$(dirname "$0"); GW=25791; EIB=25790; TCP=25794; EIBD=25795
cat > $D/sec.conf <<'X'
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
python3 $T/fake_knx_gateway.py $GW > $D/gw.log 2>&1 & G=$!; sleep 1
$B --eib_server=127.0.0.1:$EIB --tcp_server=127.0.0.1:$TCP --eibd_server=127.0.0.1:$EIBD --log_level=info,debug --log_dest=file:$D/e.log -S $D/sec.conf 127.0.0.1:$GW & M=$!; sleep 2
echo "### [eibnetip]: .10 allow, .11 write, .12 read, .13 deny, .14 deny (no mask) before 'read: 127.0.0.0/24', .15 -> read via /24, 127.0.1.5 matches no rule"
python3 $T/sec_check.py $EIB 127.0.0.10 127.0.0.11 127.0.0.12 127.0.0.13 127.0.0.14 127.0.0.15 127.0.1.5
echo "### fake gateway (= what reached the bus):"; grep TUNNELLING_REQUEST $D/gw.log | sed 's/^[0-9:]* //'
echo "### [clients] (TCP $TCP): .13 deny, 127.0.0.0/24 allow, 127.0.1.5 matches no rule"
python3 $T/tcp_check.py $TCP 127.0.0.13 127.0.0.20 127.0.1.5
echo "### [eibd] (TCP $EIBD): same rules"
python3 $T/tcp_check.py $EIBD 127.0.0.13 127.0.0.20 127.0.1.5
echo "### reload with SIGUSR1: .10 now deny"
sed -i 's/^allow: 127.0.0.10 .*/deny: 127.0.0.10 \/ 255.255.255.255/' $D/sec.conf; kill -USR1 $M; sleep 1
python3 $T/sec_check.py $EIB 127.0.0.10 127.0.0.11 | head -1
echo "### reload with an invalid line (CIDR mask): previous rules kept"
sed -i "/^\[eibnetip\]/a allow: 127.0.0.10 / 24" $D/sec.conf; kill -USR1 $M; sleep 1
python3 $T/sec_check.py $EIB 127.0.0.10 | head -1
kill -INT $M; wait $M; echo "eibnetmux exit status after SIGINT: $?"; kill $G; wait $G 2>/dev/null
echo "### eibnetmux log (security lines):"; grep -E "WRN|ERR|CRT|FAT|security|Security|rule" $D/e.log | grep -v "Request from .* allowed" | sed 's/^[0-9/]* [0-9:.]* - //'
echo "(files in $D)"
