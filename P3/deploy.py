#!/usr/bin/env python3
"""P3 automation: build the images and create/start the topology in GNS3.

Run inside the VM, with the GNS3 GUI open (it starts the local server):

    ./deploy.py            build images, create project P3, add nodes + links, start routers
    ./deploy.py --force    same, deleting an existing P3 project first
    ./deploy.py build      only build the Docker images
    ./deploy.py export     stop the nodes and export P3.gns3project next to this script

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
PROJECT = "P3"
ROUTER = "router_bazuara:latest"
HOST = "host_bazuara:latest"
ROUTER_SYMBOL = ":/symbols/classic/router.svg"
HOST_SYMBOL = ":/symbols/classic/computer.svg"

# name, image, adapters, x, y
NODES = [
    ("_bazuara-1", ROUTER, 3, 0, -250),
    ("_bazuara-2", ROUTER, 2, -300, 0),
    ("_bazuara-3", ROUTER, 2, 0, 0),
    ("_bazuara-4", ROUTER, 2, 300, 0),
    ("host_bazuara-1", HOST, 1, -300, 250),
    ("host_bazuara-2", HOST, 1, 0, 250),
    ("host_bazuara-3", HOST, 1, 300, 250),
]

# (node, adapter) <-> (node, adapter)
LINKS = [
    ("_bazuara-1", 0, "_bazuara-2", 0),
    ("_bazuara-1", 1, "_bazuara-3", 0),
    ("_bazuara-1", 2, "_bazuara-4", 0),
    ("_bazuara-2", 1, "host_bazuara-1", 0),
    ("_bazuara-3", 1, "host_bazuara-2", 0),
    ("_bazuara-4", 1, "host_bazuara-3", 0),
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
        props = {"image": image, "adapters": adapters, "console_type": "telnet"}
        if image == ROUTER:
            props["environment"] = f"NODE={name}"
        node = api("POST", f"/projects/{pid}/nodes", {
            "name": name,
            "node_type": "docker",
            "compute_id": "local",
            "x": x,
            "y": y,
            "symbol": ROUTER_SYMBOL if image == ROUTER else HOST_SYMBOL,
            "properties": props,
        })
        ids[name] = node["node_id"]
        print(f"  node {name}")

    for a, pa, b, pb in LINKS:
        api("POST", f"/projects/{pid}/links", {"nodes": [
            {"node_id": ids[a], "adapter_number": pa, "port_number": 0},
            {"node_id": ids[b], "adapter_number": pb, "port_number": 0},
        ]})
        print(f"  link {a} eth{pa} <-> {b} eth{pb}")

    # Hosts stay stopped: the subject verification starts with "only type 3 routes"
    print("==> Starting routers (hosts stay stopped)")
    for name, image, *_ in NODES:
        if image == ROUTER:
            api("POST", f"/projects/{pid}/nodes/{ids[name]}/start")
            print(f"  started {name}")
    print(f"==> Done. In the GUI: File > Open project > {PROJECT}")
    print("    Routers configure themselves (OSPF ~40 s, then BGP). Start hosts from the GUI.")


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
    ap.add_argument("--force", action="store_true", help="delete an existing P3 project first")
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
