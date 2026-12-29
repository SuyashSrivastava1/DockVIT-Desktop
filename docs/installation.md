# Ubuntu Installation, Upgrade & Uninstall Guide

## Prerequisites (Ubuntu Server)
- Ubuntu 22.04+ / 24.04 amd64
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

## Upgrade
```bash
sudo apt install ./dockvit_1.0.0_amd64.deb
```
Upgrades preserve `/opt/dockvit/data`, `/etc/dockvit/dockvit.env`, and `/opt/dockvit/reference/professor_scripts/`.

## Uninstall
```bash
sudo apt remove dockvit
```
