# P3: Discovering BGP with EVPN

A small data center fabric: one BGP Route Reflector and three VTEPs (leaves) in AS 1.
OSPF builds the underlay, iBGP with the `l2vpn evpn` family is the control plane,
and VXLAN VNI 10 carries the tenant L2 segment between the three hosts.

Everything on the routers is automatic. The only manual step is giving the hosts an IP,
and that is on purpose (see [Verification](#verification)).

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
                         _bazuara-1   (Route Reflector)
                         lo 1.1.1.1/32
              eth0 .1  /      | eth1 .5     \  eth2 .9
        10.1.1.0/30   /       | 10.1.1.4/30  \   10.1.1.8/30
              eth0 .2        eth0 .6          eth0 .10
            _bazuara-2      _bazuara-3       _bazuara-4      (VTEPs)
            lo 1.1.1.2      lo 1.1.1.3       lo 1.1.1.4
              eth1            eth1             eth1          (br0 = eth1 + vxlan10)
               |               |                |
         host_bazuara-1   host_bazuara-2   host_bazuara-3
          20.1.1.1/24      20.1.1.2/24      20.1.1.3/24
```

## Addressing plan

| Node             | Role        | lo           | eth0          | eth1          | eth2         |
|------------------|-------------|--------------|---------------|---------------|--------------|
| `_bazuara-1`     | RR          | `1.1.1.1/32` | `10.1.1.1/30` | `10.1.1.5/30` | `10.1.1.9/30`|
| `_bazuara-2`     | VTEP        | `1.1.1.2/32` | `10.1.1.2/30` | br0 port      |              |
| `_bazuara-3`     | VTEP        | `1.1.1.3/32` | `10.1.1.6/30` | br0 port      |              |
| `_bazuara-4`     | VTEP        | `1.1.1.4/32` | `10.1.1.10/30`| br0 port      |              |
| `host_bazuara-1` | tenant host |              | `20.1.1.1/24` |               |              |
| `host_bazuara-2` | tenant host |              | `20.1.1.2/24` |               |              |
| `host_bazuara-3` | tenant host |              | `20.1.1.3/24` |               |              |

AS 1 (iBGP only), OSPF area 0, VNI 10, VXLAN UDP port 4789.

## Files

| File                     | What it is                                                                 |
|--------------------------|-----------------------------------------------------------------------------|
| `_bazuara-1`             | RR config (FRR). Applied automatically at boot.                             |
| `_bazuara-2/3/4`         | VTEP config: FRR + `br0`/`vxlan10`. Applied automatically at boot.          |
| `_bazuara-1/2/3_host`    | The only manual step: the host IP.                                          |
| `router_bazuara/`        | Router image: FRR 8.4.1 (zebra, bgpd, ospfd, isisd) + entrypoint.          |
| `host_bazuara/`          | Host image: Alpine + BusyBox + iproute2/tcpdump. Interfaces up, no IP.     |
| `deploy.py`              | Builds the images and creates/starts the topology through the GNS3 API.   |
| `test.py`                | Guided tests, created according to the subject: tells you which nodes to start, checks each phase. |
| `P3.gns3project`         | Portable GNS3 export.                                                       |
| `../Vagrantfile`, `../01_install_docker_and_GNS3.sh` | The lab VM shared by P1, P2 and P3 (Ubuntu 24.04 + Docker + GNS3). |

How the automation works: the router image contains the four `_bazuara-N` files under `/p3/`.
At boot the entrypoint starts FRR, waits for the daemons, runs `/p3/<node name>`
(node name from the `NODE` env var that `deploy.py` sets, or the hostname) and leaves
a shell on the GNS3 console. Each node file writes `/etc/frr/frr.conf`, loads it with
`vtysh -f` and, on the VTEPs, creates `br0` and `vxlan10`.

## Run it

```bash
make vm                      # on the host, from the repo root: lab VM up (first time 15-30 min)
# inside the VM, with the GNS3 GUI open:
cd ~/badass/P3
./deploy.py                  # build images, create project P3, start the routers
./deploy.py --force          # recreate from scratch if P3 already exists
```

Then in GNS3: File > Open project > P3. Routers are started and configure themselves; hosts stay stopped.

Consoles: the GNS3 console of any node gives a shell (`vtysh` for FRR on routers).
From a terminal in the VM: `docker exec -it $(docker ps -qf name=_bazuara-2) vtysh`.

Export for submission: `./deploy.py export` (stops the nodes and writes `P3.gns3project`).
Docker images are not part of a GNS3 export: after importing elsewhere, run `./deploy.py build`.

## Verification

`./test.py` runs all the steps below in order (after `./deploy.py`). At each phase it says
which hosts to start or stop in GNS3, waits for Enter and prints PASS / FAIL per check.
`./test.py --from 5` resumes at a given phase.

Order matters: underlay, then control plane, then data plane.

**1. Underlay (OSPF)**, about 40 s after start:
```
_bazuara-1# show ip ospf neighbor        3 neighbors (1.1.1.2-4) in Full
_bazuara-4# show ip route ospf           1.1.1.1/32, 1.1.1.2/32, 1.1.1.3/32
_bazuara-2 shell: ping -c3 -I 1.1.1.2 1.1.1.4
```

**2. Control plane (iBGP EVPN)**:
```
_bazuara-1# show bgp l2vpn evpn summary  3 neighbors Established
_bazuara-2# show bgp summary             RR 1.1.1.1 Established, L2VPN EVPN section present
_bazuara-2# show evpn vni                VNI 10, 2 remote VTEPs
```

**3. Only type 3**: hosts are stopped after `deploy.py`. If they were running, stop them and
flush the learned MACs on each VTEP (`ip link set eth1 down; ip link set eth1 up`), or wait ~5 min of aging. Then
```
_bazuara-2# show bgp l2vpn evpn          only [3]:[0]:[32]:[1.1.1.x], one per VTEP
```

**4. Type 2 appears with a MAC only**: start `host_bazuara-1` and do not give it an IP.
Its interface comes up and the kernel sends IPv6 neighbor discovery, so `_bazuara-2` learns the MAC.
```
_bazuara-2# show bgp l2vpn evpn          new [2]:[0]:[48]:[<mac>] route
_bazuara-3# show evpn mac vni 10         that MAC, remote, behind 1.1.1.2
```

**5. End to end**: start all hosts and paste each `_bazuara-N_host` file in its console.
```
host_bazuara-1# ping -c3 20.1.1.2
host_bazuara-1# ping -c3 20.1.1.3
_bazuara-2# show bgp l2vpn evpn          one type 2 per host MAC, plus the three type 3
```

**6. Capture**: in GNS3 right click the `_bazuara-1` to `_bazuara-2` link > Start capture,
and ping between hosts. The same capture shows OSPF hellos (IP protocol 89), BGP keepalives
(TCP 179) and VXLAN (UDP 4789, VNI 10) with the ICMP inside.

## Troubleshooting

| Symptom                                   | Look at                                                                   |
|-------------------------------------------|----------------------------------------------------------------------------|
| Router has no config                      | `cat /var/log/p3-node.log`, `echo $NODE`, `ls /p3`                         |
| FRR not running                           | `cat /var/log/frr-start.log`, `ps`                                         |
| OSPF neighbors missing                    | `show interface brief` on both ends: IPs and link up                       |
| BGP stuck in Active / Connect             | Underlay first: can the VTEP ping the RR loopback from its own loopback?  |
| BGP up but no type 3                      | `ip -d link show vxlan10`, `bridge link show`: vxlan10 must be in br0     |
| Type 3 but hosts cannot ping              | Host IPs, `show evpn mac vni 10`, `bridge fdb show dev vxlan10`           |

To re-apply a node config by hand from its shell: `sh /p3/<node name>`.

---

## Theory

### BGP EVPN

- EVPN (RFC 7432, RFC 8365 for VXLAN) is an **address family of MP-BGP** (AFI 25 L2VPN, SAFI 70 EVPN).
  BGP carries MAC addresses, MAC/IP bindings and VTEP membership the same way it carries IPv4 prefixes.
- In P2 the VTEPs learned remote MACs by flooding (static list or multicast): **data plane learning**.
  With EVPN they learn them from BGP: **control plane learning**. Hence `nolearning` on `vxlan10`.
- Gains: no multicast needed in the underlay, less flooding, VTEPs discovered automatically,
  and ARP suppression is possible because the VTEP already knows the MAC/IP pairs.

### Route Reflector

- iBGP does not pass routes learned from one iBGP peer to another one (loop prevention inside the AS),
  so every speaker needs a session with every other: `n(n-1)/2` sessions, unmanageable as the fabric grows.
- A **Route Reflector** may re-advertise routes between its **clients**. Each VTEP keeps one session to the RR.
  Here: 3 sessions instead of 6, and adding a leaf only touches the new leaf and the RR.
- Loop prevention for reflected routes: `ORIGINATOR_ID` and `CLUSTER_LIST` attributes (`bgp cluster-id`).
- The RR is control plane only: it is not a VTEP and tenant traffic never goes through its VXLAN stack.
  In this topology it is also the transit router of the underlay, so the packets cross it as plain IP/UDP.

### VTEP and VNI

- **VTEP**: the device that encapsulates and decapsulates VXLAN. Here `_bazuara-2/3/4`.
  Each one uses its loopback as tunnel source (`local 1.1.1.x`), reachable thanks to OSPF.
- **VNI**: 24 bit segment id in the VXLAN header (around 16M segments). VNI 10 is our single tenant L2 domain.
  VTEPs only exchange traffic for a VNI they both have.

### EVPN route types

| Type | Name                                   | When it appears                                         |
|------|----------------------------------------|---------------------------------------------------------|
| 1    | Ethernet auto-discovery                | Multihoming (not used here)                             |
| **2**| **MAC/IP advertisement**               | A VTEP learns a local MAC on `br0` (later with its IP)  |
| **3**| **Inclusive Multicast Ethernet Tag**   | A VNI comes up on a VTEP: "send me BUM traffic for VNI 10" |
| 4    | Ethernet segment                       | Multihoming (not used here)                             |
| 5    | IP prefix                              | L3 routing between subnets (not used here)              |

Reading `show bgp l2vpn evpn`: `[3]:[0]:[32]:[1.1.1.2]` is the type 3 of VTEP 1.1.1.2.
`[2]:[0]:[48]:[aa:bb:..]` is a MAC; with an IP it becomes `[2]:[0]:[48]:[aa:bb:..]:[32]:[20.1.1.1]`.
The type 3 routes build the flood list of each VTEP (who receives ARP broadcasts);
the type 2 routes fill the FDB of `vxlan10` (which VTEP hides each MAC).

### Life of the fabric

1. OSPF comes up on the `/30` links and spreads the loopbacks `1.1.1.1-4`.
2. Each VTEP opens iBGP to `1.1.1.1` from its loopback (`update-source lo`) and activates `l2vpn evpn`.
3. `advertise-all-vni` sees `vxlan10` in `br0` and sends a type 3 for VNI 10. The RR reflects it:
   every VTEP now knows the other two (`show evpn vni`). Only type 3 exists.
4. A host comes up: its first frame teaches its MAC to the local `br0`, FRR sends a type 2, the RR reflects it.
5. With IPs, ARP and ICMP flow: broadcasts are replicated to the VTEPs learned by type 3, unicast goes
   straight to the VTEP announced in the type 2, always inside VXLAN VNI 10 over the OSPF underlay.
