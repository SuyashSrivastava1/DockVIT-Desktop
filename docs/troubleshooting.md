# Troubleshooting Guide

- **Docker Unavailable**: Ensure `sudo systemctl start docker` is running and `docker ps` succeeds.
- **NVIDIA Monitoring Unavailable**: Verify `nvidia-smi` works on the host. DockVIT never fabricates GPU metrics when `nvidia-smi` is absent.
- **Agent Unreachable**: Check `sudo systemctl status dockvit-agent.service` and `journalctl -u dockvit-agent -n 50`.
- **Supabase Unauthorized / Offline**: Verify `SUPABASE_URL`, `SUPABASE_ANON_KEY`, and `DOCKVIT_CONTROLLER_SECRET` in `/etc/dockvit/dockvit.env`, and confirm the secret's SHA-256 hash is active in `dockvit_internal.controller_keys`. Leave `SUPABASE_URL` empty to operate purely locally without Supabase.
- **Port Conflict / Container Exists**: DockVIT checks both Docker port bindings and host TCP ports before provisioning.
