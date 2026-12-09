#!/bin/sh
# Router entrypoint for P3.
# 1. Starts FRR in the background.
# 2. Applies the config file of this node (/p3/<node name>), baked into the image.
# 3. Leaves a shell on the GNS3 console.

# Node name: NODE env var (set by deploy.py) or the hostname (GNS3 uses the node name)
NODE="${NODE:-$(hostname)}"
CONF="/p3/$NODE"

/usr/lib/frr/docker-start > /var/log/frr-start.log 2>&1 &

# Wait for the daemons we configure (max 30 s)
i=0
for d in zebra ospfd bgpd; do
  until [ -S "/var/run/frr/$d.vty" ] || [ "$i" -ge 30 ]; do
    i=$((i + 1))
    sleep 1
  done
done
sleep 1

if [ -f "$CONF" ]; then
  echo "[$NODE] applying $CONF (log: /var/log/p3-node.log)"
  sh "$CONF" > /var/log/p3-node.log 2>&1
  echo "[$NODE] done"
else
  echo "[$NODE] no config in /p3 for this node, FRR runs empty"
fi

# Console shell, respawned if someone types exit
while :; do
  /bin/sh
  sleep 1
done
