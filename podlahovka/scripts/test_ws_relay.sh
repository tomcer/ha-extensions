#!/bin/bash
# Živý test ws_relay.py proti modulu — POUZE nezapojený kanál CH8.
# Usage: CONF=/cesta/ws_relay.conf ./test_ws_relay.sh
set -u
DIR="$(cd "$(dirname "$0")" && pwd)"
R="python3 $DIR/ws_relay.py --conf ${CONF:?CONF not set}"
fail=0
ok(){ echo "PASS $1"; }; ko(){ echo "FAIL $1"; fail=1; }
ch8(){ $R status | python3 -c 'import json,sys;print(json.load(sys.stdin)["ch8"])'; }

out=$($R status) && echo "$out" | python3 -c 'import json,sys;d=json.load(sys.stdin);assert len(d["coils"])==8 and "ch1" in d and len(d["di"])==8' && ok status || ko status
$R pulse 8 3 && [ "$(ch8)" = 1 ] && ok "pulse on" || ko "pulse on"
sleep 4; [ "$(ch8)" = 0 ] && ok "pulse expired" || ko "pulse expired"
$R on 8 && [ "$(ch8)" = 1 ] && $R off 8 && [ "$(ch8)" = 0 ] && ok "on/off" || ko "on/off"
$R pulse 8 30 && $R off 8 && [ "$(ch8)" = 0 ] && ok "pulse then off" || ko "pulse then off"
( $R status >/dev/null & p1=$!; $R status >/dev/null; e2=$?; wait $p1; e1=$?; [ $e1 = 0 ] && [ $e2 = 0 ] ) && ok parallel || ko parallel
T=$(mktemp); printf 'HOST=192.0.2.1\nPORT=4196\nSLAVE=1\n' > $T
s=$(date +%s); python3 $DIR/ws_relay.py --conf $T status >/dev/null 2>&1; e=$?; d=$(( $(date +%s)-s )); rm -f $T
[ $e = 1 ] && [ $d -le 5 ] && ok "unreachable ($d s)" || ko "unreachable e=$e d=$d"
$R pulse 9 3 >/dev/null 2>&1 && ko "reject ch9" || ok "reject ch9"
$R off 8 >/dev/null
exit $fail
