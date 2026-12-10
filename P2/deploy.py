#!/usr/bin/env python3
"""P2 automation: build the images and create/start the topology in GNS3.

Run inside the VM, with the GNS3 GUI open (it starts the local server):

    ./deploy.py            build images, create project P2, add nodes + links, start all
    ./deploy.py --force    same, deleting an existing P2 project first
    ./deploy.py build      only build the Docker images
    ./deploy.py export     stop the nodes and export P2.gns3project next to this script

Server URL and credentials are read from the GNS3 config
(~/.config/GNS3/*/gns3_server.conf). Override with GNS3_URL, GNS3_USER, GNS3_PASSWORD.
"""
import argparse
import base64
import configparser
import glob
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = "P2"
ROUTER = "router_rcabezas:latest"
HOST = "host_rcabezas:latest"
ROUTER_SYMBOL = ":/symbols/classic/router.svg"
HOST_SYMBOL = ":/symbols/classic/computer.svg"
SWITCH = "ethernet_switch"

# name, image (or SWITCH), adapters, x, y
NODES = [
    ("Switch_rcabezas", SWITCH, 0, 0, -200),
    ("router_rcabezas-1", ROUTER, 2, -250, 0),
    ("router_rcabezas-2", ROUTER, 2, 250, 0),
    ("host_rcabezas-1", HOST, 1, -250, 200),
    ("host_rcabezas-2", HOST, 1, 250, 200),
]

# (node, adapter, port) <-> (node, adapter, port); switch ports are adapter 0, port N
LINKS = [
    ("router_rcabezas-1", 0, 0, "Switch_rcabezas", 0, 0),
    ("router_rcabezas-2", 0, 0, "Switch_rcabezas", 0, 1),
    ("router_rcabezas-1", 1, 0, "host_rcabezas-1", 0, 0),
    ("router_rcabezas-2", 1, 0, "host_rcabezas-2", 0, 0),
]


def die(msg):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def server_settings():
    url = os.environ.get("GNS3_URL")
    user = os.environ.get("GNS3_USER")
    password = os.environ.get("GNS3_PASSWORD")
    confs = sorted(glob.glob(os.path.expanduser("~/.config/GNS3/*/gns3_server.conf")))
    if confs:
        cp = configparser.ConfigParser()
        cp.read(confs[-1])
        s = cp["Server"] if cp.has_section("Server") else {}
        if not url:
            host = s.get("host", "127.0.0.1")
            if host in ("0.0.0.0", "localhost"):
                host = "127.0.0.1"
            url = f"http://{host}:{s.get('port', '3080')}"
        if s.get("auth", "False").lower() == "true":
            user = user or s.get("user")
            password = password or s.get("password")
    return url or "http://127.0.0.1:3080", user, password


URL, USER, PASSWORD = server_settings()


def api(method, path, body=None, raw=False, timeout=300):
    req = urllib.request.Request(URL + "/v2" + path, method=method)
    if body is not None:
        req.data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    if USER:
        token = base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()
        req.add_header("Authorization", f"Basic {token}")
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        die(f"{method} {path}: HTTP {e.code} {e.read().decode(errors='replace')[:500]}")
    except urllib.error.URLError as e:
        die(f"cannot reach the GNS3 server at {URL} ({e.reason}). Open the GNS3 GUI first.")
    if raw:
        return resp
    data = resp.read()
    return json.loads(data) if data else None


def build():
    print("==> Building images (docker compose build)")
    subprocess.run(["docker", "compose", "build"], cwd=HERE, check=True)


def find_project():
    for p in api("GET", "/projects"):
        if p["name"] == PROJECT:
            return p
    return None


def create(force):
    print(f"==> GNS3 server {URL} (version {api('GET', '/version')['version']})")
    old = find_project()
    if old:
        if not force:
            die(f"project {PROJECT} already exists. Use --force to delete and recreate it.")
        print(f"==> Deleting existing project {PROJECT}")
        api("DELETE", f"/projects/{old['project_id']}")

    pid = api("POST", "/projects", {"name": PROJECT})["project_id"]
    print(f"==> Project {PROJECT} created ({pid})")

    ids = {}
    for name, image, adapters, x, y in NODES:
        if image == SWITCH:
            body = {"node_type": SWITCH}
        else:
            props = {"image": image, "adapters": adapters, "console_type": "telnet"}
            if image == ROUTER:
                props["environment"] = f"NODE={name}"  # boots in static mode (MODE=s)
            body = {"node_type": "docker", "properties": props,
                    "symbol": ROUTER_SYMBOL if image == ROUTER else HOST_SYMBOL}
        node = api("POST", f"/projects/{pid}/nodes", {
            "name": name, "compute_id": "local", "x": x, "y": y, **body})
        ids[name] = node["node_id"]
        print(f"  node {name}")

    for a, pa, qa, b, pb, qb in LINKS:
        api("POST", f"/projects/{pid}/links", {"nodes": [
            {"node_id": ids[a], "adapter_number": pa, "port_number": qa},
            {"node_id": ids[b], "adapter_number": pb, "port_number": qb},
        ]})
        print(f"  link {a} {pa}/{qa} <-> {b} {pb}/{qb}")

    print("==> Starting all nodes")
    api("POST", f"/projects/{pid}/nodes/start")
    print(f"==> Done. In the GUI: File > Open project > {PROJECT}")
    print("    Routers boot in static mode. Host IPs: paste _rcabezas-N_host (or ./test.py applies them).")


def export():
    p = find_project()
    if not p:
        die(f"project {PROJECT} not found")
    pid = p["project_id"]
    if p["status"] != "opened":
        api("POST", f"/projects/{pid}/open")
    print("==> Stopping nodes")
    api("POST", f"/projects/{pid}/nodes/stop")
    out = os.path.join(HERE, f"{PROJECT}.gns3project")
    print(f"==> Exporting to {out}")
    resp = api("GET", f"/projects/{pid}/export?include_images=yes&include_snapshots=no"
               "&reset_mac_addresses=no&compression=zip", raw=True, timeout=1800)
    with open(out, "wb") as f:
        while chunk := resp.read(1 << 20):
            f.write(chunk)
    print("==> Done (Docker images are not inside the export: run ./deploy.py build after importing)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", nargs="?", default="all", choices=["all", "build", "export"])
    ap.add_argument("--force", action="store_true", help="delete an existing P2 project first")
    args = ap.parse_args()
    if args.action == "build":
        build()
    elif args.action == "export":
        export()
    else:
        build()
        create(args.force)


if __name__ == "__main__":
    main()
