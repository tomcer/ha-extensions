#!/bin/bash
# Podlahovka dole — deploy na Home Assistant (scp + ha core check, BEZ restartu)
# Usage: ./podlahovka/deploy.sh [ha_host]
set -e
HA_HOST="${1:-homeassistant.local}"
DIR="$(cd "$(dirname "$0")" && pwd)"
R="root@${HA_HOST}"

ssh -o ConnectTimeout=3 "$R" "test -f /config/scripts/ws_relay.conf" || {
  echo "ERROR: chybí /config/scripts/ws_relay.conf na HA — vytvoř podle scripts/ws_relay.conf.example" >&2
  exit 1
}
TS=$(date +%Y%m%d_%H%M%S)
ssh "$R" "test -f /config/packages/podlahovka_dole.yaml && cp /config/packages/podlahovka_dole.yaml /config/packages/podlahovka_dole.yaml.bak.$TS || true"
scp -q "$DIR/podlahovka_dole_package.yaml" "$R:/config/packages/podlahovka_dole.yaml"
scp -q "$DIR/scripts/ws_relay.py" "$R:/config/scripts/ws_relay.py"
echo "Checking config..."
ssh "$R" "ha core check"
echo "OK. Restart HA (nové integrace command_line/shell_command/utility_meter): ssh $R 'ha core restart'"
