#!/bin/bash
# One-time account setup: uploads the ssh key, creates the firewall (ssh, http,
# https) and reserves the primary IPv4 that every respawned server reuses.
# Needs an authenticated hcloud context (`hcloud context create <name>`).
set -euo pipefail
cd "$(dirname "$0")/.."
source sh/config.sh

hcloud ssh-key describe "$NAME" > /dev/null 2>&1 \
	|| hcloud ssh-key create --name "$NAME" --public-key-from-file "$SSH_PUBLIC_KEY"

if ! hcloud firewall describe "$NAME" > /dev/null 2>&1; then
	hcloud firewall create --name "$NAME"
	for port in 22 80 443; do
		hcloud firewall add-rule "$NAME" --direction in --protocol tcp --port "$port" \
			--source-ips 0.0.0.0/0 --source-ips ::/0
	done
fi

hcloud primary-ip describe "$NAME" > /dev/null 2>&1 \
	|| hcloud primary-ip create --name "$NAME" --type ipv4 --location "$LOCATION" --auto-delete=false

echo "Primary IP (point the domain's A record here):"
hcloud primary-ip describe "$NAME" -o json | jq -r .ip
