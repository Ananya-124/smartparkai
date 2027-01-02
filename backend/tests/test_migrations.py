from pathlib import Path
from io import StringIO
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect


def test_migration_round_trip(engine):
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        assert "parking_slots" in inspect(connection).get_table_names()
        command.downgrade(config, "base")
        assert "parking_slots" not in inspect(connection).get_table_names()
        command.upgrade(config, "head")
        assert "parking_slots" in inspect(connection).get_table_names()
        command.check(config)


def test_postgres_0003_to_0006_uses_native_facility_alters(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "database_url", "postgresql://test:test@localhost/test")
    output = StringIO()
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"),
                    output_buffer=output)
    command.upgrade(config, "0003:0006", sql=True)

    sql = output.getvalue()
    assert sql.index("CREATE TABLE video_recordings") < sql.index("ADD COLUMN capture_started_at")
    assert sql.index("ADD COLUMN capture_started_at") < sql.index("ADD COLUMN access_type")
    facilities_alter = sql[sql.index("ALTER TABLE facilities"):]
    assert facilities_alter.count("ALTER TABLE facilities") == 1
    assert "ADD COLUMN access_type VARCHAR(15) DEFAULT 'unknown' NOT NULL" in facilities_alter
    assert "ADD COLUMN accessible BOOLEAN" in facilities_alter
    assert "ADD COLUMN parking_category VARCHAR(50)" in facilities_alter
    assert "ADD CONSTRAINT ck_facility_access" in facilities_alter
    assert "_alembic_tmp_facilities" not in sql

    scripts = ScriptDirectory.from_config(config)
    assert scripts.get_revision("0004").down_revision == "0003"
    assert scripts.get_revision("0005").down_revision == "0004"
    assert scripts.get_revision("0006").down_revision == "0005"
    assert scripts.get_revision("0007").down_revision == "0006"


def test_camera_layout_migration_is_additive_and_reversible(engine):
    names = set(inspect(engine).get_table_names())
    assert {"camera_parking_layouts", "camera_parking_bays"} <= names
    layout_columns = {item["name"] for item in inspect(engine).get_columns("camera_parking_layouts")}
    bay_columns = {item["name"] for item in inspect(engine).get_columns("camera_parking_bays")}
    assert {"camera_id", "reference_width", "reference_height", "active", "reference_frame",
            "created_at", "updated_at"} <= layout_columns
    assert {"bay_id", "layout_id", "polygon", "created_at", "updated_at"} <= bay_columns
    scripts = ScriptDirectory.from_config(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")))
    assert scripts.get_revision("0008").down_revision == "0007"
