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
