# B.A.D.A.S.S
## Bgp At Doors of Autonomous Systems is Simple

## Lab VM

One Vagrant VM (Ubuntu 24.04 + Docker + GNS3) runs the three parts. The whole repo is
mounted inside it at `/home/vagrant/badass`, so `P1/`, `P2/` and `P3/` are all available.

```bash
make             # check prerequisites, then create and provision the VM (first time 15-30 min), or boot it
make vm          # same as make
make ssh         # shell in the VM
make provision   # re-run the provisioning
make halt        # power off
make status      # VM state
make destroy     # delete the VM
```

Requirements on the host: Vagrant and VirtualBox (`make check`).
Each part builds its own Docker images inside the VM (`./deploy.py build` in P2 and P3,
`docker compose build` in P1); their names do not collide, so all three coexist.
