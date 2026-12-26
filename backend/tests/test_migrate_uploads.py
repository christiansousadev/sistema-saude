"""Cópias e conferências isoladas do armazenamento, sem bucket ou credenciais reais."""

from contextlib import nullcontext
from datetime import datetime, timezone
from io import BytesIO
from unittest.mock import Mock

import pytest

from app.config import settings
from app.db.models import ClinicalTest, PhysicalEvolution
from app.services.storage import LocalStorage, S3Storage
from scripts import migrate_uploads_to_s3 as migration


class MemoryBucket:
    def __init__(self):
        self.objects = {}
        self.writes = []
        self.mutate = False
        self.concurrent = False

    def get_paginator(self, operation):
        assert operation == "list_objects_v2"
        return self

    def paginate(self, Bucket, Prefix):
        assert Bucket == "fixture"
        for obj in self.objects:
            if obj.startswith(Prefix):
                yield {"Contents": [{"Key": obj}]}

    def put_object(self, Bucket, Key, Body, ContentType, CacheControl, IfNoneMatch):
        assert IfNoneMatch == "*" and CacheControl == "no-store"
        assert ContentType in ("image/png", "application/pdf")
        if self.concurrent:
            self.objects[Key] = b"concurrent write"
        if Key in self.objects:
            raise FileExistsError
        self.objects[Key] = b"wrong" if self.mutate else Body
        self.writes.append(Key)

    def get_object(self, Bucket, Key):
        return {"Body": BytesIO(self.objects[Key])}


@pytest.fixture
def fixture_store(tmp_path, db_session, test_user, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(migration, "SessionLocal", lambda: nullcontext(db_session))
    bucket = MemoryBucket()
    storage = S3Storage("fixture", key_prefix="test", client=bucket)
    monkeypatch.setattr(migration, "_target", lambda: storage)
    now = datetime.now(timezone.utc)
    report = f"clinical/{test_user.id}/exam.pdf"
    front, back, side = [f"physical/{test_user.id}/{view}.png" for view in ("front", "back", "side")]
    files = {report: b"pdf", front: b"f", back: b"b", side: b"s"}
    for key, data in files.items():
        local = tmp_path / key
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(data)
    db_session.add_all([
        ClinicalTest(user_id=test_user.id, recorded_at=now, file_path=report),
        PhysicalEvolution(user_id=test_user.id, recorded_at=now, photo_path=front,
                          photo_back_path=back, photo_side_path=side),
    ])
    db_session.commit()
    return bucket, files


def test_local_only_reports_orphans_and_missing_without_touching_bucket(fixture_store, tmp_path, monkeypatch, capsys):
    _, files = fixture_store
    remote = Mock(side_effect=AssertionError("não deve acessar o bucket"))
    monkeypatch.setattr(migration, "_target", remote)
    orphan = tmp_path / "unused.png"
    orphan.write_bytes(b"left")
    missing = next(iter(files))
    (tmp_path / missing).unlink()
    stats = migration.migrate(local_only=True)
    assert stats["orphan_local"] == stats["missing_local"] == 1
    assert stats["failed"] == 2
    assert not capsys.readouterr().out
    migration.migrate(local_only=True, show_paths=True)
    output = capsys.readouterr().out
    assert orphan.name in output and missing in output
    assert orphan.read_bytes() == b"left"
    remote.assert_not_called()


def test_migration_requires_real_inventory_and_correct_owner(fixture_store, db_session, tmp_path, monkeypatch):
    bucket, _ = fixture_store
    db_session.query(ClinicalTest).update({"file_path": "clinical/9999/exam.pdf"})
    db_session.commit()
    assert migration.migrate()["invalid"] == 1
    db_session.query(ClinicalTest).delete()
    db_session.query(PhysicalEvolution).delete()
    db_session.commit()
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(empty))
    assert migration.migrate(local_only=True)["references"] == 0
    assert migration.migrate()["failed"] > 0
    assert not bucket.writes


def test_migration_safe_plan_copy_verify_and_second_run(fixture_store, tmp_path):
    bucket, files = fixture_store
    assert migration.migrate(local_only=True)["failed"] == 0
    assert migration.migrate(dry_run=True)["would_copy"] == 4
    assert migration.migrate(verify_only=True)["failed"] == 4
    assert not bucket.writes
    result = migration.migrate()
    assert result["copied"] == result["verified"] == 4 and result["failed"] == 0
    assert bucket.objects == {f"test/{key}": val for key, val in files.items()}
    assert migration.migrate(verify_only=True)["failed"] == 0
    assert migration.migrate()["skipped"] == len(bucket.writes) == 4
    # ensaio de troca e retorno em janela sem gravações, sem mudar o inventário
    remote = migration._target()
    previous = LocalStorage(tmp_path)
    assert all(remote.read(key) == val for key, val in files.items())
    assert all(previous.read(key) == val for key, val in files.items())
    assert migration.migrate(local_only=True)["failed"] == 0


def test_migration_stops_on_conflicts_before_writing(fixture_store):
    bucket, files = fixture_store
    existing = "test/" + next(iter(files))
    bucket.objects[existing] = b"different"
    bucket.objects["test/clinical/other.png"] = b"orphan"
    stats = migration.migrate()
    assert stats["conflicts"] == stats["extra_remote"] == 1
    assert not bucket.writes and bucket.objects[existing] == b"different"


@pytest.mark.parametrize("mode", ["mutate", "concurrent"])
def test_remote_corruption_and_concurrent_creation_stop_migration(fixture_store, mode):
    bucket, _ = fixture_store
    setattr(bucket, mode, True)
    stats = migration.migrate()
    assert stats["verified"] == 0 and stats["failed"] == 1
    if mode == "concurrent":
        assert not bucket.writes and list(bucket.objects.values()) == [b"concurrent write"]
