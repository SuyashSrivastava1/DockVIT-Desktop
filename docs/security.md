# DockVIT Security Policy & Threat Model

## 1. Local Machine Access Model (No Desktop Login)
DockVIT Desktop is installed exclusively on the professor's private Ubuntu machine. OS user login protects physical/SSH access to the machine, so DockVIT opens directly without a second interactive login prompt.

## 2. Docker Root-Equivalence
Access to `/var/run/docker.sock` is effectively root-equivalent. DockVIT isolates privileged Docker operations inside `dockvit-agent.service`:
- The GUI communicates only over `/run/dockvit/agent.sock` (`0660`) with `SO_PEERCRED` account checks and constant-time `hmac.compare_digest` token verification (`/run/dockvit/ipc.token`, `0640`).
- The agent accepts root, its own account, and members of the `dockvit` group. It looks up membership on every connection, so removing a user takes effect at once.
- Members of `dockvit` can manage every container through the agent and read the controller secret. Treat membership as administrator access. Members do not need the `docker` group.
- Only 11 predefined `IpcOperation` values are accepted; arbitrary commands from Supabase or IPC are strictly rejected.

## 3. Supabase Controller Authorization (Without `service_role`)
- **Never** configure a `service_role` key in DockVIT Desktop or Agent. `DockVITSettings` actively decodes the JWT payload and raises a `ValueError` if `"role": "service_role"` is detected.
- Instead, when syncing with Supabase, the local server sends `x-dockvit-controller-secret` (stored in `/etc/dockvit/dockvit.env`, owner `root:dockvit`, mode `0640`), which PostgreSQL verifies by SHA-256 hash against the private `dockvit_internal.controller_keys` table inside `public.is_authorized_controller()`.
- Employees on the public React/Cloudflare website never possess this secret, so RLS continues to block employees from approving requests or viewing admin tables.
- `SecretRedactingFilter` redacts JWTs, Bearer tokens, `controller_secret`, and `x-dockvit-controller-secret` from all logs.

## 4. Infrastructure Risks Preserved Pending Professor Policy Decision
- **Shared Volume (`user1_volume:/data`)**: All containers currently mount `user1_volume:/data`. DockVIT preserves this behaviour and never automatically deletes volumes on container expiry or deletion (`v=False`).
- **Default Root SSH Password**: The `custom-ubuntu-ssh` image currently provides root access with a configured default password. For production hardening, migrate to per-employee SSH public keys and per-employee volumes once approved by the professor.
