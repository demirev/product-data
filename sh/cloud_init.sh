#!/bin/bash
# Runs once as root on the server's first boot (passed as user data by
# sh/respawn_vm.sh). Installs Docker Engine with the compose plugin, and rsync
# for sh/deploy.sh.
apt-get update
apt-get install -y rsync
curl -fsSL https://get.docker.com | sh
