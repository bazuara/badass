#!/usr/bin/env python3
"""P3 guided tests, created according to the subject.

Run inside the VM after ./deploy.py (routers running, hosts stopped):

    ./test.py              all phases, in order
    ./test.py --from 3     start at phase 3

At each phase it tells you what to start or stop in GNS3, waits for Enter,
runs the checks inside the containers and prints PASS / FAIL.

Phases:
  1. Router configs applied
  2. Underlay: OSPF adjacencies, loopback routes, loopback to loopback ping
  3. Control plane: iBGP EVPN sessions with the RR, VNI 10 with 2 remote VTEPs
  4. Hosts off: only type 3 routes
  5. One host on, no IP: type 2 with its MAC, learned by the other VTEPs
  6. All hosts with IP: ping between every pair, 3 type 2 + 3 type 3
  7. Packet capture (guided): OSPF + VXLAN VNI 10 + ICMP
"""
import argparse
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RR = "_bazuara-1"
VTEPS = {"_bazuara-2": "1.1.1.2", "_bazuara-3": "1.1.1.3", "_bazuara-4": "1.1.1.4"}
HOSTS = {"host_bazuara-1": "_bazuara-2", "host_bazuara-2": "_bazuara-3", "host_bazuara-3": "_bazuara-4"}
LOOPBACKS = ["1.1.1.1", "1.1.1.2", "1.1.1.3", "1.1.1.4"]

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


def vtysh(node, command):
    return sh(node, "vtysh", "-c", command)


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


def evpn_counts(node):
    out = vtysh(node, "show bgp l2vpn evpn")
    # count route lines only ("*> [2]:..." / "*>i[3]:..."), not the legend at the top
    t2 = len(re.findall(r"^\s*\*[^\[\n]*\[2\]:", out, re.M))
    t3 = len(re.findall(r"^\s*\*[^\[\n]*\[3\]:", out, re.M))
    return t2, t3, out


def hosts_running():
    return sorted(n for n in running() if n in HOSTS)


# ---------------------------------------------------------------- phases

def p1_configs():
    phase(1, "router configs applied at boot")
    up = running()
    for node in [RR, *VTEPS]:
        if node not in up:
            check(f"{node} running", False, "Start the routers (./deploy.py) first.")
            continue
        log = sh(node, "cat", "/var/log/p3-node.log")
        errors = [l for l in log.splitlines() if l.startswith("%") or "RTNETLINK" in l or "rror" in l]
        check(f"{node}: config applied without errors", not errors, "\n".join(errors) or log)


def p2_underlay():
    phase(2, "underlay (OSPF)")

    def rr_full():
        out = vtysh(RR, "show ip ospf neighbor")
        return out.count("Full/") == 3, out

    ok, out = wait_for(rr_full, timeout=60)
    check(f"{RR}: 3 OSPF neighbors in Full", ok, out)

    # Full adjacencies come before the SPF result is installed: retry routes and pings too
    for node, lo in VTEPS.items():
        def routes_ok(n=node, own=lo):
            routes = vtysh(n, "show ip route ospf")
            missing = [ip for ip in LOOPBACKS if ip != own and not re.search(rf"O>\* {re.escape(ip)}/32", routes)]
            return not missing, f"missing: {missing}\n{routes}"

        ok, out = wait_for(routes_ok, timeout=60)
        check(f"{node}: OSPF routes to the other loopbacks", ok, out)

    for node, lo in VTEPS.items():
        for dst in LOOPBACKS:
            if dst == lo:
                continue

            def ping_ok(n=node, src=lo, d=dst):
                out = sh(n, "ping", "-c", "2", "-W", "2", "-I", src, d)
                return " 0% packet loss" in out, out

            ok, out = wait_for(ping_ok, timeout=30)
            check(f"{node}: ping {lo} -> {dst}", ok, out)


def p3_bgp():
    phase(3, "control plane (iBGP L2VPN EVPN)")

    def sessions():
        out = vtysh(RR, "show bgp l2vpn evpn summary")
        states = {}
        for line in out.splitlines():
            parts = line.split()
            if parts and parts[0] in VTEPS.values() and len(parts) >= 10:
                states[parts[0]] = parts[9]
        ok = len(states) == 3 and all(s.isdigit() for s in states.values())
        return ok, out

    ok, out = wait_for(sessions, timeout=60)
    check(f"{RR}: 3 EVPN sessions Established", ok, out)

    for node in VTEPS:
        out = vtysh(node, "show evpn vni")
        line = next((l.split() for l in out.splitlines() if l.split()[:1] == ["10"]), [])
        check(f"{node}: VNI 10 with 2 remote VTEPs", len(line) > 5 and line[5] == "2", out)


def p4_type3_only():
    phase(4, "hosts off: only type 3 routes")
    while hosts_running():
        ask(f"Stop ALL hosts in GNS3 (running: {', '.join(hosts_running())}), then press Enter")
    print("  Hosts are stopped. Flushing learned MACs on the VTEPs (eth1 down/up)...")
    for node in VTEPS:
        sh(node, "sh", "-c", "ip link set eth1 down; ip link set eth1 up")

    for node in VTEPS:
        def only3(n=node):
            t2, t3, out = evpn_counts(n)
            return t2 == 0 and t3 == 3, out
        ok, out = wait_for(only3, timeout=30)
        check(f"{node}: 0 type 2, 3 type 3", ok, out)


def p5_one_host():
    phase(5, "one host on, no IP: type 2 appears")
    host, vtep = "host_bazuara-1", HOSTS["host_bazuara-1"]
    while hosts_running() != [host]:
        ask(f"Start ONLY {host} in GNS3 (do not give it an IP), then press Enter")

    ipv4 = sh(host, "ip", "-4", "addr", "show", "eth0")
    check(f"{host}: no IPv4 address", "inet " not in ipv4, ipv4)
    mac = sh(host, "cat", "/sys/class/net/eth0/address").strip()
    print(f"  {host} MAC: {mac}")

    def local_type2():
        out = vtysh(vtep, "show bgp l2vpn evpn")
        return f"[2]:[0]:[48]:[{mac}]" in out, out

    ok, out = wait_for(local_type2, timeout=30)
    check(f"{vtep}: type 2 for {mac} (MAC only)", ok, out)

    for node in VTEPS:
        if node == vtep:
            continue

        def learned(n=node):
            out = vtysh(n, "show evpn mac vni 10")
            line = next((l for l in out.splitlines() if l.startswith(mac)), "")
            return "remote" in line and VTEPS[vtep] in line, out

        ok, out = wait_for(learned, timeout=20)
        check(f"{node}: learned {mac} as remote behind {VTEPS[vtep]}", ok, out)


def host_ip_commands(host):
    n = host.rsplit("-", 1)[1]
    path = os.path.join(HERE, f"_bazuara-{n}_host")
    with open(path) as f:
        return [l.strip() for l in f if l.strip() and not l.lstrip().startswith("#")]


def p6_all_hosts():
    phase(6, "all hosts with IP: end to end")
    while hosts_running() != sorted(HOSTS):
        ask("Start host_bazuara-2 and host_bazuara-3 in GNS3 (all 3 hosts on), then press Enter")

    print("  Each host needs its IP (P3/_bazuara-N_host):")
    for h in HOSTS:
        print(f"    {h}: {'; '.join(host_ip_commands(h))}")
    if ask("Paste them in each host console and press Enter, or type 'a' to apply them now") == "a":
        for h in HOSTS:
            for cmd in host_ip_commands(h):
                sh(h, "sh", "-c", cmd + " 2>/dev/null || true")

    ips = {}
    for h in HOSTS:
        out = sh(h, "ip", "-4", "addr", "show", "eth0")
        m = re.search(r"inet (20\.1\.1\.\d+)/24", out)
        check(f"{h}: has its 20.1.1.0/24 address", bool(m), out)
        if m:
            ips[h] = m.group(1)

    for src in HOSTS:
        for dst, ip in ips.items():
            if src == dst or src not in ips:
                continue
            out = sh(src, "ping", "-c", "3", "-W", "2", ip)
            ttl = re.search(r"ttl=(\d+)", out)
            check(f"{src} -> {dst} ({ip}): 0% loss, ttl 64 (same L2 segment)",
                  " 0% packet loss" in out and ttl is not None and ttl.group(1) == "64", out)

    for node in VTEPS:
        def full(n=node):
            t2, t3, out = evpn_counts(n)
            return t2 == 3 and t3 == 3, out
        ok, out = wait_for(full, timeout=30)
        check(f"{node}: 3 type 2 + 3 type 3", ok, out)


def p7_capture():
    phase(7, "packet capture (guided)")
    print("  In GNS3: right click the link _bazuara-1 <-> _bazuara-2 > Start capture.")
    print("  Wireshark filter:  ospf || vxlan")
    ask("Press Enter when Wireshark is capturing; a 10 s ping host_bazuara-1 -> host_bazuara-2 will run")
    dst = re.search(r"inet (20\.1\.1\.\d+)", sh("host_bazuara-2", "ip", "-4", "addr", "show", "eth0"))
    if not dst:
        check("host_bazuara-2 has an IP for the capture ping", False, "Run phase 6 first.")
        return
    out = sh("host_bazuara-1", "ping", "-c", "10", dst.group(1))
    check("ping during the capture", " 0% packet loss" in out, out)
    print("  In Wireshark you should see:")
    print("    - OSPF Hello between 10.1.1.1 and 10.1.1.2")
    print("    - UDP 4789 between 1.1.1.2 and 1.1.1.3 decoded as VXLAN, VNI 10")
    print("    - inside it: Ethernet of the hosts, IP 20.1.1.1 <-> 20.1.1.2, ICMP echo request/reply")
    answer = ask("Do you see OSPF, VXLAN with VNI 10 and ICMP inside? [y/n]")
    check("capture shows OSPF + VXLAN (VNI 10) + ICMP", answer in ("y", "yes", "s", "si"))


PHASES = [p1_configs, p2_underlay, p3_bgp, p4_type3_only, p5_one_host, p6_all_hosts, p7_capture]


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
