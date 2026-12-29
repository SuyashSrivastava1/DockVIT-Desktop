# Supabase Setup Guide (Headless Local Controller Mode)

Supabase is **optional** — if you leave `SUPABASE_URL` and `SUPABASE_ANON_KEY` empty, DockVIT runs in local Docker-only mode with Direct Local Container Provisioning.

To connect the Employee Website queue to the professor's machine without any desktop login:

1. **Apply SQL Migrations** (in order, via Supabase SQL Editor or `supabase db push`):
   - `supabase/migrations/001_initial_schema.sql`
   - `supabase/migrations/002_rls_policies.sql`
   - `supabase/migrations/003_atomic_rpcs.sql`
2. **Generate and Register a Machine Controller Secret**:
   - On the professor's Ubuntu server, generate a random 64-char hex secret:
     ```bash
     openssl rand -hex 32
     ```
   - Register its SHA-256 hash in Supabase SQL Editor:
     ```sql
     INSERT INTO dockvit_internal.controller_keys (label, secret_hash)
     VALUES ('professor-ubuntu-h100', encode(digest('<YOUR_GENERATED_SECRET>', 'sha256'), 'hex'));
     ```
3. **Configure Desktop & Agent**:
   - Edit `/etc/dockvit/dockvit.env` (owner `root:dockvit`, mode `0640`) and set:
     - `SUPABASE_URL`
     - `SUPABASE_ANON_KEY` (public anon key only — never `service_role`)
     - `DOCKVIT_CONTROLLER_SECRET=<YOUR_GENERATED_SECRET>`
   - Restart the agent with `sudo systemctl restart dockvit-agent.service`, and reopen the desktop.
