
"""
Tests for shared JSON persistence utilities.

These tests verify:
    - Successful atomic JSON persistence.
    - Creation of new storage files.
    - Replacement of existing storage files.
    - Preservation of records following serialization errors.
    - Preservation of records following replacement errors.
    - Temporary file cleanup.
    - Reentrant storage synchronization.
    - Synchronization between concurrent threads.

Tests use temporary storage paths without modifying
application development data.
"""


import json

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from app.core import persistence
from app.core.persistence import (
    atomic_write_json,
    storage_transaction,
)


# ============================================================
# Temporary Storage Fixtures
# ============================================================

@pytest.fixture
def storage_file(tmp_path):
    """
    Provide an existing JSON file containing sample records.
    """

    path = tmp_path / "records.json"

    path.write_text(
        json.dumps([
            {
                "id": "record-1",
                "status": "original",
            },
        ]),
        encoding="utf-8",
    )

    return path


# ============================================================
# Successful Atomic Persistence
# ============================================================

def test_atomic_write_json_creates_file(tmp_path):
    """
    Verify that atomic persistence can create a new
    JSON storage file.
    """

    path = tmp_path / "records.json"

    records = [
        {"id": "record-1"},
    ]

    atomic_write_json(
        path,
        records,
    )

    assert path.exists()

    assert json.loads(
        path.read_text(encoding="utf-8")
    ) == records


def test_atomic_write_json_replaces_existing_records(
    storage_file,
):
    """
    Verify that atomic persistence replaces the existing
    collection with the supplied records.
    """

    updated = [
        {
            "id": "record-1",
            "status": "updated",
        },
        {
            "id": "record-2",
            "status": "new",
        },
    ]

    atomic_write_json(
        storage_file,
        updated,
    )

    assert json.loads(
        storage_file.read_text(encoding="utf-8")
    ) == updated


def test_atomic_write_json_supports_empty_collection(
    storage_file,
):
    """
    Verify that an empty collection can replace
    existing stored records.
    """

    atomic_write_json(
        storage_file,
        [],
    )

    assert json.loads(
        storage_file.read_text(encoding="utf-8")
    ) == []


def test_atomic_write_json_preserves_unicode(
    storage_file,
):
    """
    Verify that Unicode values survive serialization
    and subsequent retrieval.
    """

    records = [
        {
            "id": "record-1",
            "name": "André",
        },
    ]

    atomic_write_json(
        storage_file,
        records,
    )

    assert json.loads(
        storage_file.read_text(encoding="utf-8")
    ) == records


def test_successful_atomic_write_removes_temporary_file(
    storage_file,
):
    """
    Verify that successful persistence does not leave
    unnecessary temporary files behind.
    """

    atomic_write_json(
        storage_file,
        [{"id": "updated-record"}],
    )

    assert list(
        storage_file.parent.glob(
            f".{storage_file.name}.*.tmp"
        )
    ) == []


# ============================================================
# Serialization Failure Recovery
# ============================================================

def test_serialization_failure_preserves_original_file(
    storage_file,
):
    """
    Verify that invalid JSON values do not corrupt
    the existing storage file.
    """

    original = storage_file.read_bytes()

    records = [
        {"id": "valid-record"},
        {
            "id": "invalid-record",
            "value": object(),
        },
    ]

    with pytest.raises(TypeError):
        atomic_write_json(
            storage_file,
            records,
        )

    assert storage_file.read_bytes() == original


def test_serialization_failure_removes_temporary_file(
    storage_file,
):
    """
    Verify that unsuccessful serialization does not
    leave a partially written temporary file behind.
    """

    with pytest.raises(TypeError):
        atomic_write_json(
            storage_file,
            [{"value": object()}],
        )

    assert list(
        storage_file.parent.glob(
            f".{storage_file.name}.*.tmp"
        )
    ) == []


def test_failed_serialization_does_not_create_destination(
    tmp_path,
):
    """
    Verify that unsuccessful serialization does not
    create an invalid destination file when the
    destination did not previously exist.
    """

    path = tmp_path / "records.json"

    with pytest.raises(TypeError):
        atomic_write_json(
            path,
            [{"value": object()}],
        )

    assert not path.exists()
    assert list(tmp_path.iterdir()) == []


# ============================================================
# File Replacement Failure Recovery
# ============================================================

def test_replacement_failure_preserves_original_file(
    storage_file,
    monkeypatch,
):
    """
    Verify that failure to replace the destination
    leaves its original contents unchanged.
    """

    original = storage_file.read_bytes()

    def failed_replace(source, destination):
        raise OSError("Simulated replacement failure")

    monkeypatch.setattr(
        persistence.os,
        "replace",
        failed_replace,
    )

    with pytest.raises(
        OSError,
        match="Simulated replacement failure",
    ):
        atomic_write_json(
            storage_file,
            [{"id": "updated-record"}],
        )

    assert storage_file.read_bytes() == original


def test_replacement_failure_removes_temporary_file(
    storage_file,
    monkeypatch,
):
    """
    Verify that failed destination replacement
    removes the temporary storage file.
    """

    def failed_replace(source, destination):
        raise OSError("Simulated replacement failure")

    monkeypatch.setattr(
        persistence.os,
        "replace",
        failed_replace,
    )

    with pytest.raises(OSError):
        atomic_write_json(
            storage_file,
            [{"id": "updated-record"}],
        )

    assert list(
        storage_file.parent.glob(
            f".{storage_file.name}.*.tmp"
        )
    ) == []


def test_flush_failure_preserves_original_file(
    storage_file,
    monkeypatch,
):
    """
    Verify that failure to synchronize buffered
    storage data prevents destination replacement.
    """

    original = storage_file.read_bytes()

    def failed_fsync(file_descriptor):
        raise OSError("Simulated synchronization failure")

    monkeypatch.setattr(
        persistence.os,
        "fsync",
        failed_fsync,
    )

    with pytest.raises(
        OSError,
        match="Simulated synchronization failure",
    ):
        atomic_write_json(
            storage_file,
            [{"id": "updated-record"}],
        )

    assert storage_file.read_bytes() == original

    assert list(
        storage_file.parent.glob(
            f".{storage_file.name}.*.tmp"
        )
    ) == []


# ============================================================
# Shared Storage Synchronization
# ============================================================

def test_storage_transaction_supports_nested_operations(
    storage_file,
):
    """
    Verify that the shared storage lock supports nested
    operations within the same thread.
    """

    records = [
        {"id": "nested-record"},
    ]

    with storage_transaction():

        with storage_transaction():

            atomic_write_json(
                storage_file,
                records,
            )

    assert json.loads(
        storage_file.read_text(encoding="utf-8")
    ) == records


def test_storage_transaction_releases_lock_after_error():
    """
    Verify that exceptions do not prevent other threads
    from subsequently acquiring the storage lock.
    """

    with pytest.raises(
        RuntimeError,
        match="Simulated transaction failure",
    ):
        with storage_transaction():
            raise RuntimeError(
                "Simulated transaction failure"
            )

    def acquire_lock():
        with storage_transaction():
            return True

    with ThreadPoolExecutor(max_workers=1) as executor:
        result = executor.submit(acquire_lock)

        assert result.result(timeout=5) is True


def test_storage_transaction_serializes_threads():
    """
    Verify that concurrent threads cannot simultaneously
    enter independently protected storage operations.
    """

    waiting = Event()
    entered = Event()

    def competing_operation():

        waiting.set()

        with storage_transaction():
            entered.set()

    with ThreadPoolExecutor(max_workers=1) as executor:

        with storage_transaction():

            result = executor.submit(
                competing_operation
            )

            assert waiting.wait(timeout=5)

            # The competing operation must not enter
            # while the current thread holds the lock.
            assert not entered.wait(timeout=0.1)

        # Releasing the lock allows the competing
        # operation to continue.
        result.result(timeout=5)

        assert entered.is_set()
