#!/bin/bash
# Replaces the server's copy of the explorer's read model (the fe_* collections)
# with the one in the local compose mongo. Rerun to publish fresh data.
set -euo pipefail
cd "$(dirname "$0")/.."
source sh/config.sh

HOST="root@$(hcloud server ip "$NAME")"

for collection in fe_releases fe_companies fe_meta fe_need_map; do
	echo "Syncing $collection..."
	docker compose exec -T mongo mongodump --quiet --archive --gzip --db prn --collection "$collection" \
		| ssh $SSH_OPTS "$HOST" "cd $REMOTE_DIR && docker compose exec -T mongo mongorestore --archive --gzip --drop"
done
