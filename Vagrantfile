# -*- mode: ruby -*-
# vi: set ft=ruby :

# Runs first: stop the box's automatic updates so they don't hold the apt lock
$prepare = <<-SCRIPT
  # Some boxes hardcode public DNS servers, often blocked on campus networks.
  # Drop them so the guest uses the VirtualBox NAT resolver (the host's DNS).
  echo "Using the host DNS through VirtualBox NAT..."
  sudo sed -i -E 's/^(DNS|FallbackDNS|DNSSEC)=/#&/' /etc/systemd/resolved.conf
  sudo systemctl restart systemd-resolved
  sleep 2
  if ! getent hosts archive.ubuntu.com >/dev/null; then
    echo "ERROR: DNS still not working inside the VM"
    resolvectl status
    exit 1
  fi

  # The box points to us.archive.ubuntu.com; a Spanish mirror is much faster from Madrid
  echo "Using the es.archive.ubuntu.com mirror..."
  sudo sed -i -E 's#https?://([a-z]{2}\\.)?archive\\.ubuntu\\.com#http://es.archive.ubuntu.com#g' \\
    /etc/apt/sources.list.d/*.sources /etc/apt/sources.list 2>/dev/null || true

  # The desktop packages set NetworkManager as the global netplan renderer, but
  # NetworkManager is only a recommends (not installed): after the reboot eth0 stays
  # unmanaged and the VM has no network. Keep systemd-networkd, as in the box.
  echo "Pinning the netplan renderer to systemd-networkd..."
  printf 'network:\\n  version: 2\\n  renderer: networkd\\n' | sudo tee /etc/netplan/99-vagrant-networkd.yaml >/dev/null
  sudo chmod 600 /etc/netplan/*.yaml

  # needrestart restarts systemd-networkd after installs, which drops Vagrant's SSH
  # session and aborts the provisioning: only list services, the final reboot restarts them
  echo "Setting needrestart to list-only..."
  sudo mkdir -p /etc/needrestart/conf.d
  echo "\\$nrconf{restart} = 'l';" | sudo tee /etc/needrestart/conf.d/90-vagrant.conf >/dev/null

  echo "Disabling automatic apt updates..."
  sudo systemctl disable --now apt-daily.timer apt-daily-upgrade.timer unattended-upgrades || true
  sudo systemctl stop apt-daily.service apt-daily-upgrade.service || true
  sudo apt-get -o DPkg::Lock::Timeout=600 remove -y unattended-upgrades
SCRIPT

# Runs after Docker/GNS3, whose script already did apt-get update
$desktop = <<-SCRIPT
  echo "Installing minimal Ubuntu Desktop..."
  sudo DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=600 install -y --no-install-recommends \
    ubuntu-desktop-minimal gnome-terminal telnet

  # Fail now, not after the reboot, if the network would come up unmanaged
  sudo netplan generate
  if ! ls /run/systemd/network/*.network >/dev/null 2>&1; then
    echo "ERROR: netplan generates no systemd-networkd config, the VM would boot without network"
    exit 1
  fi
SCRIPT

$reboot = <<-SCRIPT
  echo "Installation complete! Rebooting..."
  sudo reboot
SCRIPT

ENV['VAGRANT_DEFAULT_PROVIDER'] = 'virtualbox'

Vagrant.configure("2") do |config|
  # Ubuntu 24.04: the GNS3 PPA builds gns3-gui against PyQt6, which 22.04 does not ship
  config.vm.box = "bento/ubuntu-24.04"
  config.vm.hostname = "badass"

  # ── Shared folders ────────────────────────────────────────
  # Syntax: config.vm.synced_folder "HOST_PATH", "GUEST_PATH"
  config.vm.synced_folder ".", "/home/vagrant/badass"

  config.vm.provider "virtualbox" do |vb|
    vb.memory = "8192"
    vb.cpus = 4
    vb.gui = true
    vb.name = "badass_Ubuntu_24.04"
    vb.customize ["modifyvm", :id, "--graphicscontroller", "vmsvga"]
    vb.customize ["modifyvm", :id, "--natdnshostresolver1", "on"]
  end

  config.vm.provision "shell", inline: $prepare
  config.vm.provision "shell", path: "01_install_docker_and_GNS3.sh"
  config.vm.provision "shell", inline: $desktop
  config.vm.provision "shell", inline: $reboot
end
