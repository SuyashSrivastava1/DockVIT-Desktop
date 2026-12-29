# DockVIT

Production-quality PySide6 desktop application and `systemd` background agent for managing university Docker containers on 2× NVIDIA H100 GPUs.

Runs **directly on the professor's Ubuntu machine with no login screen**:
- Launches straight into the administration dashboard.
- Works standalone for local Docker management, GPU 0/1 monitoring, System monitoring, and Direct Local Container Provisioning.
- Optionally syncs employee container requests from Supabase automatically via a machine-scoped `DOCKVIT_CONTROLLER_SECRET` in `/etc/dockvit/dockvit.env`.

## Quickstart (Local / Demo Mode)
```bash
python -m venv .venv
# Linux: source .venv/bin/activate | Windows: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python main.py          # Direct local mode (no login)
python main.py --demo   # Simulated 2× H100 & mock data
```

## Running Tests
```bash
QT_QPA_PLATFORM=offscreen python -m pytest -v
```

## Verification Status Matrix
- **Verified Locally**: Automated tests for direct no-login startup, security/redaction, validation, Docker service, GPU parsing, provisioning & locking, Agent recovery/expiry, Direct Local Provisioning, and offscreen PySide6 GUI.
- **Awaiting Ubuntu H100 Server Validation**: Live Supabase sync with `DOCKVIT_CONTROLLER_SECRET`, real `nvidia-smi` on 2× H100, real `custom-ubuntu-ssh` container creation, `.deb` installation & `systemd` service startup.
