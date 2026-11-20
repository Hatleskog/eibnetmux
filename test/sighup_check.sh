#!/bin/bash
# sighup_check.sh <eibnetmux>: what does SIGHUP do? (it terminates eibnetmux; the security file is reloaded with SIGUSR1)
B=$1; T=$(dirname "$0"); D=$(mktemp -d); python3 $T/fake_knx_gateway.py 25891 > $D/gw.log 2>&1 & G=$!; sleep 1
printf '[eibnetip]\nallow: 127.0.0.1 / 255.255.255.255\n' > $D/s.conf
$B --eib_server=127.0.0.1:25890 --log_level=warning --log_dest=file:$D/e.log -S $D/s.conf 127.0.0.1:25891 & M=$!; sleep 2
kill -HUP $M; sleep 1
if kill -0 $M 2>/dev/null; then echo "SIGHUP: eibnetmux still running"; kill -INT $M; wait $M; else wait $M; echo "SIGHUP: eibnetmux terminated, exit status $?"; fi
kill $G; wait $G 2>/dev/null; rm -rf $D
