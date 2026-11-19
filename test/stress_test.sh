#!/bin/bash
# stress_test.sh <bindir> [seconds] [workers]
# loopback only: fake gateway + eibnetmux + parallel clients reading/writing + 2 bus monitors
set -u
B=$1; SECS=${2:-60}; N=${3:-8}
D=$(mktemp -d); GW_PORT=${GW_PORT:-13673}; TCP=${TCP:-14393}
if [ -z "${EXTERNAL_GW:-}" ]; then python3 "$(dirname "$0")/fake_knx_gateway.py" $GW_PORT > $D/gw.log 2>&1 & GW=$!; else GW=""; fi
sleep 1
$B/eibnetmux --tcp_server=127.0.0.1:$TCP --unix_server=$D/enmx.sock --log_level=${LOGLEVEL:-63} --log_dest=file:$D/enmx.log 127.0.0.1:$GW_PORT 2> $D/enmx.stderr & MUX=$!
sleep 3
for m in 1 2; do timeout $((SECS+5)) stdbuf -oL $B/eibtrace 127.0.0.1:$TCP > $D/trace$m.log 2>&1 & done
END=$((SECONDS+SECS))
worker() {
  local i=$1 ok=0 fail=0
  while [ $SECONDS -lt $END ]; do
    if [ $((RANDOM % 2)) -eq 0 ]; then
      timeout 20 $B/eibread -q -s 127.0.0.1:$TCP $((i % 8))/$((RANDOM % 8))/$((RANDOM % 256)) >/dev/null 2>&1 && ok=$((ok+1)) || fail=$((fail+1))
    else
      timeout 20 $B/eibcommand -q -s 127.0.0.1:$TCP $((i % 8))/1/$((RANDOM % 256)) 1 $((RANDOM % 2)) >/dev/null 2>&1 && ok=$((ok+1)) || fail=$((fail+1))
    fi
  done
  echo "worker $i: ok=$ok fail=$fail"
}
churn() {   # monitor clients that vanish abruptly (kill -9) -> server-side disconnect/abort paths
  local n=0
  while [ $SECONDS -lt $END ]; do
    $B/eibtrace 127.0.0.1:$TCP >/dev/null 2>&1 & local p=$!
    sleep 0.$((RANDOM % 9 + 1)); kill -9 $p 2>/dev/null; wait $p 2>/dev/null; n=$((n+1))
  done
  echo "churn: $n abrupt monitor disconnects"
}
for i in $(seq 1 $N); do worker $i > $D/worker$i.log & done
churn > $D/worker_churn.log &
wait $(jobs -p | grep -v "^$MUX$" | grep -v "^${GW:-x}$") 2>/dev/null
sleep 1
alive=yes; kill -0 $MUX 2>/dev/null || alive=no
echo "eibnetmux alive after stress: $alive"
echo "threads: $(ls /proc/$MUX/task 2>/dev/null | wc -l)   RSS: $(awk '/VmRSS/{print $2" "$3}' /proc/$MUX/status 2>/dev/null)   CPU ticks: $(awk '{print $14+$15}' /proc/$MUX/stat 2>/dev/null)"
kill -INT $MUX; for k in 1 2 3 4 5; do kill -0 $MUX 2>/dev/null || break; sleep 1; done
kill -0 $MUX 2>/dev/null && { echo "mux did not exit on SIGINT"; kill -9 $MUX; } || echo "mux exited cleanly on SIGINT"
[ -n "$GW" ] && kill $GW
cat $D/worker*.log
echo "gateway requests: $(grep -c TUNNELLING_REQUEST $D/gw.log 2>/dev/null)"
echo "monitor lines: $(wc -l < $D/trace1.log) / $(wc -l < $D/trace2.log)"
echo "eibnetmux log levels: $(cut -d' ' -f4 $D/enmx.log | sort | uniq -c | tr '\n' ' ')"
grep -E " - (ERR|CRT|FAT|WRN) - " $D/enmx.log | cut -d' ' -f4- | sort | uniq -c | sort -rn | head -10
echo "--- stderr (sanitizer output, first 60 lines)"; head -60 $D/enmx.stderr
grep -c "WARNING: ThreadSanitizer" $D/enmx.stderr | sed 's/^/TSan warnings: /'
[ -n "${KEEP:-}" ] && echo "kept $D" || rm -rf $D
