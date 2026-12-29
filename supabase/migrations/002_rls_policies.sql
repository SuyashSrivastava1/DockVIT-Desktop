-- DockVIT Row Level Security (RLS) Policies
-- Enforces strict separation between employees (website) and the local controller / admins.

CREATE OR REPLACE FUNCTION public.is_authorized_controller()
RETURNS BOOLEAN
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = public, dockvit_internal, extensions
AS $$
DECLARE
    v_headers_raw TEXT;
    v_secret TEXT;
    v_hash TEXT;
BEGIN
    v_headers_raw := current_setting('request.headers', TRUE);
    IF v_headers_raw IS NULL OR v_headers_raw = '' THEN
        RETURN FALSE;
    END IF;

    v_secret := (v_headers_raw::JSONB)->>'x-dockvit-controller-secret';
    IF v_secret IS NULL OR length(v_secret) < 16 THEN
        RETURN FALSE;
    END IF;

    v_hash := encode(digest(v_secret, 'sha256'), 'hex');
    RETURN EXISTS (
        SELECT 1
        FROM dockvit_internal.controller_keys
        WHERE secret_hash = v_hash
          AND active = TRUE
    );
EXCEPTION WHEN OTHERS THEN
    RETURN FALSE;
END;
$$;

CREATE OR REPLACE FUNCTION public.is_admin(uid UUID)
RETURNS BOOLEAN
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT public.is_authorized_controller()
        OR (
            uid IS NOT NULL
            AND EXISTS (
                SELECT 1
                FROM public.user_roles
                WHERE user_id = uid
                  AND role IN ('admin', 'super_admin')
            )
        );
$$;

ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_roles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.container_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.resource_allocations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.controller_devices ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.provisioning_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.containers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.activity_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.container_events ENABLE ROW LEVEL SECURITY;

-- Profiles
CREATE POLICY profiles_select_own_or_admin ON public.profiles
    FOR SELECT USING (auth.uid() = id OR public.is_admin(auth.uid()));
CREATE POLICY profiles_update_own ON public.profiles
    FOR UPDATE USING (auth.uid() = id) WITH CHECK (auth.uid() = id);

-- User Roles
CREATE POLICY user_roles_select_own_or_admin ON public.user_roles
    FOR SELECT USING (auth.uid() = user_id OR public.is_admin(auth.uid()));
CREATE POLICY user_roles_admin_manage ON public.user_roles
    FOR ALL USING (public.is_admin(auth.uid())) WITH CHECK (public.is_admin(auth.uid()));

-- Container Requests
CREATE POLICY requests_select_own_or_admin ON public.container_requests
    FOR SELECT USING (auth.uid() = requester_user_id OR public.is_admin(auth.uid()));
CREATE POLICY requests_insert_own ON public.container_requests
    FOR INSERT WITH CHECK (auth.uid() = requester_user_id AND status = 'pending');
CREATE POLICY requests_admin_update ON public.container_requests
    FOR UPDATE USING (public.is_admin(auth.uid())) WITH CHECK (public.is_admin(auth.uid()));

-- Resource Allocations (admin only for write; owner can read own)
CREATE POLICY allocations_select_own_or_admin ON public.resource_allocations
    FOR SELECT USING (
        public.is_admin(auth.uid()) OR EXISTS (
            SELECT 1 FROM public.container_requests r
            WHERE r.id = request_id AND r.requester_user_id = auth.uid()
        )
    );
CREATE POLICY allocations_admin_manage ON public.resource_allocations
    FOR ALL USING (public.is_admin(auth.uid())) WITH CHECK (public.is_admin(auth.uid()));

-- Controller Devices (admin only)
CREATE POLICY controller_devices_admin_all ON public.controller_devices
    FOR ALL USING (public.is_admin(auth.uid())) WITH CHECK (public.is_admin(auth.uid()));

-- Provisioning Jobs (admin only)
CREATE POLICY provisioning_jobs_admin_all ON public.provisioning_jobs
    FOR ALL USING (public.is_admin(auth.uid())) WITH CHECK (public.is_admin(auth.uid()));

-- Containers (owner can read own; admin manages all)
CREATE POLICY containers_select_own_or_admin ON public.containers
    FOR SELECT USING (auth.uid() = owner_user_id OR public.is_admin(auth.uid()));
CREATE POLICY containers_admin_manage ON public.containers
    FOR ALL USING (public.is_admin(auth.uid())) WITH CHECK (public.is_admin(auth.uid()));

-- Activity Logs (admin only)
CREATE POLICY activity_logs_admin_all ON public.activity_logs
    FOR ALL USING (public.is_admin(auth.uid())) WITH CHECK (public.is_admin(auth.uid()));

-- Container Events (owner can read own container events; admin manages all)
CREATE POLICY container_events_select_own_or_admin ON public.container_events
    FOR SELECT USING (
        public.is_admin(auth.uid()) OR EXISTS (
            SELECT 1 FROM public.containers c
            WHERE c.id = container_id AND c.owner_user_id = auth.uid()
        )
    );
CREATE POLICY container_events_admin_manage ON public.container_events
    FOR ALL USING (public.is_admin(auth.uid())) WITH CHECK (public.is_admin(auth.uid()));
