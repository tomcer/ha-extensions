#!/bin/bash
# =============================================================================
# Bazén - Deploy HA package to Home Assistant via SSH
# Usage: ./deploy.sh [ha_host]
# =============================================================================
set -e
HA_HOST="${1:-homeassistant.local}"
HA_CONFIG="/config"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "=== Deploying Bazén package to ${HA_HOST} ==="
if ! ssh -o ConnectTimeout=3 root@${HA_HOST} "echo ok" > /dev/null 2>&1; then
  echo "ERROR: Cannot connect to root@${HA_HOST}" >&2; exit 1
fi

# Ensure packages enabled
ssh root@${HA_HOST} 'grep -q "packages: !include_dir_named" /config/configuration.yaml || \
  sed -i "1i homeassistant:\n  packages: !include_dir_named packages/\n" /config/configuration.yaml'

# Deploy package
ssh root@${HA_HOST} "mkdir -p ${HA_CONFIG}/packages"
scp -q "${SCRIPT_DIR}/pool_package.yaml" root@${HA_HOST}:${HA_CONFIG}/packages/pool.yaml

echo "Validating HA configuration..."
if ssh root@${HA_HOST} "ha core check" 2>&1 | grep -q "completed successfully"; then
  echo "Configuration valid!"
  read -p "Restart Home Assistant? [y/N] " -n 1 -r; echo
  [[ $REPLY =~ ^[Yy]$ ]] && ssh root@${HA_HOST} "ha core restart" && echo "Restarting..."
else
  echo "WARNING: Configuration check had issues:"; ssh root@${HA_HOST} "ha core check" 2>&1
fi
echo "=== Deploy complete ==="
