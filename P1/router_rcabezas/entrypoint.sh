#!/bin/sh
set -e

# Start FRR
if [ -x /usr/lib/frr/docker-start ]; then
    /usr/lib/frr/docker-start
else
    service frr start
fi
