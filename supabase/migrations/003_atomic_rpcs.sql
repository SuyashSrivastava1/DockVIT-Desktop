-- DockVIT Atomic Database RPCs
-- All privileged operations are guarded by public.is_admin(auth.uid()).

-- 1. Atomic Request Approval + Resource Allocation + Provisioning Job Creation
CREATE OR REPLACE FUNCTION public.approve_container_request(
    p_request_id UUID,
    p_cpu_cores INTEGER,
    p_ram_limit TEXT,
    p_shm_size TEXT,
    p_gpu_id TEXT,
    p_admin_notes TEXT DEFAULT '',
    p_idempotency_key TEXT DEFAULT NULL
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_uid UUID := auth.uid();
    v_req public.container_requests%ROWTYPE;
    v_alloc_id UUID;
    v_job_id UUID;
    v_idem TEXT;
BEGIN
    IF NOT public.is_admin(v_uid) THEN
        RAISE EXCEPTION 'Unauthorized: admin role required';
    END IF;

    IF p_cpu_cores IS NULL OR p_cpu_cores <= 0 THEN
        RAISE EXCEPTION 'Invalid cpu_cores: %', p_cpu_cores;
    END IF;
    IF p_ram_limit !~ '^[1-9][0-9]*[gm]$' THEN
        RAISE EXCEPTION 'Invalid ram_limit: %', p_ram_limit;
    END IF;
    IF p_shm_size !~ '^[1-9][0-9]*[gm]$' THEN
        RAISE EXCEPTION 'Invalid shm_size: %', p_shm_size;
    END IF;
    IF p_gpu_id NOT IN ('0', '1') THEN
        RAISE EXCEPTION 'Invalid gpu_id: % (must be 0 or 1)', p_gpu_id;
    END IF;

    SELECT * INTO v_req
    FROM public.container_requests
    WHERE id = p_request_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Request % not found', p_request_id;
    END IF;

    IF v_req.status <> 'pending' THEN
        RAISE EXCEPTION 'Request % is already %', p_request_id, v_req.status;
    END IF;

    UPDATE public.container_requests
    SET status = 'approved',
        admin_notes = COALESCE(p_admin_notes, ''),
        reviewed_by = v_uid,
        reviewed_at = NOW()
    WHERE id = p_request_id;

    INSERT INTO public.resource_allocations (
        request_id, employee_id, cpu_cores, ram_limit, shm_size, gpu_id, allocated_by
    ) VALUES (
        p_request_id, v_req.employee_id, p_cpu_cores, LOWER(p_ram_limit), LOWER(p_shm_size), p_gpu_id, v_uid
    )
    RETURNING id INTO v_alloc_id;

    v_idem := COALESCE(p_idempotency_key, 'approve:' || p_request_id::TEXT);

    INSERT INTO public.provisioning_jobs (
        request_id, allocation_id, container_name, job_type, status, payload, idempotency_key, created_by
    ) VALUES (
        p_request_id,
        v_alloc_id,
        v_req.employee_id,
        'CREATE',
        'QUEUED',
        jsonb_build_object(
            'employee_id', v_req.employee_id,
            'cpu_cores', p_cpu_cores,
            'ram', LOWER(p_ram_limit),
            'shm', LOWER(p_shm_size),
            'gpu_id', p_gpu_id,
            'end_date', v_req.end_date,
            'owner_user_id', v_req.requester_user_id
        ),
        v_idem,
        v_uid
    )
    ON CONFLICT (idempotency_key) DO NOTHING
    RETURNING id INTO v_job_id;

    INSERT INTO public.activity_logs (
        actor_user_id, actor_email, actor_role, action, entity_type, entity_id, severity, details
    ) VALUES (
        v_uid,
        CASE WHEN v_uid IS NULL THEN 'local-controller' ELSE NULL END,
        'admin',
        'request_approved',
        'container_request',
        p_request_id::TEXT,
        'info',
        jsonb_build_object(
            'employee_id', v_req.employee_id,
            'cpu_cores', p_cpu_cores,
            'ram_limit', LOWER(p_ram_limit),
            'shm_size', LOWER(p_shm_size),
            'gpu_id', p_gpu_id,
            'job_id', v_job_id
        )
    );

    RETURN jsonb_build_object(
        'request_id', p_request_id,
        'allocation_id', v_alloc_id,
        'job_id', v_job_id
    );
END;
$$;

-- 2. Reject Container Request
CREATE OR REPLACE FUNCTION public.reject_container_request(
    p_request_id UUID,
    p_admin_notes TEXT DEFAULT ''
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_uid UUID := auth.uid();
    v_req public.container_requests%ROWTYPE;
BEGIN
    IF NOT public.is_admin(v_uid) THEN
        RAISE EXCEPTION 'Unauthorized: admin role required';
    END IF;

    SELECT * INTO v_req FROM public.container_requests WHERE id = p_request_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Request % not found', p_request_id;
    END IF;
    IF v_req.status <> 'pending' THEN
        RAISE EXCEPTION 'Request % is already %', p_request_id, v_req.status;
    END IF;

    UPDATE public.container_requests
    SET status = 'rejected',
        admin_notes = COALESCE(p_admin_notes, ''),
        reviewed_by = v_uid,
        reviewed_at = NOW()
    WHERE id = p_request_id;

    INSERT INTO public.activity_logs (
        actor_user_id, actor_email, actor_role, action, entity_type, entity_id, severity, details
    ) VALUES (
        v_uid, CASE WHEN v_uid IS NULL THEN 'local-controller' ELSE NULL END, 'admin', 'request_rejected', 'container_request', p_request_id::TEXT, 'info',
        jsonb_build_object('employee_id', v_req.employee_id, 'admin_notes', COALESCE(p_admin_notes, ''))
    );

    RETURN jsonb_build_object('request_id', p_request_id, 'status', 'rejected');
END;
$$;

-- 3. Enqueue Container Lifecycle Action (START/STOP/RESTART/DELETE)
CREATE OR REPLACE FUNCTION public.enqueue_container_action(
    p_container_name TEXT,
    p_job_type TEXT,
    p_idempotency_key TEXT,
    p_reason TEXT DEFAULT ''
)
RETURNS UUID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_uid UUID := auth.uid();
    v_job_id UUID;
BEGIN
    IF NOT public.is_admin(v_uid) THEN
        RAISE EXCEPTION 'Unauthorized: admin role required';
    END IF;
    IF p_job_type NOT IN ('START', 'STOP', 'RESTART', 'DELETE') THEN
        RAISE EXCEPTION 'Invalid lifecycle job_type: %', p_job_type;
    END IF;

    INSERT INTO public.provisioning_jobs (
        container_name, job_type, status, payload, idempotency_key, created_by
    ) VALUES (
        p_container_name,
        p_job_type,
        'QUEUED',
        jsonb_build_object('container_name', p_container_name, 'reason', COALESCE(p_reason, '')),
        p_idempotency_key,
        v_uid
    )
    ON CONFLICT (idempotency_key) DO UPDATE SET updated_at = NOW()
    RETURNING id INTO v_job_id;

    RETURN v_job_id;
END;
$$;

-- 4. Claim Next Provisioning Job (with expired lease recovery)
CREATE OR REPLACE FUNCTION public.claim_next_provisioning_job(
    p_device_identifier TEXT,
    p_lease_seconds INTEGER DEFAULT 120
)
RETURNS SETOF public.provisioning_jobs
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_uid UUID := auth.uid();
    v_job_id UUID;
BEGIN
    IF NOT public.is_admin(v_uid) THEN
        RAISE EXCEPTION 'Unauthorized: admin role required';
    END IF;

    SELECT id INTO v_job_id
    FROM public.provisioning_jobs
    WHERE (
        status = 'QUEUED'
        OR (status IN ('CLAIMED', 'RUNNING') AND lease_expires_at < NOW() AND attempt_count < max_attempts)
    )
    ORDER BY created_at ASC
    LIMIT 1
    FOR UPDATE SKIP LOCKED;

    IF v_job_id IS NULL THEN
        RETURN;
    END IF;

    RETURN QUERY
    UPDATE public.provisioning_jobs
    SET status = 'CLAIMED',
        claimed_by = p_device_identifier,
        lease_expires_at = NOW() + make_interval(secs => p_lease_seconds),
        attempt_count = attempt_count + 1
    WHERE id = v_job_id
    RETURNING *;
END;
$$;

-- 5. Renew Job Lease
CREATE OR REPLACE FUNCTION public.renew_job_lease(
    p_job_id UUID,
    p_device_identifier TEXT,
    p_lease_seconds INTEGER DEFAULT 120
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_uid UUID := auth.uid();
    v_updated INTEGER;
BEGIN
    IF NOT public.is_admin(v_uid) THEN
        RAISE EXCEPTION 'Unauthorized: admin role required';
    END IF;

    UPDATE public.provisioning_jobs
    SET lease_expires_at = NOW() + make_interval(secs => p_lease_seconds)
    WHERE id = p_job_id
      AND claimed_by = p_device_identifier
      AND status IN ('CLAIMED', 'RUNNING');

    GET DIAGNOSTICS v_updated = ROW_COUNT;
    RETURN v_updated > 0;
END;
$$;

-- 6. Mark Job Running
CREATE OR REPLACE FUNCTION public.mark_job_running(
    p_job_id UUID,
    p_device_identifier TEXT
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_uid UUID := auth.uid();
    v_updated INTEGER;
BEGIN
    IF NOT public.is_admin(v_uid) THEN
        RAISE EXCEPTION 'Unauthorized: admin role required';
    END IF;

    UPDATE public.provisioning_jobs
    SET status = 'RUNNING',
        started_at = COALESCE(started_at, NOW())
    WHERE id = p_job_id
      AND claimed_by = p_device_identifier
      AND status = 'CLAIMED';

    GET DIAGNOSTICS v_updated = ROW_COUNT;
    RETURN v_updated > 0;
END;
$$;

-- 7. Complete Provisioning Job
CREATE OR REPLACE FUNCTION public.complete_provisioning_job(
    p_job_id UUID,
    p_device_identifier TEXT,
    p_status TEXT,
    p_result JSONB DEFAULT '{}'::jsonb,
    p_error_message TEXT DEFAULT NULL,
    p_outcome_state TEXT DEFAULT 'CONFIRMED'
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_uid UUID := auth.uid();
    v_job public.provisioning_jobs%ROWTYPE;
BEGIN
    IF NOT public.is_admin(v_uid) THEN
        RAISE EXCEPTION 'Unauthorized: admin role required';
    END IF;

    IF p_status NOT IN ('SUCCEEDED', 'FAILED', 'CANCELLED') THEN
        RAISE EXCEPTION 'Invalid terminal job status: %', p_status;
    END IF;

    UPDATE public.provisioning_jobs
    SET status = p_status,
        result = COALESCE(p_result, '{}'::jsonb),
        error_message = p_error_message,
        outcome_state = COALESCE(p_outcome_state, 'CONFIRMED'),
        completed_at = NOW(),
        lease_expires_at = NULL
    WHERE id = p_job_id
      AND claimed_by = p_device_identifier
    RETURNING * INTO v_job;

    IF NOT FOUND THEN
        RETURN FALSE;
    END IF;

    INSERT INTO public.container_events (container_name, event_type, job_id, details)
    VALUES (
        v_job.container_name,
        v_job.job_type || '_' || p_status,
        p_job_id,
        COALESCE(p_result, '{}'::jsonb)
    );

    INSERT INTO public.activity_logs (
        actor_user_id, actor_email, actor_role, action, entity_type, entity_id, severity, details
    ) VALUES (
        v_uid,
        CASE WHEN v_uid IS NULL THEN 'dockvit-agent' ELSE NULL END,
        'agent',
        'job_' || LOWER(p_status),
        'provisioning_job',
        p_job_id::TEXT,
        CASE WHEN p_status = 'SUCCEEDED' THEN 'info' ELSE 'error' END,
        jsonb_build_object(
            'container_name', v_job.container_name,
            'job_type', v_job.job_type,
            'outcome_state', p_outcome_state,
            'error_message', p_error_message
        )
    );

    RETURN TRUE;
END;
$$;

-- 8. Upsert Controller Heartbeat
CREATE OR REPLACE FUNCTION public.upsert_controller_heartbeat(
    p_device_identifier TEXT,
    p_hostname TEXT,
    p_agent_version TEXT,
    p_docker_connected BOOLEAN,
    p_system_metrics JSONB DEFAULT '{}'::jsonb,
    p_gpu_metrics JSONB DEFAULT '[]'::jsonb
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_uid UUID := auth.uid();
BEGIN
    IF NOT public.is_admin(v_uid) THEN
        RAISE EXCEPTION 'Unauthorized: admin role required';
    END IF;

    INSERT INTO public.controller_devices (
        device_identifier, hostname, agent_version, docker_connected, system_metrics, gpu_metrics, last_heartbeat
    ) VALUES (
        p_device_identifier, p_hostname, p_agent_version, p_docker_connected,
        COALESCE(p_system_metrics, '{}'::jsonb), COALESCE(p_gpu_metrics, '[]'::jsonb), NOW()
    )
    ON CONFLICT (device_identifier) DO UPDATE
    SET hostname = EXCLUDED.hostname,
        agent_version = EXCLUDED.agent_version,
        docker_connected = EXCLUDED.docker_connected,
        system_metrics = EXCLUDED.system_metrics,
        gpu_metrics = EXCLUDED.gpu_metrics,
        last_heartbeat = NOW();
END;
$$;
