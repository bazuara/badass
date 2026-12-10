#!/usr/bin/env python3
"""P2 guided tests, created according to the subject.

Run inside the VM after ./deploy.py (all nodes running, routers in static mode):

    ./test.py              all phases, in order
    ./test.py --from 5     start at phase 5

At each phase it tells you what to do in GNS3, waits for Enter,
runs the checks inside the containers and prints PASS / FAIL.

Phases:
  1. Router configs applied at boot (static mode)
  2. Underlay: eth0 addresses, router to router ping
  3. Static VXLAN: vxlan10 (id 10, dstport 4789, remote), br0 ports, flood entry
  4. Hosts: IPs, ping across the VXLAN (ttl 64), remote MACs learned in the FDB
  5. Packet capture, static mode (guided): VXLAN VNI 10 + ICMP
  6. Switch to multicast: vxlan10 with group 239.1.1.1, group joined on eth0
  7. Hosts again in multicast mode: ping, remote MACs learned behind the other VTEP
  8. Packet capture, multicast mode (guided): ARP to 239.1.1.1, then unicast ICMP
"""
import argparse
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROUTERS = {"router_rcabezas-1": "10.1.1.1", "router_rcabezas-2": "10.1.1.2"}
HOSTS = {"host_rcabezas-1": "router_rcabezas-1", "host_rcabezas-2": "router_rcabezas-2"}
GROUP = "239.1.1.1"

USE_COLOR = sys.stdout.isatty()
GREEN, RED, YELLOW, BOLD, RESET = (
    ("\033[32m", "\033[31m", "\033[33m", "\033[1m", "\033[0m") if USE_COLOR else ("",) * 5
)
results = []


# ---------------------------------------------------------------- helpers

def running():
    """GNS3 node name -> container name, for running containers."""
    out = subprocess.run(["docker", "ps", "--format", "{{.Names}}"],
                         capture_output=True, text=True, check=True).stdout
    nodes = {}
    for name in out.split():
        m = re.match(r"^GNS3\.(.+)\.[0-9a-f-]{36}$", name)
        if m:
            nodes[m.group(1)] = name
    return nodes


def sh(node, *cmd):
    c = running().get(node)
    if not c:
        return f"<{node} is not running>"
    r = subprocess.run(["docker", "exec", c, *cmd], capture_output=True, text=True)
    return r.stdout + r.stderr


def check(name, ok, detail=""):
    results.append((name, ok))
    tag = f"{GREEN}PASS{RESET}" if ok else f"{RED}FAIL{RESET}"
    print(f"  [{tag}] {name}")
    if not ok and detail:
        print("\n".join("         | " + line for line in detail.strip().splitlines()[-25:]))


def wait_for(fn, timeout=30, step=2):
    """Retry fn() until it returns a truthy first element or timeout."""
    end = time.time() + timeout
    while True:
        res = fn()
        if res[0] or time.time() >= end:
            return res
        time.sleep(step)


def phase(n, title):
    print(f"\n{BOLD}=== Phase {n}: {title} ==={RESET}")


def ask(msg):
    try:
        return input(f"{YELLOW}>>> {msg}{RESET} ").strip().lower()
    except EOFError:
        raise KeyboardInterrupt  # no more input: stop and print the summary


def peer(router):
    return next(ip for r, ip in ROUTERS.items() if r != router)


def num(node):
    return node.rsplit("-", 1)[1]


def node_commands(path):
    with open(os.path.join(HERE, path)) as f:
        return [l.strip() for l in f if l.strip() and not l.lstrip().startswith("#")]


def apply_script(node, path):
    """Runs a P2 config file in the node, as if pasted in its console."""
    return sh(node, "sh", "-c", "\n".join(node_commands(path)))


def wait_running(nodes, what):
    while missing := [n for n in nodes if n not in running()]:
        ask(f"Start {what} in GNS3 (not running: {', '.join(missing)}), then press Enter")


def check_vxlan(mode):
    for r in ROUTERS:
        out = sh(r, "ip", "-d", "link", "show", "vxlan10")
        want = f"remote {peer(r)}" if mode == "s" else f"group {GROUP}"
        ok = "vxlan id 10 " in out and "dstport 4789" in out and want in out and "master br0" in out
        check(f"{r}: vxlan10 id 10, dstport 4789, {want}, in br0", ok, out)

        out = sh(r, "bridge", "link", "show")
        ports = {m.group(1) for m in re.finditer(r"^\d+: (\S+?)(?:@\S+)?: .*master br0", out, re.M)}
        check(f"{r}: br0 ports are eth1 + vxlan10", ports == {"eth1", "vxlan10"}, out)

        out = sh(r, "bridge", "fdb", "show", "dev", "vxlan10")
        dst = peer(r) if mode == "s" else GROUP
        check(f"{r}: flood entry 00:00:00:00:00:00 dst {dst}",
              re.search(rf"^00:00:00:00:00:00 dst {re.escape(dst)} ", out, re.M) is not None, out)


def host_traffic(mode):
    wait_running(HOSTS, "both hosts")
    ips = {}
    for h in HOSTS:
        out = sh(h, "ip", "-4", "addr", "show", "eth0")
        if "30.1.1." not in out and mode == "s":
            print(f"  {h} needs its IP: {'; '.join(node_commands(f'_rcabezas-{num(h)}_host'))}")
            if ask("Paste it in the host console and press Enter, or type 'a' to apply it now") == "a":
                apply_script(h, f"_rcabezas-{num(h)}_host")
            out = sh(h, "ip", "-4", "addr", "show", "eth0")
        m = re.search(r"inet (30\.1\.1\.\d+)/24", out)
        check(f"{h}: has its 30.1.1.0/24 address", bool(m), out)
        if m:
            ips[h] = m.group(1)

    # ARP from scratch, so the first request has to be flooded through the tunnel
    for h in HOSTS:
        sh(h, "ip", "neigh", "flush", "dev", "eth0")
    for src in HOSTS:
        for dst, ip in ips.items():
            if src == dst or src not in ips:
                continue

            def ping_ok(s=src, d=ip):
                out = sh(s, "ping", "-c", "3", "-W", "2", d)
                ttl = re.search(r"ttl=(\d+)", out)
                return " 0% packet loss" in out and ttl is not None and ttl.group(1) == "64", out

            ok, out = wait_for(ping_ok, timeout=20)
            check(f"{src} -> {dst} ({ip}): 0% loss, ttl 64 (same L2 segment)", ok, out)

    macs = {h: sh(h, "cat", "/sys/class/net/eth0/address").strip() for h in HOSTS}
    for r in ROUTERS:
        far = next(h for h, owner in HOSTS.items() if owner != r)
        out = sh(r, "bridge", "fdb", "show", "dev", "vxlan10")
        check(f"{r}: learned {far} MAC {macs[far]} behind {peer(r)}",
              re.search(rf"^{re.escape(macs[far])} .*dst {re.escape(peer(r))}\b", out, re.M) is not None, out)


def capture(mode):
    print("  In GNS3: right click the link router_rcabezas-1 <-> Switch_rcabezas > Start capture.")
    print("  Wireshark filter:  vxlan")
    ask("Press Enter when Wireshark is capturing; ARP caches are flushed and a 5 s ping "
        "host_rcabezas-1 -> host_rcabezas-2 will run")
    for h in HOSTS:
        sh(h, "ip", "neigh", "flush", "dev", "eth0")
    out = sh("host_rcabezas-1", "ping", "-c", "5", "30.1.1.2")
    check(f"ping during the capture ({'static' if mode == 's' else 'multicast'})", " 0% packet loss" in out, out)
    print("  In Wireshark you should see:")
    print("    - UDP 4789 decoded as VXLAN, VNI 10")
    print("    - inside it: Ethernet of the hosts, ARP, then IP 30.1.1.1 <-> 30.1.1.2 ICMP echo request/reply")
    if mode == "s":
        print("    - every packet between 10.1.1.1 and 10.1.1.2 (unicast, even the ARP request)")
        question, name = "Do you see VXLAN with VNI 10 and ICMP inside, unicast 10.1.1.1 <-> 10.1.1.2? [y/n]", \
            "static capture shows VXLAN (VNI 10) + ICMP between 10.1.1.1 and 10.1.1.2"
    else:
        print(f"    - the ARP request (broadcast) sent to {GROUP}, the rest unicast 10.1.1.1 <-> 10.1.1.2")
        question, name = f"Do you see the ARP request to {GROUP} and then VXLAN VNI 10 with ICMP? [y/n]", \
            f"multicast capture shows ARP to {GROUP} + VXLAN (VNI 10) + ICMP"
    answer = ask(question)
    check(name, answer in ("y", "yes", "s", "si"))


# ---------------------------------------------------------------- phases

def p1_configs():
    phase(1, "router configs applied at boot (static mode)")
    wait_running(ROUTERS, "both routers")
    for r in ROUTERS:
        log = sh(r, "cat", "/var/log/p2-node.log")
        check(f"{r}: config applied without errors", log.strip().endswith("exit 0"), log)


def p2_underlay():
    phase(2, "underlay")
    for r, ip in ROUTERS.items():
        out = sh(r, "ip", "-4", "addr", "show", "eth0")
        check(f"{r}: eth0 has {ip}/24", f"inet {ip}/24" in out, out)
    for r in ROUTERS:
        def ping_ok(n=r):
            out = sh(n, "ping", "-c", "2", "-W", "2", peer(n))
            return " 0% packet loss" in out, out
        ok, out = wait_for(ping_ok, timeout=30)
        check(f"{r}: ping {peer(r)}", ok, out)


def p3_static():
    phase(3, "static VXLAN")
    check_vxlan("s")


def p4_static_hosts():
    phase(4, "hosts across the static VXLAN")
    host_traffic("s")


def p5_static_capture():
    phase(5, "packet capture, static mode (guided)")
    capture("s")


def p6_multicast():
    phase(6, "switch to multicast mode")
    for r in ROUTERS:
        print(f"    {r}: sh /p2/_rcabezas-{num(r)}_g")
    if ask("Run it in each router console and press Enter, or type 'a' to apply them now") == "a":
        for r in ROUTERS:
            sh(r, "sh", f"/p2/_rcabezas-{num(r)}_g")
    check_vxlan("g")
    for r in ROUTERS:
        out = sh(r, "ip", "maddr", "show", "dev", "eth0")
        check(f"{r}: eth0 joined {GROUP}", f"inet  {GROUP}" in out or f"inet {GROUP}" in out, out)


def p7_multicast_hosts():
    phase(7, "hosts across the multicast VXLAN")
    host_traffic("g")


def p8_multicast_capture():
    phase(8, "packet capture, multicast mode (guided)")
    capture("g")


PHASES = [p1_configs, p2_underlay, p3_static, p4_static_hosts, p5_static_capture,
          p6_multicast, p7_multicast_hosts, p8_multicast_capture]

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="start", type=int, default=1, choices=range(1, len(PHASES) + 1),
                    help="first phase to run")
    args = ap.parse_args()
    try:
        for fn in PHASES[args.start - 1:]:
            fn()
    except KeyboardInterrupt:
        print("\nInterrupted.")

    passed = sum(ok for _, ok in results)
    print(f"\n{BOLD}Summary: {passed}/{len(results)} checks passed{RESET}")
    for name, ok in results:
        if not ok:
            print(f"  {RED}FAIL{RESET} {name}")
    sys.exit(0 if results and passed == len(results) else 1)


if __name__ == "__main__":
    main()
