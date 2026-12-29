# Ubuntu Installation, Upgrade & Uninstall Guide

## Prerequisites (Ubuntu Server)
- Ubuntu 24.04 amd64 (the package needs Python 3.11 or newer; Ubuntu 22.04 ships 3.10)
- Docker Engine (`docker.io` or `docker-ce`) running with `custom-ubuntu-ssh` image loaded
- NVIDIA Driver + NVIDIA Container Toolkit (`nvidia-smi` working)

## Build & Install `.deb`
```bash
./deployment/build_deb.sh
sudo apt install ./dockvit_1.0.0_amd64.deb
```
Configure `/etc/dockvit/dockvit.env` with your `SUPABASE_URL` and `SUPABASE_ANON_KEY`, then:
```bash
sudo systemctl restart dockvit-agent.service
```

## Give an Administrator Access
The desktop runs as a normal user. Members of the `dockvit` group can read `/etc/dockvit/dockvit.env` and use the agent. On first install, the account that ran `sudo apt install` is added automatically. To add another account:
```bash
sudo usermod -aG dockvit <username>
```
Log out and back in for the change to apply. Members can create and delete containers and read the controller secret, so add only DockVIT administrators.

## Upgrade
```bash
sudo apt install ./dockvit_1.0.0_amd64.deb
```
Upgrades reset the owner and mode of `dockvit.env` to `root:dockvit` and `0640`. Upgrades preserve `/opt/dockvit/data`, `/etc/dockvit/dockvit.env`, and `/opt/dockvit/reference/professor_scripts/`.

## Uninstall
```bash
sudo apt remove dockvit
```
