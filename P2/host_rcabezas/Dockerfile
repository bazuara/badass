FROM alpine:3.20

RUN apk add --no-cache \
    busybox \
    busybox-extras \
    iproute2 \
    iputils \
    bash \
    traceroute \
    tcpdump

# Interfaces up with no IP (set by hand, see P2/_rcabezas-N_host)
CMD ["/bin/sh", "-c", "for i in /sys/class/net/eth*; do ip link set ${i##*/} up 2>/dev/null; done; exec /bin/bash"]
