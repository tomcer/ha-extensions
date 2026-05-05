#!/bin/bash
# =============================================================================
# Misol WN90LP Meteostanice - Deploy to Home Assistant via SSH
# Usage: ./deploy.sh [ha_host]
# Default host: homeassistant.local
# =============================================================================

set -e

HA_HOST="${1:-homeassistant.local}"
HA_CONFIG="/config"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "=== Deploying Misol WN90LP Meteostanice to ${HA_HOST} ==="

# Check SSH connectivity
if ! ssh -o ConnectTimeout=3 root@${HA_HOST} "echo ok" > /dev/null 2>&1; then
  echo "ERROR: Cannot connect to root@${HA_HOST}" >&2
  exit 1
fi

# Deploy YAML configs
echo "Copying YAML configs..."
scp -q \
  "${SCRIPT_DIR}/dashboard_meteo.yaml" \
  "${SCRIPT_DIR}/utility_meter_misol.yaml" \
  root@${HA_HOST}:${HA_CONFIG}/

# Deploy modbus config to modbus/ directory
echo "Copying modbus config..."
ssh root@${HA_HOST} "mkdir -p ${HA_CONFIG}/modbus"
scp -q \
  "${SCRIPT_DIR}/modbus_misol.yaml" \
  root@${HA_HOST}:${HA_CONFIG}/modbus/

# Deploy template sensors to templates/ directory
echo "Copying template sensors..."
ssh root@${HA_HOST} "mkdir -p ${HA_CONFIG}/templates"
scp -q \
  "${SCRIPT_DIR}/template_sensors_misol.yaml" \
  root@${HA_HOST}:${HA_CONFIG}/templates/

# Deploy REST sensors to rest/ directory
echo "Copying REST config..."
ssh root@${HA_HOST} "mkdir -p ${HA_CONFIG}/rest"
scp -q \
  "${SCRIPT_DIR}/rest_misol.yaml" \
  root@${HA_HOST}:${HA_CONFIG}/rest/

# Deploy sensor platforms (derivative etc.) to sensors/ directory
echo "Copying sensor platforms..."
ssh root@${HA_HOST} "mkdir -p ${HA_CONFIG}/sensors"
scp -q \
  "${SCRIPT_DIR}/derivative_misol.yaml" \
  root@${HA_HOST}:${HA_CONFIG}/sensors/

# Check if secrets contain misol entries
MISSING_SECRETS=0
if ! ssh root@${HA_HOST} "grep -q misol_host ${HA_CONFIG}/secrets.yaml 2>/dev/null"; then
  echo ""
  echo "WARNING: misol_host not found in secrets.yaml!"
  echo "  Add: misol_host: \"192.168.5.23\""
  MISSING_SECRETS=1
fi
if [ $MISSING_SECRETS -eq 1 ]; then
  echo ""
  echo "Add missing secrets to ${HA_CONFIG}/secrets.yaml on HA before restarting."
fi

# Validate configuration
echo "Validating HA configuration..."
if ssh root@${HA_HOST} "ha core check" 2>&1 | grep -q "completed successfully"; then
  echo "Configuration valid!"
  echo ""
  read -p "Restart Home Assistant? [y/N] " -n 1 -r
  echo
  if [[ $REPLY =~ ^[Yy]$ ]]; then
    ssh root@${HA_HOST} "ha core restart"
    echo "Home Assistant is restarting..."
  fi
else
  echo "WARNING: Configuration check had issues. Check logs on HA."
  ssh root@${HA_HOST} "ha core check" 2>&1
fi

echo ""
echo "=== Deploy complete ==="
