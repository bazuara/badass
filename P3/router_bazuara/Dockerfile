# Build context is P3/ (see docker-compose.yml), so the node configs can be copied in.
FROM frrouting/frr:v8.4.1

RUN apk add --no-cache busybox
ENV PATH="/bin:/sbin:/usr/bin:/usr/sbin:${PATH}"

# Daemons: zebra, bgpd, ospfd, isisd
COPY router_bazuara/daemons /etc/frr/daemons
RUN touch /etc/frr/vtysh.conf

# Per-node configuration, applied at boot by the entrypoint
COPY _bazuara-1 _bazuara-2 _bazuara-3 _bazuara-4 /p3/

COPY router_bazuara/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
CMD []
