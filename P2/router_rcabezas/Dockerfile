# Build context is P2/ (see docker-compose.yml), so the node configs can be copied in.
FROM frrouting/frr:v8.4.1

RUN apk add --no-cache busybox
ENV PATH="/bin:/sbin:/usr/bin:/usr/sbin:${PATH}"

# Daemons: zebra, bgpd, ospfd, isisd (P1 image). P2 does not configure FRR:
# VXLAN and the bridge are kernel objects created with iproute2 (ip, bridge).
COPY router_rcabezas/daemons /etc/frr/daemons
RUN touch /etc/frr/vtysh.conf

# Per-node configuration, both modes (_s static, _g multicast group), applied at boot
COPY _rcabezas-1_s _rcabezas-1_g _rcabezas-2_s _rcabezas-2_g /p2/

COPY router_rcabezas/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
CMD []
