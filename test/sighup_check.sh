#!/bin/bash
# sighup_check.sh <eibnetmux> [dir]: SIGHUP reloads the security file (2.0.12; before, it terminated eibnetmux)
B=$1; T=$(dirname "$0"); D=${2:-$(mktemp -d)}; mkdir -p $D; GW=${GW_PORT:-25891}; EIB=${EIB_PORT:-25890}
python3 $T/fake_knx_gateway.py $GW > $D/gw.log 2>&1 & G=$!; sleep 1
printf '[eibnetip]\nallow: 127.0.0.1 / 255.255.255.255\n' > $D/s.conf
$B --eib_server=127.0.0.1:$EIB --log_level=info --log_dest=file:$D/e.log -S $D/s.conf 127.0.0.1:$GW & M=$!; sleep 2
kill -HUP $M; sleep 1
if kill -0 $M 2>/dev/null; then echo "SIGHUP: eibnetmux still running"; kill -INT $M; wait $M; echo "exit status after SIGINT: $?"; else wait $M; echo "SIGHUP: eibnetmux terminated, exit status $?"; fi
grep -c "New security definitions loaded" $D/e.log | sed 's/^/security file reloads logged: /'
kill $G; wait $G 2>/dev/null; [ -z "$2" ] && rm -rf $D
