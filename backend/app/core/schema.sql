-- ============================================================
--  X-GUARDIAN AI SECURITY SYSTEM — DATABASE SCHEMA
--  SQLite3 | Version 2.0
-- ============================================================

PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;   -- Better concurrency

-- ============================================================
-- TABLE 1: PERSON REGISTRY
-- Stores all registered individuals for face recognition
-- ============================================================
CREATE TABLE IF NOT EXISTS registry (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT    NOT NULL,
    status          TEXT    NOT NULL DEFAULT 'KNOWN'
                            CHECK(status IN ('KNOWN','CRIMINAL','UNKNOWN')),
    threat_level    REAL    NOT NULL DEFAULT 0.0
                            CHECK(threat_level BETWEEN 0.0 AND 1.0),
    photo_path      TEXT,
    age             INTEGER,
    description     TEXT,
    added_on        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen       TIMESTAMP,
    is_active       INTEGER NOT NULL DEFAULT 1   -- 1=active, 0=deleted
);

-- ============================================================
-- TABLE 2: INCIDENTS
-- Every security alert/event triggered by the AI engine
-- ============================================================
CREATE TABLE IF NOT EXISTS incidents (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type      TEXT    NOT NULL,
    severity        TEXT    NOT NULL
                            CHECK(severity IN ('LOW','MEDIUM','HIGH','CRITICAL')),
    details         TEXT,
    label           TEXT,                     -- What was detected (person, phone, etc.)
    confidence      REAL,                     -- AI confidence score
    person_id       INTEGER REFERENCES registry(id) ON DELETE SET NULL,
    camera_source   TEXT,                     -- Which camera triggered this
    is_night_mode   INTEGER DEFAULT 0,
    is_resolved     INTEGER DEFAULT 0,
    resolved_at     TIMESTAMP,
    snapshot_path   TEXT,                     -- Path to saved frame snapshot
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================
-- TABLE 3: DETECTIONS LOG
-- Raw detection data from YOLO — every object detected
-- ============================================================
CREATE TABLE IF NOT EXISTS detections (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    label           TEXT    NOT NULL,         -- 'person','car','phone', etc.
    confidence      REAL    NOT NULL,
    box_x1          REAL,
    box_y1          REAL,
    box_x2          REAL,
    box_y2          REAL,
    camera_source   TEXT,
    person_id       INTEGER REFERENCES registry(id) ON DELETE SET NULL,
    incident_id     INTEGER REFERENCES incidents(id) ON DELETE SET NULL,
    detected_at     TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================
-- TABLE 4: CAMERA SESSIONS
-- Tracks when cameras were started, switched, or stopped
-- ============================================================
CREATE TABLE IF NOT EXISTS camera_sessions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    source          TEXT    NOT NULL,          -- '0','1','rtsp://...' etc.
    source_type     TEXT    NOT NULL
                            CHECK(source_type IN ('WEBCAM','USB','RTSP','HTTP','MOBILE')),
    started_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ended_at        TIMESTAMP,
    total_frames    INTEGER DEFAULT 0,
    total_incidents INTEGER DEFAULT 0,
    avg_latency_ms  REAL    DEFAULT 0.0,
    status          TEXT    DEFAULT 'ACTIVE'
                            CHECK(status IN ('ACTIVE','ENDED','ERROR'))
);

-- ============================================================
-- TABLE 5: SYSTEM CONFIG
-- Key-value store for all runtime configuration
-- ============================================================
CREATE TABLE IF NOT EXISTS system_config (
    key             TEXT    PRIMARY KEY,
    value           TEXT    NOT NULL,
    description     TEXT,
    updated_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================
-- TABLE 6: ACCESS LOG
-- Dashboard login/access history
-- ============================================================
CREATE TABLE IF NOT EXISTS access_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ip_address      TEXT,
    access_key_used TEXT,
    is_authorized   INTEGER NOT NULL DEFAULT 0,
    user_agent      TEXT,
    accessed_at     TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================
-- TABLE 7: ALERTS SENT
-- Tracks notifications sent (email, SMS, webhook)
-- ============================================================
CREATE TABLE IF NOT EXISTS alerts_sent (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id     INTEGER REFERENCES incidents(id) ON DELETE CASCADE,
    channel         TEXT    NOT NULL
                            CHECK(channel IN ('EMAIL','SMS','WHATSAPP','WEBHOOK','DISCORD')),
    recipient       TEXT,
    is_delivered    INTEGER DEFAULT 0,
    error_message   TEXT,
    sent_at         TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================
-- DEFAULT SYSTEM CONFIG VALUES
-- ============================================================
INSERT OR IGNORE INTO system_config (key, value, description) VALUES
    ('confidence_threshold', '0.5',     'Minimum AI confidence to trigger detection'),
    ('night_mode_start',     '22',      'Night mode start hour (24h format)'),
    ('night_mode_end',       '6',       'Night mode end hour (24h format)'),
    ('cooldown_person',      '10',      'Seconds between repeated person alerts'),
    ('cooldown_object',      '30',      'Seconds between repeated object alerts'),
    ('enable_notifications', 'true',    'Whether to send external notifications'),
    ('enable_lockdown',      'true',    'Whether to enforce access key on dashboard'),
    ('access_key',           'X-GUARDIAN-2026', 'Dashboard access key'),
    ('max_log_days',         '30',      'How many days to keep detection logs'),
    ('camera_source',        '0',       'Current camera source');

-- ============================================================
-- INDEXES for performance
-- ============================================================
CREATE INDEX IF NOT EXISTS idx_incidents_severity   ON incidents(severity);
CREATE INDEX IF NOT EXISTS idx_incidents_created_at ON incidents(created_at);
CREATE INDEX IF NOT EXISTS idx_detections_label     ON detections(label);
CREATE INDEX IF NOT EXISTS idx_detections_detected  ON detections(detected_at);
CREATE INDEX IF NOT EXISTS idx_registry_status      ON registry(status);
CREATE INDEX IF NOT EXISTS idx_registry_name        ON registry(name);

-- ============================================================
-- VIEWS for easy querying
-- ============================================================

-- Today's incident summary
CREATE VIEW IF NOT EXISTS v_today_summary AS
SELECT
    COUNT(*)                                    AS total_incidents,
    SUM(CASE WHEN severity='HIGH'     THEN 1 ELSE 0 END) AS high_count,
    SUM(CASE WHEN severity='CRITICAL' THEN 1 ELSE 0 END) AS critical_count,
    SUM(CASE WHEN severity='MEDIUM'   THEN 1 ELSE 0 END) AS medium_count,
    SUM(CASE WHEN severity='LOW'      THEN 1 ELSE 0 END) AS low_count
FROM incidents
WHERE DATE(created_at) = DATE('now');

-- Most detected labels
CREATE VIEW IF NOT EXISTS v_top_detections AS
SELECT
    label,
    COUNT(*) AS count,
    AVG(confidence) AS avg_confidence,
    MAX(detected_at) AS last_seen
FROM detections
GROUP BY label
ORDER BY count DESC;

-- Recent high-severity incidents with person name
CREATE VIEW IF NOT EXISTS v_recent_alerts AS
SELECT
    i.id,
    i.event_type,
    i.severity,
    i.details,
    i.label,
    i.confidence,
    r.name        AS person_name,
    r.status      AS person_status,
    i.camera_source,
    i.created_at
FROM incidents i
LEFT JOIN registry r ON i.person_id = r.id
WHERE i.severity IN ('HIGH','CRITICAL')
ORDER BY i.created_at DESC
LIMIT 100;

-- Registry with face recognition stats
CREATE VIEW IF NOT EXISTS v_registry_stats AS
SELECT
    r.id,
    r.name,
    r.status,
    r.threat_level,
    r.added_on,
    r.last_seen,
    COUNT(d.id) AS total_detections
FROM registry r
LEFT JOIN detections d ON d.person_id = r.id
WHERE r.is_active = 1
GROUP BY r.id
ORDER BY total_detections DESC;
