-- DockVIT Initial PostgreSQL Schema
-- Do NOT apply automatically to production; review and run via Supabase SQL Editor or CLI.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Private internal schema (not exposed via PostgREST) for local controller machine keys
CREATE SCHEMA IF NOT EXISTS dockvit_internal;

CREATE TABLE IF NOT EXISTS dockvit_internal.controller_keys (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    label TEXT NOT NULL,
    secret_hash TEXT NOT NULL UNIQUE,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

REVOKE ALL ON SCHEMA dockvit_internal FROM PUBLIC, anon, authenticated;
REVOKE ALL ON ALL TABLES IN SCHEMA dockvit_internal FROM PUBLIC, anon, authenticated;

-- 1. Profiles
CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    employee_id TEXT UNIQUE,
    full_name TEXT NOT NULL DEFAULT '',
    institutional_email TEXT NOT NULL UNIQUE,
    mobile_number TEXT DEFAULT '',
    department TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. User Roles
CREATE TABLE IF NOT EXISTS public.user_roles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('employee', 'admin', 'super_admin')),
    granted_by UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, role)
);

-- 3. Container Requests (all 12 employee-submitted fields + review metadata)
CREATE TABLE IF NOT EXISTS public.container_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    requester_user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    employee_id TEXT NOT NULL CHECK (employee_id ~ '^[0-9]+$'),
    full_name TEXT NOT NULL,
    mobile_number TEXT NOT NULL,
    institutional_email TEXT NOT NULL,
    purpose_of_usage TEXT NOT NULL,
    expected_outcome TEXT NOT NULL,
    storage_required TEXT NOT NULL,
    ram_required TEXT NOT NULL,
    gpu_performance_required TEXT NOT NULL,
    python_packages TEXT NOT NULL DEFAULT '',
    start_date DATE NOT NULL,
    end_date DATE NOT NULL CHECK (end_date >= start_date),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected', 'cancelled')),
    admin_notes TEXT DEFAULT '',
    reviewed_by UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    reviewed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_container_requests_status ON public.container_requests(status);
CREATE INDEX IF NOT EXISTS idx_container_requests_employee_id ON public.container_requests(employee_id);
CREATE INDEX IF NOT EXISTS idx_container_requests_requester ON public.container_requests(requester_user_id);

-- 4. Resource Allocations
CREATE TABLE IF NOT EXISTS public.resource_allocations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id UUID NOT NULL UNIQUE REFERENCES public.container_requests(id) ON DELETE CASCADE,
    employee_id TEXT NOT NULL CHECK (employee_id ~ '^[0-9]+$'),
    cpu_cores INTEGER NOT NULL CHECK (cpu_cores > 0),
    ram_limit TEXT NOT NULL CHECK (ram_limit ~ '^[1-9][0-9]*[gm]$'),
    shm_size TEXT NOT NULL CHECK (shm_size ~ '^[1-9][0-9]*[gm]$'),
    gpu_id TEXT NOT NULL CHECK (gpu_id IN ('0', '1')),
    allocated_by UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    allocated_by_label TEXT NOT NULL DEFAULT 'local-controller',
    allocated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. Controller Devices
CREATE TABLE IF NOT EXISTS public.controller_devices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_identifier TEXT NOT NULL UNIQUE,
    hostname TEXT NOT NULL,
    agent_version TEXT NOT NULL DEFAULT '1.0.0',
    docker_connected BOOLEAN NOT NULL DEFAULT FALSE,
    system_metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    gpu_metrics JSONB NOT NULL DEFAULT '[]'::jsonb,
    last_heartbeat TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. Provisioning Jobs
CREATE TABLE IF NOT EXISTS public.provisioning_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id UUID REFERENCES public.container_requests(id) ON DELETE SET NULL,
    allocation_id UUID REFERENCES public.resource_allocations(id) ON DELETE SET NULL,
    container_name TEXT NOT NULL,
    job_type TEXT NOT NULL CHECK (job_type IN ('CREATE', 'START', 'STOP', 'RESTART', 'DELETE')),
    status TEXT NOT NULL DEFAULT 'QUEUED' CHECK (status IN ('QUEUED', 'CLAIMED', 'RUNNING', 'SUCCEEDED', 'FAILED', 'CANCELLED')),
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    idempotency_key TEXT NOT NULL UNIQUE,
    claimed_by TEXT,
    lease_expires_at TIMESTAMPTZ,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    result JSONB NOT NULL DEFAULT '{}'::jsonb,
    outcome_state TEXT DEFAULT 'CONFIRMED' CHECK (outcome_state IN ('CONFIRMED', 'UNKNOWN', 'SYNC_FAILED')),
    error_message TEXT,
    created_by UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_provisioning_jobs_status ON public.provisioning_jobs(status, created_at);
CREATE INDEX IF NOT EXISTS idx_provisioning_jobs_lease ON public.provisioning_jobs(status, lease_expires_at);

-- 7. Containers
CREATE TABLE IF NOT EXISTS public.containers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    docker_id TEXT UNIQUE,
    container_name TEXT NOT NULL UNIQUE,
    request_id UUID REFERENCES public.container_requests(id) ON DELETE SET NULL,
    allocation_id UUID REFERENCES public.resource_allocations(id) ON DELETE SET NULL,
    owner_user_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    employee_id TEXT NOT NULL,
    image TEXT NOT NULL DEFAULT 'custom-ubuntu-ssh',
    status TEXT NOT NULL DEFAULT 'created',
    cpu_cores INTEGER,
    ram_limit TEXT,
    shm_size TEXT,
    gpu_id TEXT,
    ssh_port INTEGER NOT NULL,
    volume_mount TEXT NOT NULL DEFAULT 'user1_volume:/data',
    end_date DATE,
    docker_created_at TIMESTAMPTZ,
    last_synced_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_containers_owner ON public.containers(owner_user_id);
CREATE INDEX IF NOT EXISTS idx_containers_end_date ON public.containers(end_date);

-- 8. Activity Logs
CREATE TABLE IF NOT EXISTS public.activity_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_user_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    actor_email TEXT,
    actor_role TEXT,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT,
    severity TEXT NOT NULL DEFAULT 'info' CHECK (severity IN ('info', 'warning', 'error')),
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_activity_logs_created_at ON public.activity_logs(created_at DESC);

-- 9. Container Events
CREATE TABLE IF NOT EXISTS public.container_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    container_id UUID REFERENCES public.containers(id) ON DELETE CASCADE,
    container_name TEXT NOT NULL,
    event_type TEXT NOT NULL,
    job_id UUID REFERENCES public.provisioning_jobs(id) ON DELETE SET NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Updated-at trigger helper
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOR tbl IN SELECT unnest(ARRAY['profiles', 'container_requests', 'resource_allocations', 'provisioning_jobs', 'containers'])
    LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_%I_updated_at ON public.%I;', tbl, tbl);
        EXECUTE format('CREATE TRIGGER trg_%I_updated_at BEFORE UPDATE ON public.%I FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();', tbl, tbl);
    END LOOP;
END;
$$;

-- Enable Supabase Realtime on key operational tables
ALTER PUBLICATION supabase_realtime ADD TABLE public.container_requests;
ALTER PUBLICATION supabase_realtime ADD TABLE public.provisioning_jobs;
ALTER PUBLICATION supabase_realtime ADD TABLE public.containers;
ALTER PUBLICATION supabase_realtime ADD TABLE public.activity_logs;
