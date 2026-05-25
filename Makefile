# ============================================================
# Makefile - Vagrant environment manager
# ============================================================

.PHONY: all check p1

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

# ── p1: bring up the VM in the p1 folder ────────────────────
p1: check
	@echo "Starting p1..."
	@cd P1 && vagrant up

# ── p2: bring up the VM in the p2 folder ────────────────────
p2: check
	@echo "Starting p2..."
	@cd P2 && vagrant up

# ── p3: bring up the VM in the p3 folder ────────────────────
p3: check
	@echo "Starting p3..."
	@cd P3 && vagrant up

# ── destroy: tear down all VMs ───────────────────────────────
destroy:
	@for dir in P1 P2 P3; do \
		if [ -d "$$dir" ] && [ -f "$$dir/Vagrantfile" ]; then \
			echo "Destroying $$dir..."; \
			cd $$dir && vagrant destroy -f && cd ..; \
		else \
			echo "  ⚠️  $$dir not found or has no Vagrantfile, skipping."; \
		fi \
	done
	@echo "All VMs destroyed."
