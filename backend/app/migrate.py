"""Safe, non-destructive schema update helper for existing SQLite and PostgreSQL databases.
Creates missing tables via create_all and adds any newly introduced columns via ALTER TABLE
without deleting or resetting existing user data."""
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from .database import Base


_EXTRA_COLUMNS: dict[str, list[tuple[str, str]]] = {
    "appointments": [
        ("duration_minutes", "INTEGER DEFAULT 30"),
        ("cancellation_reason", "TEXT"),
        ("cancelled_by", "VARCHAR(20)"),
        ("follow_up_of_id", "INTEGER"),
    ],
    "medical_reports": [
        ("file_size", "INTEGER"),
        ("mime_type", "VARCHAR(80)"),
        ("language", "VARCHAR(5) DEFAULT 'en'"),
        ("terminology", "JSON"),
        ("comparison_note", "TEXT"),
    ],
    "health_metrics": [
        ("is_demo", "BOOLEAN DEFAULT 0"),
        ("note", "VARCHAR(255)"),
    ],
    "wearable_connections": [
        ("device_name", "VARCHAR(120)"),
        ("is_demo_mode", "BOOLEAN DEFAULT 0"),
        ("permissions", "JSON"),
        ("companion_token", "VARCHAR(120)"),
    ],
    "nutrition_plans": [
        ("trimester", "INTEGER"),
        ("diet_preference", "VARCHAR(20)"),
        ("water_goal_ml", "INTEGER DEFAULT 2500"),
        ("language", "VARCHAR(5) DEFAULT 'en'"),
    ],
    "food_logs": [
        ("protein_g", "FLOAT"),
        ("water_ml", "INTEGER"),
    ],
    "exercise_plans": [
        ("trimester", "INTEGER"),
        ("plan", "JSON"),
        ("approved_by_doctor", "BOOLEAN DEFAULT 0"),
    ],
    "consultations": [
        ("follow_up_date", "DATE"),
    ],
    "reminders": [
        ("completed", "BOOLEAN DEFAULT 0"),
    ],
    "postpartum_records": [
        ("bleeding_level", "VARCHAR(20)"),
        ("feeding_sessions", "INTEGER"),
        ("hydration_ml", "INTEGER"),
        ("activity_minutes", "INTEGER"),
        ("energy_level", "INTEGER"),
        ("breastfeeding_notes", "TEXT"),
    ],
    "complaints": [
        ("category", "VARCHAR(30) DEFAULT 'feedback'"),
        ("admin_note", "TEXT"),
    ],
}


def ensure_schema(engine: Engine) -> None:
    """Create missing tables and safely add new columns to existing tables."""
    Base.metadata.create_all(engine)
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    is_pg = engine.dialect.name == "postgresql"

    with engine.begin() as conn:
        for table, cols in _EXTRA_COLUMNS.items():
            if table not in existing_tables:
                continue
            present = {c["name"] for c in inspector.get_columns(table)}
            for col_name, col_type in cols:
                if col_name in present:
                    continue
                ddl_type = col_type.replace("BOOLEAN DEFAULT 0", "BOOLEAN DEFAULT FALSE") if is_pg else col_type
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col_name} {ddl_type}"))
