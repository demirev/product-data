# Settings shared by the Hetzner deployment scripts; sourced, never run.

# The server, its firewall, its primary IP and the uploaded ssh key share this name.
NAME=prn-web
SERVER_TYPE=cx23
LOCATION=nbg1
IMAGE=ubuntu-24.04
SSH_PUBLIC_KEY=~/.ssh/id_ed25519.pub
REMOTE_DIR=/opt/product-data
# Space-separated domain names whose DNS points at the primary IP; Caddy fetches
# a certificate for each. Empty serves plain HTTP on port 80.
DOMAIN="analyzeproducts.com www.analyzeproducts.com"
# Unless true, sh/sync_data.sh publishes only releases with an LLM-extracted
# product name and description.
SHOW_IF_NO_LLM_SUMMARY=false

SSH_OPTS="-o StrictHostKeyChecking=accept-new"
