#!/bin/bash
# usage: run_test.sh <eibnetmux-binary> <eibread> <eibcommand>   (all loopback, nothing leaves the machine)
set -u
D=$(mktemp -d); GW_PORT=${GW_PORT:-13671}; TCP=${TCP:-14390}
if [ -z "${EXTERNAL_GW:-}" ]; then python3 "$(dirname "$0")/fake_knx_gateway.py" $GW_PORT > $D/gw.log 2>&1 & GW=$!; else GW=""; fi
sleep 1
"$1" --tcp_server=127.0.0.1:$TCP --unix_server=$D/enmx.sock --log_level=${LOGLEVEL:-31} --log_dest=file:$D/enmx.log 127.0.0.1:$GW_PORT & MUX=$!
sleep 3
echo "--- eibread 1/2/3"; timeout 20 "$2" -s 127.0.0.1:$TCP 1/2/3; echo "rc=$?"
echo "--- eibcommand 1/2/4 eis1 1"; timeout 20 "$3" -s 127.0.0.1:$TCP 1/2/4 1 1; echo "rc=$?"
echo "--- second eibread (multiple clients sequentially)"; timeout 20 "$2" -s 127.0.0.1:$TCP 2/0/1; echo "rc=$?"
sleep ${HEARTBEAT_WAIT:-1}
echo "--- SIGUSR2 (dump debug ring buffer)"; kill -USR2 $MUX; sleep 1
kill -INT $MUX; sleep 2; kill -0 $MUX 2>/dev/null && { echo "mux did not exit on SIGINT"; kill -9 $MUX; } || echo "mux exited cleanly on SIGINT"
[ -n "$GW" ] && kill $GW
echo "--- gateway log"; cat $D/gw.log; echo "--- eibnetmux log"; cat $D/enmx.log; rm -rf $D
