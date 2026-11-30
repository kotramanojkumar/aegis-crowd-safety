-- Aegis Crowd Safety: Phase 1 Initial PostgreSQL + PostGIS Schema
-- Privacy-by-design: zero video, frame, or image columns anywhere.

CREATE EXTENSION IF NOT EXISTS postgis;

-- 1. Spatial Zones
CREATE TABLE IF NOT EXISTS zones (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    zone_type TEXT NOT NULL CHECK (
        zone_type IN ('general', 'entry', 'exit', 'restricted', 'danger', 'water_edge', 'medical')
    ),
    capacity INTEGER NOT NULL CHECK (capacity >= 0),
    area_m2 DOUBLE PRECISION NOT NULL CHECK (area_m2 > 0),
    geom geometry(Polygon, 4326) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_zones_geom ON zones USING GIST (geom);

-- 2. Cameras
CREATE TABLE IF NOT EXISTS cameras (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    zone_id UUID NOT NULL REFERENCES zones(id) ON DELETE RESTRICT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    location geometry(Point, 4326) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_cameras_location ON cameras USING GIST (location);
CREATE INDEX IF NOT EXISTS idx_cameras_zone_id ON cameras (zone_id);

-- 3. Camera Sources (encrypted credentials, explicit simulated flag)
CREATE TABLE IF NOT EXISTS camera_sources (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    camera_id UUID NOT NULL REFERENCES cameras(id) ON DELETE CASCADE,
    source_type TEXT NOT NULL CHECK (source_type IN ('USB', 'PHONE', 'RTSP', 'SIMULATED')),
    source_uri TEXT NOT NULL,
    is_simulated BOOLEAN NOT NULL,
    credentials_ciphertext BYTEA,
    is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_camera_sources_camera_id ON camera_sources (camera_id);

-- 4. Crowd Telemetry Counts (privacy-preserving aggregate counts only)
CREATE TABLE IF NOT EXISTS counts (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    zone_id UUID NOT NULL REFERENCES zones(id) ON DELETE CASCADE,
    camera_id UUID NOT NULL REFERENCES cameras(id) ON DELETE CASCADE,
    ts TIMESTAMPTZ NOT NULL,
    person_count INTEGER NOT NULL CHECK (person_count >= 0),
    uncertainty_low DOUBLE PRECISION NOT NULL CHECK (uncertainty_low >= 0),
    uncertainty_high DOUBLE PRECISION NOT NULL CHECK (uncertainty_high >= uncertainty_low),
    density_p_m2 DOUBLE PRECISION NOT NULL CHECK (density_p_m2 >= 0),
    correction_source TEXT,
    is_simulated BOOLEAN NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_counts_zone_ts ON counts (zone_id, ts DESC);
CREATE INDEX IF NOT EXISTS idx_counts_camera_ts ON counts (camera_id, ts DESC);

-- 5. Incidents (with FSM status constraint)
CREATE TABLE IF NOT EXISTS incidents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    zone_id UUID NOT NULL REFERENCES zones(id) ON DELETE RESTRICT,
    status TEXT NOT NULL DEFAULT 'Created' CHECK (
        status IN ('Created', 'Notified', 'Acknowledged', 'Assigned', 'Resolved')
    ),
    severity TEXT NOT NULL CHECK (severity IN ('low', 'medium', 'high', 'critical')),
    title TEXT NOT NULL,
    description TEXT,
    location geometry(Point, 4326),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_incidents_location ON incidents USING GIST (location);
CREATE INDEX IF NOT EXISTS idx_incidents_status ON incidents (status);
CREATE INDEX IF NOT EXISTS idx_incidents_zone_id ON incidents (zone_id);

-- 6. Responders (consent-gated GPS location)
CREATE TABLE IF NOT EXISTS responders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (
        role IN ('admin', 'supervisor', 'security', 'medical', 'volunteer')
    ),
    password_hash TEXT NOT NULL,
    gps_consent BOOLEAN NOT NULL DEFAULT FALSE,
    location geometry(Point, 4326),
    location_updated_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_responders_gps_consent CHECK (
        gps_consent OR (location IS NULL AND location_updated_at IS NULL)
    )
);

CREATE INDEX IF NOT EXISTS idx_responders_location ON responders USING GIST (location);

-- 7. Responder Availability
CREATE TABLE IF NOT EXISTS responder_availability (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    responder_id UUID NOT NULL UNIQUE REFERENCES responders(id) ON DELETE CASCADE,
    is_available BOOLEAN NOT NULL DEFAULT FALSE,
    assigned_incident_id UUID REFERENCES incidents(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. Notification State
CREATE TABLE IF NOT EXISTS notification_state (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    responder_id UUID NOT NULL REFERENCES responders(id) ON DELETE CASCADE,
    channel TEXT NOT NULL,
    delivery_status TEXT NOT NULL CHECK (
        delivery_status IN ('pending', 'sent', 'delivered', 'acknowledged', 'failed')
    ),
    sent_at TIMESTAMPTZ,
    acknowledged_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_notification_state_incident ON notification_state (incident_id);
CREATE INDEX IF NOT EXISTS idx_notification_state_responder ON notification_state (responder_id);

-- 9. Audit Logs (append-only)
CREATE TABLE IF NOT EXISTS audit_logs (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    actor_id UUID REFERENCES responders(id) ON DELETE SET NULL,
    actor_role TEXT,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_created_at ON audit_logs (created_at DESC);

CREATE OR REPLACE FUNCTION prevent_audit_logs_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs is append-only: % is not permitted', TG_OP;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_audit_logs_append_only ON audit_logs;
CREATE TRIGGER trg_audit_logs_append_only
BEFORE UPDATE OR DELETE ON audit_logs
FOR EACH ROW
EXECUTE FUNCTION prevent_audit_logs_mutation();
