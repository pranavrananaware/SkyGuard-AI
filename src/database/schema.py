"""SQLite schema definitions and indexes for SkyGuard AI."""

SCHEMA_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS monitoring_sessions (
        session_id TEXT PRIMARY KEY,
        drone_id TEXT NOT NULL,
        name TEXT NOT NULL,
        source_type TEXT NOT NULL,
        status TEXT NOT NULL,
        started_at TEXT NOT NULL,
        ended_at TEXT,
        is_simulated INTEGER NOT NULL DEFAULT 0 CHECK (is_simulated IN (0, 1)),
        created_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS telemetry (
        telemetry_id TEXT PRIMARY KEY,
        session_id TEXT NOT NULL,
        frame_id TEXT,
        timestamp TEXT NOT NULL,
        drone_id TEXT NOT NULL,
        latitude REAL NOT NULL CHECK (latitude >= -90.0 AND latitude <= 90.0),
        longitude REAL NOT NULL CHECK (longitude >= -180.0 AND longitude <= 180.0),
        altitude REAL NOT NULL,
        speed_mps REAL,
        heading_deg REAL,
        battery_pct REAL CHECK (battery_pct IS NULL OR (battery_pct >= 0.0 AND battery_pct <= 100.0)),
        zone TEXT NOT NULL DEFAULT '',
        is_simulated INTEGER NOT NULL DEFAULT 1 CHECK (is_simulated IN (0, 1)),
        created_at TEXT NOT NULL,
        FOREIGN KEY (session_id) REFERENCES monitoring_sessions(session_id) ON DELETE CASCADE,
        FOREIGN KEY (frame_id) REFERENCES frames(frame_id) ON DELETE CASCADE
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS frames (
        frame_id TEXT PRIMARY KEY,
        session_id TEXT NOT NULL,
        frame_number INTEGER NOT NULL CHECK (frame_number >= 0),
        timestamp TEXT NOT NULL,
        image_path TEXT,
        drone_id TEXT NOT NULL,
        latitude REAL NOT NULL CHECK (latitude >= -90.0 AND latitude <= 90.0),
        longitude REAL NOT NULL CHECK (longitude >= -180.0 AND longitude <= 180.0),
        altitude REAL NOT NULL,
        zone TEXT NOT NULL,
        scene_description TEXT NOT NULL DEFAULT '',
        processing_status TEXT NOT NULL,
        annotated_image_path TEXT,
        detection_error TEXT,
        created_at TEXT NOT NULL,
        UNIQUE (session_id, frame_number),
        FOREIGN KEY (session_id) REFERENCES monitoring_sessions(session_id) ON DELETE CASCADE
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS detections (
        detection_id TEXT PRIMARY KEY,
        frame_id TEXT NOT NULL,
        object_label TEXT NOT NULL,
        confidence REAL NOT NULL CHECK (confidence >= 0.0 AND confidence <= 1.0),
        bbox_json TEXT,
        attributes_json TEXT NOT NULL DEFAULT '{}',
        model_name TEXT,
        class_id INTEGER,
        track_id INTEGER,
        detected_at TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY (frame_id) REFERENCES frames(frame_id) ON DELETE CASCADE
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS security_events (
        event_id TEXT PRIMARY KEY,
        session_id TEXT NOT NULL,
        frame_id TEXT,
        event_type TEXT NOT NULL,
        severity TEXT NOT NULL,
        zone TEXT NOT NULL,
        timestamp TEXT NOT NULL,
        summary TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'NEW',
        title TEXT NOT NULL DEFAULT '',
        explanation TEXT NOT NULL DEFAULT '',
        start_timestamp TEXT NOT NULL DEFAULT '',
        end_timestamp TEXT NOT NULL DEFAULT '',
        duration_sec REAL,
        frame_ids_json TEXT NOT NULL DEFAULT '[]',
        detection_ids_json TEXT NOT NULL DEFAULT '[]',
        object_labels_json TEXT NOT NULL DEFAULT '[]',
        confidence_scores_json TEXT NOT NULL DEFAULT '[]',
        triggered_rule TEXT NOT NULL DEFAULT '',
        evidence_image_path TEXT,
        zone_source TEXT NOT NULL DEFAULT 'Simulated',
        occurrence_count INTEGER NOT NULL DEFAULT 1,
        object_class TEXT NOT NULL DEFAULT '',
        track_id INTEGER,
        timestamp_source TEXT NOT NULL DEFAULT 'Simulated',
        created_at TEXT NOT NULL,
        FOREIGN KEY (session_id) REFERENCES monitoring_sessions(session_id) ON DELETE CASCADE,
        FOREIGN KEY (frame_id) REFERENCES frames(frame_id) ON DELETE SET NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS facility_zones (
        zone_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        zone_type TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        security_level TEXT NOT NULL CHECK (security_level IN ('Low', 'Medium', 'High', 'Critical')),
        enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
        polygon_json TEXT,
        rules_json TEXT NOT NULL DEFAULT '{}',
        metadata_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS frame_descriptions (
        frame_id TEXT PRIMARY KEY,
        description TEXT NOT NULL DEFAULT '',
        model_name TEXT NOT NULL DEFAULT '',
        provider TEXT NOT NULL DEFAULT '',
        processing_status TEXT NOT NULL DEFAULT 'pending',
        error_details TEXT,
        yolo_vlm_disagreement INTEGER NOT NULL DEFAULT 0 CHECK (yolo_vlm_disagreement IN (0, 1)),
        disagreement_note TEXT,
        scene_category TEXT NOT NULL DEFAULT 'Unknown',
        scene_confidence REAL NOT NULL DEFAULT 0.0,
        scene_features_json TEXT NOT NULL DEFAULT '{}',
        processed_at TEXT NOT NULL,
        FOREIGN KEY (frame_id) REFERENCES frames(frame_id) ON DELETE CASCADE
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS alerts (
        alert_id TEXT PRIMARY KEY,
        event_id TEXT NOT NULL,
        priority TEXT NOT NULL,
        message TEXT NOT NULL,
        acknowledged INTEGER NOT NULL DEFAULT 0 CHECK (acknowledged IN (0, 1)),
        created_at TEXT NOT NULL,
        FOREIGN KEY (event_id) REFERENCES security_events(event_id) ON DELETE CASCADE
    );
    """,
)

INDEX_STATEMENTS: tuple[str, ...] = (
    "CREATE INDEX IF NOT EXISTS idx_frames_timestamp ON frames(timestamp);",
    "CREATE INDEX IF NOT EXISTS idx_frames_session_id ON frames(session_id);",
    "CREATE INDEX IF NOT EXISTS idx_frames_frame_number ON frames(frame_number);",
    "CREATE INDEX IF NOT EXISTS idx_frames_zone ON frames(zone);",
    "CREATE INDEX IF NOT EXISTS idx_frames_session_frame ON frames(session_id, frame_number);",
    "CREATE INDEX IF NOT EXISTS idx_detections_frame_id ON detections(frame_id);",
    "CREATE INDEX IF NOT EXISTS idx_detections_object_label ON detections(object_label);",
    "CREATE INDEX IF NOT EXISTS idx_detections_track_id ON detections(track_id);",
    "CREATE INDEX IF NOT EXISTS idx_telemetry_session_ts ON telemetry(session_id, timestamp);",
    "CREATE INDEX IF NOT EXISTS idx_events_frame_type ON security_events(frame_id, event_type);",
    "CREATE INDEX IF NOT EXISTS idx_events_session_id ON security_events(session_id);",
    "CREATE INDEX IF NOT EXISTS idx_events_severity ON security_events(severity);",
    "CREATE INDEX IF NOT EXISTS idx_events_status ON security_events(status);",
    "CREATE INDEX IF NOT EXISTS idx_events_zone ON security_events(zone);",
    "CREATE INDEX IF NOT EXISTS idx_events_start_ts ON security_events(start_timestamp);",
    "CREATE INDEX IF NOT EXISTS idx_alerts_event_id ON alerts(event_id);",
)
