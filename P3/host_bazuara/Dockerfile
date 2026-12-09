FROM alpine:3.20

RUN apk add --no-cache \
    busybox \
    busybox-extras \
    iproute2 \
    iputils \
    bash \
    traceroute \
    tcpdump

# Interfaces up with no IPv4 (set by hand, see P3/_bazuara-N_host).
# IPv6 enabled so the kernel sends neighbor discovery when the link comes up:
# that first frame lets the VTEP learn the MAC (EVPN type 2) without any IP configured.
CMD ["/bin/sh", "-c", "sysctl -qw net.ipv6.conf.all.disable_ipv6=0 2>/dev/null; for i in /sys/class/net/eth*; do n=${i##*/}; sysctl -qw net.ipv6.conf.$n.disable_ipv6=0 2>/dev/null; ip link set $n up 2>/dev/null; done; exec /bin/bash"]
