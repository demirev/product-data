#!/bin/bash
# Replaces the server's copy of the explorer's read model (the fe_* collections)
# with the one in the local compose mongo. Rerun to publish fresh data. Unless
# SHOW_IF_NO_LLM_SUMMARY is true, only releases with an LLM-extracted product
# name and description are sent, and the server recounts companies and facets.
set -euo pipefail
cd "$(dirname "$0")/.."
source sh/config.sh

HOST="root@$(hcloud server ip "$NAME")"
LLM_ONLY='{"need.product": {"$nin": [null, ""]}, "need.what_it_is": {"$nin": [null, ""]}}'

# Only the local docker may need root; hcloud and ssh run as you.
DOCKER=docker
if ! docker info > /dev/null 2>&1; then
	sudo -v
	DOCKER="sudo docker"
fi

for collection in fe_releases fe_companies fe_meta fe_need_map; do
	echo "Syncing $collection..."
	query=()
	if [ "$collection" = fe_releases ] && [ "$SHOW_IF_NO_LLM_SUMMARY" != true ]; then
		query=(--query "$LLM_ONLY")
	fi
	$DOCKER compose exec -T mongo mongodump --quiet --archive --gzip --db prn --collection "$collection" "${query[@]}" \
		| ssh $SSH_OPTS "$HOST" "cd $REMOTE_DIR && docker compose exec -T mongo mongorestore --archive --gzip --drop"
done

if [ "$SHOW_IF_NO_LLM_SUMMARY" != true ]; then
	echo "Recounting companies and facets..."
	ssh $SSH_OPTS "$HOST" "cd $REMOTE_DIR && docker compose exec -T web python py/api/readmodel.py --recount"
fi
