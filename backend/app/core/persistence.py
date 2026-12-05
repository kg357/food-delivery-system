
"""
Shared utilities for JSON data persistence.

This module provides:
    - Reentrant synchronization for related storage operations.
    - Atomic replacement of JSON storage files.

Synchronization allows repository and service operations
to coordinate access to related persistent resources.

Atomic file replacement prevents incomplete writes from
immediately corrupting existing JSON storage files.

These utilities provide single-process synchronization.
They do not provide database transactions, cross-process
locking, or automatic recovery across multiple files.
"""


import json
import os

from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import RLock


# ============================================================
# Shared Storage Synchronization
# ============================================================

# Order and delivery operations share a reentrant lock
# because changes to one resource may require coordinated
# changes to the other.
#
# Reentrancy allows service-level operations to acquire
# the lock while calling repository operations that
# acquire the same lock.
_storage_lock = RLock()


@contextmanager
def storage_transaction():
    """
    Protect a sequence of persistent storage operations.

    Other threads within the current application process
    must wait until the protected operation completes
    before acquiring the same storage lock.

    Nested storage operations are supported through
    the use of a reentrant lock.

    This context manager provides synchronization only.
    It does not automatically reverse completed writes
    when an exception occurs.
    """

    with _storage_lock:
        yield


# ============================================================
# Atomic JSON Persistence
# ============================================================

def atomic_write_json(
    path: Path,
    records: list[dict],
) -> None:
    """
    Persist JSON records through atomic file replacement.

    Args:
        path: Destination JSON storage file.
        records: Collection of dictionaries to persist.

    Raises:
        OSError: If the temporary file cannot be written
            or the destination cannot be replaced.
        TypeError: If the records contain values that
            cannot be serialized as JSON.

    Records are written to a temporary file located in
    the same directory as the destination.

    The destination is replaced only after serialization
    and writing have completed successfully.

    If an error occurs before replacement, the original
    destination remains unchanged.
    """

    path = Path(path)

    temporary_path = None

    with storage_transaction():

        try:

            # Create the temporary file in the destination
            # directory so replacement occurs on the same
            # filesystem.
            with NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=path.parent,
                prefix=f".{path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:

                temporary_path = Path(
                    temporary_file.name
                )

                json.dump(
                    records,
                    temporary_file,
                    indent=4,
                )

                # Flush buffered data before replacing
                # the original storage file.
                temporary_file.flush()

                os.fsync(
                    temporary_file.fileno()
                )

            # Close the temporary file before replacement
            # to support platforms such as Windows.
            os.replace(
                temporary_path,
                path,
            )

        finally:

            # Remove temporary files left behind by
            # unsuccessful serialization or replacement.
            if temporary_path is not None:
                temporary_path.unlink(
                    missing_ok=True,
                )
