#!/bin/sh
# Rebuild the collector image from this share, recreate the container, restart
# the dashboard. Run on Matrix:  sh /mnt/user/appdata/strategyforge/rebuild.sh
# (a script, because a pasted long docker run line can wrap and start nothing).
set -e
cd /mnt/user/appdata/strategyforge
docker build -t strategyforge:latest .
docker rm -f strategyforge 2>/dev/null || true
docker run -d --name strategyforge --restart unless-stopped --network bridge \
  --env-file /mnt/user/appdata/strategyforge/data/collector.env \
  -v /mnt/user/appdata/strategyforge/data:/data \
  -v /mnt/user/appdata/davesbridge/data:/bridge:ro \
  strategyforge:latest
docker restart strategyforge-web
docker ps --filter name=strategyforge
