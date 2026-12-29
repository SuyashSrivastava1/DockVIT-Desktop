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

`python -m dockvit` is equivalent to `python main.py`. The background agent runs with `python -m dockvit.agent`.

## Project Layout
```text
main.py              Launcher for the desktop app
dockvit/
  core/              Settings, credentials, validation, locking, logging, expiry rules
  models/            Pydantic models shared by the desktop and the agent
  services/          Docker, GPU, system, Supabase, provisioning, and agent clients
  agent/             Background agent run by systemd
  desktop/           PySide6 application
    pages/           One module per screen
    shell/           Sidebar and top bar
    widgets/         Reusable cards, tables, charts, and dialogs
    theme/           Colour tokens and stylesheet
    workers/         Background tasks that keep the window responsive
    resources/       Icons
scripts/             Provisioning scripts run by the agent
reference/           The professor's original scripts, kept unmodified
supabase/            Database migrations
deployment/          .deb packaging and systemd unit
docs/                Architecture, installation, security, and troubleshooting
tests/               unit/ (no window needed) and ui/ (runs offscreen)
```
See [docs/architecture.md](docs/architecture.md) for how the parts fit together.

## Running Tests
```bash
python -m pytest            # everything
python -m pytest tests/unit # without the UI tests
```

## Verification Status Matrix
- **Verified Locally**: Automated tests for direct no-login startup, security/redaction, validation, Docker service, GPU parsing, provisioning & locking, Agent recovery/expiry, Direct Local Provisioning, and offscreen PySide6 GUI.
- **Verified in an Ubuntu 24.04 Container**: `.deb` build, installation, and removal; `systemd` service startup; desktop launch on X11; and `dockvit` group access, with a simulated Docker API.
- **Awaiting Ubuntu H100 Server Validation**: Live Supabase sync with `DOCKVIT_CONTROLLER_SECRET`, real `nvidia-smi` on 2× H100, and real `custom-ubuntu-ssh` container creation.
