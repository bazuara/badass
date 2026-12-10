#!/usr/bin/env bash
# ============================================================
# 01_install_docker_and_GNS3.sh
# Provision script for a Vagrant VM (Ubuntu 24.04 Noble).
# - Installs Docker CE
# - Adds the vagrant user to the docker group
# - Installs GNS3 (server + GUI)
#
# Usage: called automatically by Vagrant provisioner, or run
#        manually inside the VM with: sudo bash 01_install_docker_and_GNS3.sh
# ============================================================

set -euo pipefail

# ── Colour helpers ───────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
info()  { echo -e "${GREEN}[INFO]${NC}  $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC}  $*"; }
error() { echo -e "${RED}[ERROR]${NC} $*" >&2; exit 1; }

# ── Root / sudo check ────────────────────────────────────────
[[ $EUID -eq 0 ]] || error "This script must be run as root. Use: sudo bash $0"

# ── Resolve the real (non-root) user ─────────────────────────
# Inside Vagrant the provisioner runs as root; SUDO_USER is set
# when invoked via sudo, otherwise fall back to 'vagrant'.
REAL_USER="${SUDO_USER:-vagrant}"

# ── 1. Update package index ──────────────────────────────────
info "Updating package index…"
apt-get update -qq

# ── 2. Install common dependencies ───────────────────────────
info "Installing base dependencies…"
apt-get install -y -qq \
  ca-certificates curl gnupg lsb-release \
  software-properties-common apt-transport-https

# ════════════════════════════════════════════════════════════
#  DOCKER
# ════════════════════════════════════════════════════════════

# ── 3. Add Docker GPG key ────────────────────────────────────
info "Adding Docker GPG key…"
DOCKER_KEYRING="/usr/share/keyrings/docker-archive-keyring.gpg"
curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  | gpg --dearmor -o "$DOCKER_KEYRING"
chmod a+r "$DOCKER_KEYRING"

# ── 4. Add Docker APT repository ────────────────────────────
info "Adding Docker APT repository…"
DISTRO="$(lsb_release -cs)"
echo "deb [arch=$(dpkg --print-architecture) signed-by=${DOCKER_KEYRING}] \
https://download.docker.com/linux/ubuntu ${DISTRO} stable" \
  | tee /etc/apt/sources.list.d/docker.list > /dev/null

# ── 5. Install Docker CE ─────────────────────────────────────
info "Installing Docker CE…"
apt-get update -qq
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

# ── 6. Enable and start Docker ───────────────────────────────
info "Enabling Docker service…"
systemctl enable docker
systemctl start docker

# ── 7. Add user to docker group ──────────────────────────────
info "Adding '$REAL_USER' to the 'docker' group…"
usermod -aG docker "$REAL_USER"

# ── 8. Verify Docker ─────────────────────────────────────────
DOCKER_VERSION=$(docker --version 2>/dev/null || true)
if [[ -n "$DOCKER_VERSION" ]]; then
  info "✅  $DOCKER_VERSION installed successfully."
else
  error "Docker installation could not be verified."
fi

# ════════════════════════════════════════════════════════════
#  GNS3
# ════════════════════════════════════════════════════════════

# ── 9. Add GNS3 PPA ──────────────────────────────────────────
# Added by hand instead of add-apt-repository: on 24.04 that tool queries the
# Launchpad API, which sometimes answers 504 and aborts the provisioning.
info "Adding GNS3 PPA…"
GNS3_KEY_FPR="B83AAABFFBD82D21B543C8EA86C22C2EC6A24D7F"   # signing key of ~gns3/ubuntu/ppa
GNS3_KEYRING="/usr/share/keyrings/gns3-ppa.gpg"
for attempt in 1 2 3 4 5; do
  if curl -fsSL "https://keyserver.ubuntu.com/pks/lookup?op=get&search=0x${GNS3_KEY_FPR}" \
       | gpg --batch --yes --dearmor -o "$GNS3_KEYRING"; then
    break
  fi
  warn "Key download failed (attempt $attempt), retrying in 10 s…"
  sleep 10
done
GNS3_KEY_INFO="$(gpg --show-keys --with-colons "$GNS3_KEYRING" 2>/dev/null || true)"
grep -q "^fpr:.*${GNS3_KEY_FPR}:" <<< "$GNS3_KEY_INFO" \
  || error "GNS3 PPA key missing or fingerprint mismatch"
chmod a+r "$GNS3_KEYRING"
echo "deb [signed-by=${GNS3_KEYRING}] https://ppa.launchpadcontent.net/gns3/ppa/ubuntu ${DISTRO} main" \
  > /etc/apt/sources.list.d/gns3-ppa.list
apt-get update -qq

# ── 10. Pre-accept ubridge/wireshark licence prompt ──────────
info "Pre-accepting ubridge/wireshark EULA…"
echo "ubridge ubridge/install-setuid boolean true" | debconf-set-selections
echo "wireshark-common wireshark-common/install-setuid boolean true" | debconf-set-selections

# ── 11. Install GNS3 server + GUI ────────────────────────────
info "Installing GNS3 (server + GUI)…"
DEBIAN_FRONTEND=noninteractive apt-get install -y \
  gns3-server gns3-gui

# ── 12. Add user to GNS3-related groups ──────────────────────
info "Adding '$REAL_USER' to gns3, ubridge, wireshark, kvm groups…"
for GRP in gns3 ubridge wireshark kvm; do
  if getent group "$GRP" > /dev/null 2>&1; then
    usermod -aG "$GRP" "$REAL_USER"
    info "  → added to '$GRP'"
  else
    warn "  → group '$GRP' not found, skipping."
  fi
done

# ── 12b. Let non-root users capture with Wireshark (GNS3 link captures) ──
info "Allowing packet capture for '$REAL_USER'…"
echo "wireshark-common wireshark-common/install-setuid boolean true" | debconf-set-selections
DEBIAN_FRONTEND=noninteractive dpkg-reconfigure -f noninteractive wireshark-common
usermod -aG wireshark "$REAL_USER"

# ── 13. Verify GNS3 server ───────────────────────────────────
GNS3_VERSION=$(gns3server --version 2>/dev/null || true)
if [[ -n "$GNS3_VERSION" ]]; then
  info "✅  GNS3 server $GNS3_VERSION installed successfully."
else
  warn "gns3server binary not found in PATH; installation may still be ok."
fi

# ── Done ─────────────────────────────────────────────────────
echo ""
info "🎉 Provisioning complete!"
warn "Group changes take effect on next login."
warn "Inside the VM run: 'newgrp docker' to use Docker without re-logging in."
