# DockVIT Architecture

DockVIT runs locally on the professor's private Ubuntu H100 server with **no desktop login screen**, separating the graphical interface (**DockVIT Desktop**) from the privileged background controller (**DockVIT Agent**).

```text
Employee Website (React + Cloudflare Workers + Google OAuth)
        │
        ▼
Supabase (PostgreSQL + RLS + Atomic RPCs)   [Optional for local-only use]
        │  Authenticated via local machine header (DOCKVIT_CONTROLLER_SECRET)
        ▼
DockVIT Desktop (PySide6 GUI, Direct Access) ◄── Protected AF_UNIX Socket (Token + SO_PEERCRED) ──► DockVIT Agent (systemd)
                                                                                                            │
                                                                                                            ▼
                                                                                           Local Docker Engine + Audited Bash Scripts
                                                                                                            │
                                                                                                            ▼
                                                                                             Ubuntu Server + 2× NVIDIA H100 GPUs
```

## Key Design Principles
- **Zero-Login Local Desktop**: Only the professor has OS access to the host machine, so DockVIT launches straight into `MainWindow` and supports both Supabase request approval and Direct Local Container Provisioning.
- **Privilege Separation**: The GUI never invokes Docker or Bash scripts directly. All privileged operations pass through `LocalIpcServer` (`/run/dockvit/agent.sock`) using a strict 11-operation allowlist (`IpcOperation`).
- **Docker as Source of Truth**: Provisioning and lifecycle operations always inspect Docker's actual state rather than trusting script stdout or exit codes.
- **Independent Agent**: `dockvit-agent.service` continues claiming jobs, renewing leases, reconciling Docker state, and scheduling expiry deletions after the GUI closes.

## Code Structure
All importable code lives in the `dockvit` package. Dependencies point one way:

```text
desktop ──┐
          ├──► services ──► core ──► models
agent  ───┘
```

- `desktop` and `agent` never import each other. They share `services`, `core`, and `models`, and talk over the socket at runtime.
- `desktop/statistics.py` derives every count and total shown in the UI, and `desktop/formatting.py` turns values into text. Neither imports Qt, so both are unit tested directly.
- `desktop/theme/tokens.py` is the only place colours are defined. `dark_theme.qss` refers to them as `$TOKEN`; an unknown token fails at startup.
- Every list uses `desktop/widgets/data_table.py`, which handles sorting, paging, status badges, and empty states.

To add a screen, create a module in `desktop/pages/`, add an entry to `PageId` in `desktop/shell/sidebar.py`, and register the page in `desktop/main_window.py`.
