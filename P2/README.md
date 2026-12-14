# P2: Discovering a VXLAN

Two routers stretch a single L2 segment (VNI 10) over an IP network, first with a
static unicast tunnel and then with a multicast group. The two hosts end up in the
same broadcast domain without knowing that an IP network sits between them.

Everything on the routers is automatic: they boot in static mode, and multicast mode is
one script per router. The only manual step is giving the hosts an IP.

This README also holds the theory we need for the defense of P1 and P2.

## Contents

- [Topology](#topology)
- [Addressing plan](#addressing-plan)
- [Files](#files)
- [Run it](#run-it)
- [Verification](#verification)
- [Troubleshooting](#troubleshooting)
- [Theory](#theory)

---

## Topology

```
 host_rcabezas-1                                          host_rcabezas-2
   eth0 30.1.1.1/24                                        eth0 30.1.1.2/24
        |                                                        |
      eth1                                                     eth1
 router_rcabezas-1 --eth0--- Switch_rcabezas ---eth0-- router_rcabezas-2
   eth0 10.1.1.1/24                                        eth0 10.1.1.2/24
   br0 = { eth1, vxlan10 }                                 br0 = { eth1, vxlan10 }

            <=========== VXLAN VNI 10, UDP 4789 ===========>
```

| Node                | Image                       | Role                                   |
|---------------------|-----------------------------|----------------------------------------|
| `router_rcabezas-1` | `router_rcabezas:latest`    | VTEP 1                                 |
| `router_rcabezas-2` | `router_rcabezas:latest`    | VTEP 2                                 |
| `Switch_rcabezas`   | GNS3 built-in Ethernet switch | Underlay L2 segment between VTEPs    |
| `host_rcabezas-1`   | `host_rcabezas:latest`      | Tenant host behind VTEP 1              |
| `host_rcabezas-2`   | `host_rcabezas:latest`      | Tenant host behind VTEP 2              |

| Link                         | Endpoint A                 | Endpoint B               |
|------------------------------|----------------------------|--------------------------|
| Underlay                     | `router_rcabezas-1` eth0   | `Switch_rcabezas` e0     |
| Underlay                     | `router_rcabezas-2` eth0   | `Switch_rcabezas` e1     |
| Access                       | `router_rcabezas-1` eth1   | `host_rcabezas-1` eth0   |
| Access                       | `router_rcabezas-2` eth1   | `host_rcabezas-2` eth0   |

## Addressing plan

| Item              | Value              |
|-------------------|--------------------|
| Underlay network  | `10.1.1.0/24`      |
| Tenant network    | `30.1.1.0/24`      |
| VNI               | `10`               |
| UDP port          | `4789` (IANA)      |
| Multicast group   | `239.1.1.1`        |

The routers have no IP on `eth1` nor on `br0`: they only switch frames for the tenant.

## Files

| File                         | What it is                                                                  |
|------------------------------|------------------------------------------------------------------------------|
| `_rcabezas-1_s`, `_rcabezas-2_s` | Router config, static unicast VXLAN. Applied automatically at boot.     |
| `_rcabezas-1_g`, `_rcabezas-2_g` | Router config, multicast group VXLAN. Run by hand to switch modes.      |
| `_rcabezas-1_host`, `_rcabezas-2_host` | The only manual step: the host IP (same in both modes).           |
| `router_rcabezas/`           | Router image: FRR 8.4.1 (P1 image) + the four router configs + entrypoint.  |
| `host_rcabezas/`             | Host image: Alpine + BusyBox + iproute2/tcpdump. Interfaces up, no IP.      |
| `deploy.py`                  | Builds the images and creates/starts the topology through the GNS3 API.    |
| `test.py`                    | Guided tests, created according to the subject: static mode, then multicast. |
| `P2.gns3project`             | Portable GNS3 export.                                                        |
| `captures/p2-static.pcap`, `captures/p2-multicast.pcap` | Captures of host ping on the `router_rcabezas-1` to `Switch_rcabezas` link, one per mode. |
| `../Vagrantfile`, `../01_install_docker_and_GNS3.sh` | The lab VM shared by P1, P2 and P3 (Ubuntu 24.04 + Docker + GNS3). |

`_s` / `_g` / `_host` follow the file names of the subject (`_wil-1_s`, `_wil-1_g`, `_wil-1_host`).

How the automation works: the router image contains the four router files under `/p2/`.
At boot the entrypoint starts FRR, runs `/p2/_rcabezas-<N>_<MODE>` (`N` from the node name,
`router_rcabezas-N`, taken from the `NODE` env var that `deploy.py` sets or the hostname;
`MODE` is `s` unless the node has `MODE=g` in its environment), logs to `/var/log/p2-node.log`
(last line `exit 0` when every command worked) and leaves a shell on the GNS3 console.
Each router file deletes any previous `vxlan10`/`br0` first, so running `_g` switches to multicast
and running `_s` switches back.

### What the files run

The commands below are exactly what the `_rcabezas-N_s` / `_g` / `_host` files run.

#### Static unicast mode

`router_rcabezas-1`:

```bash
ip addr add 10.1.1.1/24 dev eth0
ip link add vxlan10 type vxlan id 10 dev eth0 local 10.1.1.1 remote 10.1.1.2 dstport 4789
ip link add br0 type bridge
ip link set vxlan10 master br0
ip link set eth1 master br0
ip link set vxlan10 up
ip link set eth1 up
ip link set br0 up
```

`router_rcabezas-2`: same commands swapping `local` and `remote`, and `10.1.1.2/24` on `eth0`.
Applied at boot; to re-apply from the router shell: `sh /p2/_rcabezas-N_s`.

#### Dynamic multicast mode

Only the VXLAN interface changes: `remote` becomes `group`.

```bash
ip link del vxlan10   # if the static one exists
ip link add vxlan10 type vxlan id 10 dev eth0 group 239.1.1.1 dstport 4789 ttl auto
ip link set vxlan10 master br0
ip link set vxlan10 up
```

Same command on both routers (`sh /p2/_rcabezas-N_g` does it, with the bridge). Each router joins the group on `eth0` (IGMP) and
sends BUM traffic (broadcast, unknown unicast, multicast) to `239.1.1.1`.

#### Hosts

```bash
# host_rcabezas-1
ip addr add 30.1.1.1/24 dev eth0
# host_rcabezas-2
ip addr add 30.1.1.2/24 dev eth0
```

## Run it

```bash
make vm                      # on the host, from the repo root: lab VM up (first time 15-30 min)
# inside the VM, with the GNS3 GUI open:
cd ~/badass/P2
./deploy.py                  # build images, create project P2, start every node
./deploy.py --force          # recreate from scratch if P2 already exists
```

Then in GNS3: File > Open project > P2. Routers are already in static mode; paste
`_rcabezas-N_host` in each host console (or let `./test.py` apply it).

Export for submission: `./deploy.py export` (stops the nodes and writes `P2.gns3project`).
Docker images are not part of a GNS3 export: after importing elsewhere, run `./deploy.py build`.

## Verification

`./test.py` runs the checks below in order (after `./deploy.py`), first in static mode and then in
multicast mode. It waits for Enter where you have to do something in GNS3 (host IPs, switching
to multicast, starting a capture), and prints PASS / FAIL per check. `./test.py --from 6` resumes
at a given phase.

1. Router configs applied at boot (static mode)
2. Underlay: `eth0` addresses, router to router ping
3. Static VXLAN: `vxlan10` (id 10, dstport 4789, remote), `br0` ports, flood entry
4. Hosts: IPs, ping across the VXLAN with TTL 64 (same L2), remote MACs in the FDB
5. Capture, static mode (guided): VXLAN VNI 10 with ICMP inside, all unicast
6. Switch to multicast: `vxlan10` with group `239.1.1.1`, group joined on `eth0`
7. Hosts again: ping, remote MACs learned behind the other VTEP
8. Capture, multicast mode (guided): the ARP request goes to `239.1.1.1`, then unicast ICMP

| Check                          | Command                          | Expected                                                    |
|--------------------------------|----------------------------------|-------------------------------------------------------------|
| Underlay                       | `ping -c3 10.1.1.2` (router-1)   | replies                                                     |
| VXLAN parameters               | `ip -d link show vxlan10`        | `vxlan id 10`, `dstport 4789`, `remote 10.1.1.2` or `group 239.1.1.1` |
| Bridge ports                   | `bridge link show`               | `eth1` and `vxlan10` with `master br0`                      |
| Default flood entry            | `bridge fdb show dev vxlan10`    | `00:00:00:00:00:00 dst 10.1.1.2` (static) or `dst 239.1.1.1` (multicast) |
| Group membership (multicast)   | `ip maddr show dev eth0`         | `239.1.1.1` listed                                          |
| Tenant connectivity            | `ping -c3 30.1.1.2` (host-1)     | replies                                                     |
| MAC learning after the ping    | `bridge fdb show dev vxlan10`    | remote host MAC `dst 10.1.1.2`                               |
| Negative test                  | `ip link set vxlan10 down`       | host ping fails                                             |

Reference captures (open with Wireshark, filter `vxlan`): `captures/p2-static.pcap` (all VXLAN
unicast 10.1.1.1 <-> 10.1.1.2) and `captures/p2-multicast.pcap` (ARP request sent to `239.1.1.1`,
then unicast). Both carry VNI 10 with the host ARP and ICMP inside.

Capture on a router to switch link in GNS3, filter `udp.port == 4789`:

- Outer frame: `10.1.1.1 -> 10.1.1.2`, UDP 4789, VXLAN header with VNI 10.
- Inner frame: the original Ethernet frame between hosts, with ICMP inside.
- Multicast mode: the first ARP request travels to `239.1.1.1`. Once each VTEP
  has learned the other host's MAC, the replies and the ICMP go unicast VTEP to VTEP.

## Troubleshooting

| Symptom                              | Look at                                                              |
|--------------------------------------|-----------------------------------------------------------------------|
| Router has no `vxlan10`              | `cat /var/log/p2-node.log`, `echo $NODE`, `ls /p2`                    |
| Underlay ping fails                  | `ip addr show eth0` on both routers, links to `Switch_rcabezas`      |
| Wrong VXLAN parameters               | `ip -d link show vxlan10`: `id 10`, `dstport 4789`, `remote` or `group` |
| Frames do not cross the router       | `bridge link show`: `eth1` and `vxlan10` both with `master br0`      |
| Hosts cannot ping                    | Host IPs, `bridge fdb show dev vxlan10`: flood entry `00:00:00:00:00:00` and the remote host MAC |
| Multicast mode: no ARP reply         | `ip maddr show dev eth0` must list `239.1.1.1` on both routers       |

To switch modes by hand from a router shell: `sh /p2/_rcabezas-N_g` or `sh /p2/_rcabezas-N_s`.

---

## Theory

### GNS3 internals

GNS3 is an orchestrator, not an emulator.

- **GUI** (Qt client) only draws the canvas. It talks to **gns3server** through a REST API.
- **gns3server** starts and stops the real processes. In our setup the server runs inside the Vagrant VM.
- **Node types**: Dynamips (emulates Cisco IOS hardware), IOU (IOS on Unix), QEMU/KVM (full VMs),
  VPCS (toy PCs), Docker (containers) and built-in devices (Ethernet switch, hub, cloud, NAT).
  Our `Switch_rcabezas` is a built-in switch implemented by Dynamips, which is why the export
  contains `project-files/dynamips/`.
- **Links** are virtual cables. **ubridge** joins the interfaces of two nodes with UDP tunnels
  or veth pairs, and is also where GNS3 attaches Wireshark captures.
- **Docker nodes** are normal containers on the VM kernel. Each one gets its own network
  namespace, and GNS3 injects `eth0..ethN` into it.

When we drag a router onto the canvas, the GUI asks the server to create a node. The server runs
`docker create` from the image, and when we start it, it wires its interfaces with ubridge.

### Layer 2 vs Layer 3

|                  | Layer 2 (data link)          | Layer 3 (network)               |
|------------------|------------------------------|---------------------------------|
| Address          | MAC (48 bit, flat)           | IP (hierarchical, prefix/mask)  |
| Unit             | Frame                        | Packet                          |
| Device           | Switch / bridge              | Router                          |
| Scope            | Broadcast domain             | Between networks                |
| Forwarding       | MAC table (FDB), flooding    | Routing table, longest prefix   |
| Glue             | ARP maps IP to MAC           | TTL avoids loops                |

Two PCs on the same switch and the same subnet do not need a router: they resolve each
other's MAC with ARP and talk directly. A router is needed only to leave the subnet.
A router also decrements TTL, isolates broadcast domains and makes routing decisions.

VXLAN deliberately blurs this line: it carries L2 frames inside L3 packets.

### Packet-routing software: Zebra, Quagga, FRR

Software routers are a set of user-space daemons plus the Linux kernel.

- **GNU Zebra** (1996) was the original suite. **Quagga** (2003) forked it when Zebra stalled.
  **FRRouting** (2017) forked Quagga and is the maintained one. We use FRR because it supports EVPN.
- **zebra** is the core daemon: it collects routes from the protocol daemons into the RIB,
  picks the best ones and installs them into the kernel FIB through netlink.
  It also reports interface and address changes back to the daemons.
- **Protocol daemons** (`bgpd`, `ospfd`, `isisd`, ...) talk to their peers and feed zebra.
- **vtysh** is the unified Cisco-like shell for all daemons. **watchfrr** restarts any daemon that dies.

Chain: `bgpd/ospfd/isisd -> zebra (RIB) -> kernel (FIB) -> packets forwarded`.

### bgpd, ospfd, isisd

| Daemon   | Protocol | Family        | Typical use                   | Metric / decision               | Neighbors                         |
|----------|----------|---------------|-------------------------------|---------------------------------|-----------------------------------|
| `ospfd`  | OSPFv2   | Link-state    | Enterprise IGP, inside one AS | Cost (from bandwidth), Dijkstra | Auto, Hellos to `224.0.0.5`, IP proto 89 |
| `isisd`  | IS-IS    | Link-state    | Large ISP backbones           | Cost, Dijkstra                  | Auto, runs directly over L2 (not IP), TLV based |
| `bgpd`   | BGP-4    | Path-vector   | Between ASes, and overlays    | Policy and attributes (AS_PATH, LOCAL_PREF, MED, ...) | Configured by hand, TCP 179 |

One breath: OSPF builds a map of the network, IS-IS does the same with a different encoding,
BGP exchanges reachability between domains based on policy.

In this project: `ospfd` is the P3 underlay, `bgpd` is the P3 overlay (EVPN), and `isisd`
is enabled only because the subject requires it in the router image.

### BGP at a glance

- An **Autonomous System** (AS) is a set of networks under one administration and one routing policy,
  identified by an AS number (16 or 32 bit; private ranges exist, like the AS 1 we use in the lab).
- **eBGP** runs between different ASes. **iBGP** runs inside one AS to spread external routes.
- iBGP does not re-advertise routes learned from one iBGP peer to another iBGP peer (loop
  prevention). That forces a full mesh, `n(n-1)/2` sessions, which Route Reflectors solve (P3).
- **Path-vector**: each route carries the list of ASes it crossed (`AS_PATH`). A router rejects
  routes that already contain its own AS. No AS needs to know the internal topology of another.
- **Why BGP scales**: no periodic floods, only incremental updates over TCP. No shared topology
  database, just prefixes plus attributes. It holds the full internet table (around 1M IPv4 prefixes).
- **Why ISPs do not run OSPF between each other**: OSPF floods the full topology to everyone and
  trusts all routers in the area. There is no policy (you cannot say "do not send my customer's
  traffic through my competitor"), it would expose internal design, and one ISP's flap would
  recompute the SPF in all the others. BGP keeps domains separate and decides by policy.
- **MP-BGP** (RFC 4760) adds address families (AFI/SAFI), so BGP can carry more than IPv4 unicast:
  IPv6, VPNs and, in P3, **L2VPN EVPN** (MAC addresses and VTEP membership).

### BusyBox

- A single **multi-call binary** (around 1 MB) that implements around 300 Unix tools (`sh`, `ls`,
  `ip`, `ping`, `ifconfig`, `vi`, ...). Each tool is a symlink to `busybox`, and the binary
  looks at `argv[0]` to decide which applet to run. `busybox ping` also works.
- Alpine uses it as its base userland. That keeps our images small while the GNS3 console still
  gets a shell and the basic network tools.
- Demo: `busybox --list | wc -l` and `ls -l /bin/ping`.

### VXLAN vs VLAN

|                    | VLAN (802.1Q)                     | VXLAN (RFC 7348)                                 |
|--------------------|-----------------------------------|--------------------------------------------------|
| Identifier         | 12 bit VLAN ID, 4094 usable       | 24 bit VNI, around 16M segments                  |
| Where it lives     | 4 byte tag inside the L2 frame    | Full L2 frame inside IP/UDP                      |
| Reach              | One L2 network (trunks)           | Anywhere with IP reachability, can cross routers |
| Loops / redundancy | Spanning Tree, blocked links      | IP underlay, ECMP over all links                 |

Encapsulation (outer to inner):
`Outer Ethernet (14) | Outer IP (20) | UDP (8, dst 4789) | VXLAN (8, flags + VNI) | Original Ethernet frame`.
That is 50 bytes of overhead, so the underlay MTU must be at least 1550 for 1500 byte tenant frames.
The UDP source port is a hash of the inner flow, so the underlay can load-balance with ECMP.

A **VTEP** (VXLAN Tunnel Endpoint) encapsulates and decapsulates. Here both routers are VTEPs.
Note: if `dstport` is not set, Linux uses the legacy port 8472, not 4789.

### Switch vs Linux bridge

- Both are L2 devices: they learn source MACs per port in a **FDB** (forwarding database),
  forward known destinations to one port, and flood unknown, broadcast and multicast frames.
- A **switch** is usually dedicated hardware: ASICs forward at line rate, with many ports.
  `Switch_rcabezas` plays that role for the underlay.
- A **Linux bridge** (`br0`) is the same logic in the kernel, in software. Any interface can be
  a port: physical, veth, or a VXLAN interface. Here `br0` joins the host port (`eth1`) with
  the tunnel (`vxlan10`), so for the host the VXLAN looks like just another switch port.
- `bridge fdb show` shows the bridge FDB, and on `vxlan10` it also shows which remote VTEP IP each MAC sits behind.

### Broadcast vs multicast

- **Broadcast**: one to all on the segment (`ff:ff:ff:ff:ff:ff`, `255.255.255.255`). Everybody
  receives and processes it, whether they care or not. It does not cross routers.
- **Multicast**: one to the group of receivers that asked for it (`224.0.0.0/4`, IGMP to join).
  Only subscribers process it, and multicast routing can carry it across routers.
- **In VXLAN**, the hard part is BUM traffic (ARP requests, unknown destinations). A VTEP must
  deliver it to every other VTEP in the VNI:
  - **Static unicast**: we list every remote VTEP by hand and the sender copies each frame N times
    (head-end replication). Fine for 2 routers, unmanageable for 100.
  - **Multicast**: every VTEP of a VNI joins the same group. A BUM frame is sent once to the
    group, and the network replicates it only towards members. New VTEPs join without touching
    the others, which is why it scales. The cost: the underlay must support multicast routing.
  - **EVPN** (P3) removes that requirement: BGP tells every VTEP which peers belong to each VNI
    (type 3 routes) and which MAC lives where (type 2 routes).
- Known unicast always goes VTEP to VTEP directly, once the MAC has been learned.
