FROM alpine:3.20

RUN apk add --no-cache \
    busybox \
    busybox-extras \
    iproute2 \
    iputils \
    bash \
    traceroute \
    tcpdump

# Interfaces up, no IP (the IP is set by hand, see P3/_bazuara-N_host)
CMD ["/bin/sh", "-c", "for i in /sys/class/net/eth*; do ip link set \"${i##*/}\" up 2>/dev/null; done; exec /bin/bash"]
