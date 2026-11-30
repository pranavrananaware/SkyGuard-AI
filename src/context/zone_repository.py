"""SQLite repository for configurable industrial facility zones."""

from datetime import datetime, timezone
import json
import sqlite3
from typing import Sequence
import uuid

from src.context.models import (
    DEFAULT_FACILITY_ZONES,
    FacilityZone,
    GPSPoint,
    ZoneSecurityLevel,
)
from src.database.repository import SQLiteRepository


class FacilityZoneRepository:
    """CRUD repository for industrial facility zones stored in SQLite."""

    def __init__(self, db_repository: SQLiteRepository) -> None:
        self._db = db_repository

    def seed_default_zones(self) -> int:
        """Seed default industrial facility zones only if the table is empty."""
        self._db.initialize()
        with self._db.connect() as conn:
            count = int(conn.execute("SELECT COUNT(*) FROM facility_zones;").fetchone()[0])
            if count > 0:
                return 0
            now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            inserted = 0
            with conn:
                for item in DEFAULT_FACILITY_ZONES:
                    zone = FacilityZone(
                        zone_id=item["zone_id"],
                        name=item["name"],
                        zone_type=item["zone_type"],
                        description=item["description"],
                        security_level=item["security_level"],  # type: ignore[arg-type]
                        polygon_boundary=None,
                        created_at=now_iso,
                        updated_at=now_iso,
                    )
                    self._insert_zone_row(conn, zone)
                    inserted += 1
            return inserted

    def list_zones(self) -> list[FacilityZone]:
        """Return all configured facility zones ordered by name."""
        self._db.initialize()
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM facility_zones ORDER BY name ASC;"
            ).fetchall()
        return [self._row_to_zone(r) for r in rows]

    def get_zone_by_id(self, zone_id: str) -> FacilityZone | None:
        """Retrieve a facility zone by its ID."""
        self._db.initialize()
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM facility_zones WHERE zone_id = ?;",
                (zone_id,),
            ).fetchone()
        return self._row_to_zone(row) if row is not None else None

    def get_zone_by_name(self, name: str) -> FacilityZone | None:
        """Retrieve a facility zone by case-insensitive name."""
        self._db.initialize()
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM facility_zones WHERE LOWER(name) = LOWER(?);",
                (name.strip(),),
            ).fetchone()
        return self._row_to_zone(row) if row is not None else None

    def create_zone(
        self,
        name: str,
        zone_type: str,
        description: str,
        security_level: ZoneSecurityLevel,
        polygon_boundary: list[GPSPoint] | None = None,
        enabled: bool = True,
        rules_config: dict | None = None,
        metadata: dict | None = None,
    ) -> FacilityZone:
        """Create and persist a new facility zone, preventing case-insensitive duplicate names."""
        self._db.initialize()
        if self.get_zone_by_name(name) is not None:
            raise ValueError(f"A facility zone named '{name.strip()}' already exists.")
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        zone = FacilityZone(
            zone_id=f"zone-{uuid.uuid4().hex[:12]}",
            name=name,
            zone_type=zone_type,
            description=description,
            security_level=security_level,
            enabled=bool(enabled),
            polygon_boundary=polygon_boundary,
            rules_config=rules_config or {},
            metadata=metadata or {},
            created_at=now_iso,
            updated_at=now_iso,
        )
        with self._db.connect() as conn:
            with conn:
                self._insert_zone_row(conn, zone)
        return zone

    def update_zone(
        self,
        zone_id: str,
        name: str,
        zone_type: str,
        description: str,
        security_level: ZoneSecurityLevel,
        polygon_boundary: list[GPSPoint] | None = None,
        enabled: bool | None = None,
        rules_config: dict | None = None,
        metadata: dict | None = None,
    ) -> FacilityZone | None:
        """Update an existing facility zone's properties."""
        existing = self.get_zone_by_id(zone_id)
        if existing is None:
            return None
        dup = self.get_zone_by_name(name)
        if dup is not None and dup.zone_id != zone_id:
            raise ValueError(f"Another facility zone named '{name.strip()}' already exists.")
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        updated = FacilityZone(
            zone_id=zone_id,
            name=name,
            zone_type=zone_type,
            description=description,
            security_level=security_level,
            enabled=existing.enabled if enabled is None else bool(enabled),
            polygon_boundary=polygon_boundary,
            rules_config=existing.rules_config if rules_config is None else rules_config,
            metadata=existing.metadata if metadata is None else metadata,
            created_at=existing.created_at,
            updated_at=now_iso,
        )
        poly_json = (
            json.dumps([p.model_dump() for p in updated.polygon_boundary])
            if updated.polygon_boundary is not None
            else None
        )
        with self._db.connect() as conn:
            with conn:
                conn.execute(
                    """
                    UPDATE facility_zones
                    SET name = ?, zone_type = ?, description = ?,
                        security_level = ?, enabled = ?, polygon_json = ?,
                        rules_json = ?, metadata_json = ?, updated_at = ?
                    WHERE zone_id = ?;
                    """,
                    (
                        updated.name,
                        updated.zone_type,
                        updated.description,
                        updated.security_level,
                        1 if updated.enabled else 0,
                        poly_json,
                        json.dumps(updated.rules_config, sort_keys=True),
                        json.dumps(updated.metadata, sort_keys=True),
                        updated.updated_at,
                        zone_id,
                    ),
                )
        return updated

    def set_zone_enabled(self, zone_id: str, enabled: bool) -> FacilityZone | None:
        """Enable or disable a facility zone."""
        existing = self.get_zone_by_id(zone_id)
        if existing is None:
            return None
        return self.update_zone(
            zone_id=zone_id,
            name=existing.name,
            zone_type=existing.zone_type,
            description=existing.description,
            security_level=existing.security_level,
            polygon_boundary=existing.polygon_boundary,
            enabled=enabled,
            rules_config=existing.rules_config,
            metadata=existing.metadata,
        )

    def delete_zone(self, zone_id: str) -> bool:
        """Delete a facility zone by ID, returning True if a row was removed."""
        self._db.initialize()
        with self._db.connect() as conn:
            with conn:
                cursor = conn.execute(
                    "DELETE FROM facility_zones WHERE zone_id = ?;",
                    (zone_id,),
                )
                return cursor.rowcount > 0

    def get_restricted_zone_names(
        self,
        min_levels: Sequence[ZoneSecurityLevel] = ("High", "Critical"),
        enabled_only: bool = True,
    ) -> tuple[str, ...]:
        """Return names of zones whose security level is in `min_levels`."""
        zones = self.list_zones()
        allowed = set(min_levels)
        return tuple(
            z.name
            for z in zones
            if z.security_level in allowed and (not enabled_only or z.enabled)
        )

    @staticmethod
    def _insert_zone_row(conn: sqlite3.Connection, zone: FacilityZone) -> None:
        poly_json = (
            json.dumps([p.model_dump() for p in zone.polygon_boundary])
            if zone.polygon_boundary is not None
            else None
        )
        conn.execute(
            """
            INSERT INTO facility_zones (
                zone_id, name, zone_type, description, security_level,
                enabled, polygon_json, rules_json, metadata_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                zone.zone_id,
                zone.name,
                zone.zone_type,
                zone.description,
                zone.security_level,
                1 if zone.enabled else 0,
                poly_json,
                json.dumps(zone.rules_config, sort_keys=True),
                json.dumps(zone.metadata, sort_keys=True),
                zone.created_at,
                zone.updated_at,
            ),
        )

    @staticmethod
    def _row_to_zone(row: sqlite3.Row) -> FacilityZone:
        keys = row.keys()
        raw_poly = json.loads(row["polygon_json"]) if row["polygon_json"] else None
        polygon = [GPSPoint(**p) for p in raw_poly] if raw_poly is not None else None
        return FacilityZone(
            zone_id=str(row["zone_id"]),
            name=str(row["name"]),
            zone_type=str(row["zone_type"]),
            description=str(row["description"]),
            security_level=str(row["security_level"]),  # type: ignore[arg-type]
            enabled=bool(row["enabled"]) if "enabled" in keys and row["enabled"] is not None else True,
            polygon_boundary=polygon,
            rules_config=json.loads(row["rules_json"]) if "rules_json" in keys and row["rules_json"] else {},
            metadata=json.loads(row["metadata_json"]) if "metadata_json" in keys and row["metadata_json"] else {},
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )
