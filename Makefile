# ============================================================
# Makefile - lab VM for P1, P2 and P3 (one Vagrant VM)
# The whole repo is mounted in the VM at /home/vagrant/badass
# ============================================================

.PHONY: all check vm provision ssh halt status destroy

# ── Default target: check prerequisites ─────────────────────
all: check

check:
	@echo "Checking prerequisites..."
	@command -v vagrant >/dev/null 2>&1 \
		&& echo "  ✅  Vagrant $$(vagrant --version)" \
		|| { echo "  ❌  Vagrant not found. Install it first."; exit 1; }
	@vboxmanage --version >/dev/null 2>&1 \
		&& echo "  ✅  VirtualBox $$(vboxmanage --version)" \
		|| { echo "  ❌  VirtualBox not found. Install it first."; exit 1; }
	@echo "All prerequisites OK."

# ── vm: create and provision the VM (Docker + GNS3), or boot it ──
vm: check
	@echo "Starting the lab VM (first time: 15-30 min)..."
	@vagrant up

# ── provision: re-run the provisioning on the running VM ────
provision:
	@vagrant provision

# ── ssh: shell in the VM ─────────────────────────────────────
ssh:
	@vagrant ssh

# ── halt: power off the VM (keeps it) ────────────────────────
halt:
	@vagrant halt

# ── status: VM state ─────────────────────────────────────────
status:
	@vagrant status

# ── destroy: delete the VM ───────────────────────────────────
destroy:
	@vagrant destroy -f
