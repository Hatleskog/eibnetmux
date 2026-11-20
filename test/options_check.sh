#!/bin/bash
# options_check.sh <eibnetmux>: command-line parsing (2.0.12): named log levels, -h, -A, -V; no network needed
# (-Q prints the parsed configuration and exits before any server starts)
B=$1; FAIL=0
lvl() {   # lvl <expected level|ERR> <args...>
    exp=$1; shift
    out=$($B -Q --log_dest=stderr "$@" 127.0.0.1 2>&1); rc=$?
    got=$(echo "$out" | awk '/^    level:/{l=$2} /^     ring:/{r=$2} END{print l"/"r}')
    if [ "$exp" = ERR ]; then
        if [ $rc -eq 255 ] && echo "$out" | grep -q "^Invalid log level"; then r=ok; else r=FAIL; FAIL=1; fi
        printf '%-4s %-40s rc=%-3s %s\n' $r "$*" $rc "$(echo "$out" | head -1)"
    else
        if [ $rc -eq 0 ] && [ "$got" = "$exp" ]; then r=ok; else r=FAIL; FAIL=1; fi
        printf '%-4s %-40s rc=%-3s level/ring=%s (expected %s)\n' $r "$*" $rc "$got" "$exp"
    fi
}
lvl 60/128 --log_level=60
lvl 60/128 --log_level=warning
lvl 60/128 --log_level=WARNING
lvl 60/128 -l Warning
lvl 572/128 --log_level=warning,trace-server
lvl 32/128 --log_level=fatal
lvl 48/128 --log_level=critical
lvl 56/128 --log_level=error
lvl 61/128 --log_level=info
lvl 63/128 --log_level=verbose
lvl 191/128 --log_level=debug
lvl 4031/128 --log_level=trace
lvl 0/128 --log_level=none
lvl 0/128 --log_level=0
lvl 767/128 --log_level=767
lvl 4096/128 --log_level=4096
lvl 316/128 --log_level=warning,256
lvl 2108/128 "--log_level= warning , TRACE-EIBD "
lvl 0/191 --ring_level=debug
lvl 0/512 -r trace-server
lvl ERR --log_level=bogus
lvl ERR --log_level=
lvl ERR --log_level=warning,
lvl ERR --log_level=60x
lvl ERR --log_level=-1
lvl ERR --log_level=user
lvl ERR --ring_level=warn
chk() {   # chk <expected rc> <label> <args...>
    exp=$1; lab=$2; shift 2
    out=$($B "$@" 2>&1); rc=$?
    if [ $rc -eq $exp ]; then r=ok; else r=FAIL; FAIL=1; fi
    printf '%-4s %-40s rc=%-3s %s\n' $r "$lab" $rc "$(echo "$out" | head -1)"
}
chk 0 "-h" -h
chk 0 "--help" --help
[ -n "$($B -h 2>/dev/null)" ] && [ -z "$($B -h 2>&1 >/dev/null)" ] && echo "ok   -h prints to stdout only" || { echo "FAIL -h output"; FAIL=1; }
chk 0 "-V" -V
chk 255 "no hostname" --log_dest=stderr
chk 255 "-X (removed in 2.0.11)" -X 127.0.0.1
chk 255 "-T (never existed)" -T 127.0.0.1
chk 255 "-A 999.1.1.1" -A 999.1.1.1 -Q --log_dest=stderr 127.0.0.1
chk 0 "-A 127.0.0.2 -Q" -A 127.0.0.2 -Q --log_dest=stderr 127.0.0.1
[ $FAIL -eq 0 ] && echo "RESULT: PASS" || echo "RESULT: FAIL"
