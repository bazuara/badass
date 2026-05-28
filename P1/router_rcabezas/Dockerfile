FROM frrouting/frr:v8.4.1

# Install BusyBox
RUN apk add --no-cache busybox

# Ensure BusyBox is in PATH
ENV PATH="/bin:/sbin:/usr/bin:/usr/sbin:${PATH}"

# Configure FRR daemons
COPY daemons /etc/frr/daemons

# Entrypoint
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]