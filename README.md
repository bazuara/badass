# B.A.D.A.S.S: Bgp At Doors of Autonomous Systems is Simple

<p align="center">
  <img src="./images/badass_banner.png" alt="BADASS Project Banner" width="60%" />
</p>

## Overview

Welcome to **BADASS**, a network administration project where we built, step by step, a data center style fabric out of containers.
We started with two Docker images inside **GNS3**, stretched a Layer 2 network across a routed one with **VXLAN**, and ended with a **BGP EVPN** control plane that learns where every MAC address lives, all on **FRRouting** and plain Linux networking.

## What This Project Covers

Throughout this project, we:
- Built a router image (**FRR** with `zebra`, `bgpd`, `ospfd` and `isisd`) and a host image (**Alpine** + **BusyBox**) and ran them as **GNS3** Docker nodes.
- Created a **VXLAN** (VNI 10) between two routers, first with static unicast tunnels and then with a **multicast** group for flooding.
- Deployed a **BGP EVPN** fabric: one **Route Reflector** and three **VTEPs** over an **OSPF** underlay, iBGP on loopbacks in AS 1, and hosts on a shared `20.1.1.0/24` tenant network.
- Watched EVPN **type 3** (IMET) and **type 2** (MAC/IP) routes appear and disappear as hosts came up.
- Captured the traffic with **Wireshark**: OSPF, BGP, and ICMP wrapped in VXLAN (VNI 10) on UDP 4789.
- Automated everything: one `make` builds the lab VM, `deploy.py` builds the images and the GNS3 project through its REST API, and `test.py` walks through the checks phase by phase.

## Parts

| Part | Topic | Docs |
|------|-------|------|
| [P1](./P1) | GNS3 configuration with Docker: router and host images | [`P1/`](./P1) |
| [P2](./P2) | Discovering a VXLAN: static unicast and dynamic multicast | [`P2/README.md`](./P2/README.md) |
| [P3](./P3) | Discovering BGP with EVPN: Route Reflector + 3 VTEPs + 3 hosts | [`P3/README.md`](./P3/README.md) |

Every part ships its exported `Px.gns3project` (base images included). P2 and P3 add their captures, a `deploy.py` and a guided `test.py`; their READMEs cover topology, addressing, files, verification, troubleshooting and the theory behind each step.

## Quick Start

One Vagrant VM (Ubuntu 24.04 + Docker + GNS3) runs the three parts. The whole repo is mounted inside it at `/home/vagrant/badass`.

```bash
make             # check prerequisites, then create and provision the VM (first time 15-30 min), or boot it
make ssh         # shell in the VM
make provision   # re-run the provisioning
make halt        # power off
make status      # VM state
make destroy     # delete the VM
make check       # only check that Vagrant and VirtualBox are installed
```

Inside the VM, with the GNS3 GUI open:

```bash
cd ~/badass/P3 && ./deploy.py && ./test.py     # same for P2
cd ~/badass/P1 && docker compose build         # then import P1.gns3project
```

Each part builds its own images (`p1-*_rcabezas`, `*_rcabezas`, `*_bazuara`), so all three coexist in the same VM.

## Repository Layout

```
.
├── Makefile                        # make: lab VM lifecycle
├── Vagrantfile                     # Ubuntu 24.04 VM shared by P1, P2 and P3
├── 01_install_docker_and_GNS3.sh   # provisioning: Docker, GNS3, Wireshark
├── images/                         # README assets
├── P1/                             # router and host images + P1.gns3project
├── P2/                             # VXLAN configs, deploy.py, test.py, captures
└── P3/                             # BGP EVPN configs, deploy.py, test.py, captures
```

## 🛠️ Technologies Used

[![GNS3](https://img.shields.io/badge/GNS3-0A9396?style=flat-square&logoColor=white)](https://www.gns3.com/)  
Network emulator. Ran the routers and hosts as Docker nodes, wired the topologies and exported each part as a portable project.

[![FRRouting](https://img.shields.io/badge/FRRouting-D62F2F?style=flat-square&logoColor=white)](https://frrouting.org/)  
Open-source routing suite (successor of Quagga). Provided OSPF, iBGP, the Route Reflector and the L2VPN EVPN address family.

[![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat-square&logo=docker&logoColor=white)](https://www.docker.com/)  
Container platform. Packaged the router and host images that GNS3 runs as network nodes.

[![Alpine Linux](https://img.shields.io/badge/Alpine_Linux-0D597F?style=flat-square&logo=alpinelinux&logoColor=white)](https://alpinelinux.org/)  
Minimal base for the hosts, with BusyBox, iproute2 and tcpdump.

[![Vagrant](https://img.shields.io/badge/Vagrant-1868F2?style=flat-square&logo=vagrant&logoColor=white)](https://www.vagrantup.com/)  
Defined the reproducible lab VM, provisioned from a single script.

[![VirtualBox](https://img.shields.io/badge/VirtualBox-183A61?style=flat-square&logo=virtualbox&logoColor=white)](https://www.virtualbox.org/)  
Hypervisor running the Ubuntu 24.04 lab VM.

[![Wireshark](https://img.shields.io/badge/Wireshark-1679A7?style=flat-square&logo=wireshark&logoColor=white)](https://www.wireshark.org/)  
Captured and decoded OSPF, BGP and VXLAN traffic straight from the GNS3 links.

[![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)  
Drove the GNS3 REST API to deploy the topologies and ran the guided tests.

[![Ubuntu](https://img.shields.io/badge/Ubuntu-E95420?style=flat-square&logo=ubuntu&logoColor=white)](https://ubuntu.com/)  
Operating system of the lab VM.

## What We Learned

By completing this project, we gained hands-on experience in:
- Layer 2 vs Layer 3, Linux bridges vs switches, and how VXLAN carries Ethernet over IP/UDP with a 24 bit VNI.
- Why multicast scales better than broadcast or static tunnel lists for BUM traffic.
- Routing daemons (`zebra`, `bgpd`, `ospfd`, `isisd`) and the Zebra, Quagga, FRR lineage.
- BGP basics (AS, eBGP vs iBGP) and why a Route Reflector replaces the iBGP full mesh.
- BGP EVPN as an MP-BGP address family, VTEPs, and the role of route types 2 and 3.
- Automating a GUI-first tool through its API so a whole lab can be rebuilt in minutes.

---

## 👤 Authors

**Bruno Azuara**  
42 Madrid, BADASS Project  
[github.com/bazuara](https://github.com/bazuara)

**Raúl Cabezas**  
42 Madrid, BADASS Project  
[github.com/rcabezas29](https://github.com/rcabezas29)
