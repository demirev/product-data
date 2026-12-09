#!/bin/bash
# Copies the web app's source to the server, builds the image there and starts
# mongo, web and caddy (docker-compose.deploy.yml). Rerun after a code change.
set -euo pipefail
cd "$(dirname "$0")/.."
source sh/config.sh

HOST="root@$(hcloud server ip "$NAME")"

ssh $SSH_OPTS "$HOST" "mkdir -p $REMOTE_DIR/analysis/03-tech-waves"
rsync -az --delete -e "ssh $SSH_OPTS" \
	--exclude node_modules --exclude dist --exclude __pycache__ \
	py fe .dockerignore docker-compose.deploy.yml Caddyfile "$HOST:$REMOTE_DIR/"
# The web image needs the wave terms (fe/Dockerfile).
rsync -az -e "ssh $SSH_OPTS" analysis/03-tech-waves/wave_terms.py "$HOST:$REMOTE_DIR/analysis/03-tech-waves/"
# The server's .env makes plain `docker compose` there use the deploy file.
# rsync replaces the Caddyfile with a new file, which caddy sees only on restart.
ssh $SSH_OPTS "$HOST" "cd $REMOTE_DIR \
	&& printf 'COMPOSE_FILE=docker-compose.deploy.yml\nSITE_ADDRESS=%s\n' '${DOMAIN:-:80}' > .env \
	&& docker compose up -d --build --remove-orphans \
	&& docker compose restart caddy \
	&& docker image prune -f"
