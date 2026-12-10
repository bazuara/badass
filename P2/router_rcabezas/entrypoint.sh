#!/bin/sh
# Router entrypoint for P2.
# 1. Starts FRR in the background (not used by P2, kept from the P1 image).
# 2. Applies the VXLAN config of this node, baked into the image:
#      /p2/_rcabezas-<N>_<MODE>   N from the node name (router_rcabezas-N), MODE s or g
# 3. Leaves a shell on the GNS3 console.

# Node name: NODE env var (set by deploy.py) or the hostname (GNS3 uses the node name)
NODE="${NODE:-$(hostname)}"
MODE="${MODE:-s}"   # s = static unicast (boot default), g = multicast group
CONF="/p2/_rcabezas-${NODE##*-}_$MODE"

/usr/lib/frr/docker-start > /var/log/frr-start.log 2>&1 &

if [ -f "$CONF" ]; then
  echo "[$NODE] applying $CONF (log: /var/log/p2-node.log)"
  sh -e "$CONF" > /var/log/p2-node.log 2>&1
  echo "exit $?" >> /var/log/p2-node.log
  echo "[$NODE] done"
else
  echo "[$NODE] no config in /p2 for this node"
fi

# Console shell, respawned if someone types exit
while :; do
  /bin/sh
  sleep 1
done
