#!/bin/bash
# Deletes the server and creates a fresh one on the same primary IP, with
# sh/cloud_init.sh as its first-boot script. The new server is empty: follow
# with sh/deploy.sh and sh/sync_data.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
source sh/config.sh

KILL=true
SPAWN=true
case "${1:-}" in
	"") ;;
	--kill-only) SPAWN=false ;;
	--spawn-only) KILL=false ;;
	*) echo "Usage: $0 [--kill-only | --spawn-only]"; exit 1 ;;
esac

if [ "$KILL" = true ] && hcloud server describe "$NAME" > /dev/null 2>&1; then
	read -r -p "Delete server $NAME and the database copy on it? (y/n): " confirm
	[[ $confirm == [yY] ]] || exit 0
	hcloud server delete "$NAME"
fi

if [ "$SPAWN" = true ]; then
	hcloud server create --name "$NAME" --type "$SERVER_TYPE" --image "$IMAGE" \
		--location "$LOCATION" --ssh-key "$NAME" --firewall "$NAME" \
		--primary-ipv4 "$NAME" --user-data-from-file sh/cloud_init.sh

	IP=$(hcloud server ip "$NAME")
	# A respawned server has a new host key on the old address.
	ssh-keygen -R "$IP" > /dev/null 2>&1 || true
	echo "Waiting for ssh on $IP..."
	until ssh $SSH_OPTS -o ConnectTimeout=5 "root@$IP" true 2> /dev/null; do sleep 5; done
	echo "Waiting for first-boot setup..."
	ssh $SSH_OPTS "root@$IP" "cloud-init status --wait; docker compose version"
	echo "Server $NAME is ready at $IP"
fi
