
"""
Repository for shopping cart data persistence.

The cart repository is responsible for:
    - Loading shopping carts from JSON storage.
    - Retrieving carts associated with individual customers.
    - Applying and persisting cart modifications.
    - Protecting cart data against concurrent access.

Shopping carts are stored in a dictionary keyed by customer ID.

File locking prevents concurrent repository operations from
interfering with one another. Changes are written to a temporary
file before replacing the existing storage file, reducing the
risk of incomplete or corrupted writes.
"""


import json
from collections.abc import Callable
from pathlib import Path
from tempfile import NamedTemporaryFile

from filelock import FileLock

from app.core.config import CARTS_FILE
from app.schemas.cart import Cart


# ============================================================
# Cart Repository
# ============================================================

class CartRepository:
    """
    Manage the retrieval and persistence of shopping carts.

    Each repository instance operates on a specified JSON file
    and uses an associated lock file to coordinate access.

    An alternative storage path may be supplied for testing,
    allowing tests to operate independently of development data.
    """

    # ============================================================
    # Repository Initialization
    # ============================================================

    def __init__(self, path: Path = CARTS_FILE):
        """
        Initialize the repository and its associated file lock.

        Args:
            path: Path to the JSON file containing cart records.
                Defaults to the configured application cart file.
        """

        # Resolve the absolute path so that storage access does
        # not depend on the terminal's working directory.
        self.path = path.resolve()

        # Associate a separate lock file with the storage file.
        self.lock = FileLock(str(self.path) + ".lock")


    # ============================================================
    # Data Loading
    # ============================================================

    def _load(self) -> dict:
        """
        Load all shopping cart records from JSON storage.

        Returns:
            A dictionary of cart records keyed by customer ID.

            An empty dictionary if the storage file does not exist.

        This internal method does not acquire the file lock.
        Calling methods are responsible for coordinating access.
        """

        try:
            with self.path.open(encoding="utf-8") as file:
                return json.load(file)

        except FileNotFoundError:
            # Missing storage is treated as an empty collection,
            # allowing the application to initialize new cart data.
            return {}


    # ============================================================
    # Cart Retrieval
    # ============================================================

    def get(self, customer_id: str) -> Cart | None:
        """
        Retrieve the shopping cart associated with a customer.

        Args:
            customer_id: Unique identifier of the customer.

        Returns:
            A validated Cart model if a record exists.
            None if the customer does not have a stored cart.
        """

        # Protect the read operation against concurrent writes.
        with self.lock:
            record = self._load().get(customer_id)

        # Convert the stored dictionary into a validated model.
        return (
            Cart.model_validate(record)
            if record is not None
            else None
        )


    # ============================================================
    # Cart Modification
    # ============================================================

    def change(
        self,
        customer_id: str,
        update: Callable[[Cart | None], Cart],
    ) -> Cart:
        """
        Apply and persist a modification to a customer's cart.

        Args:
            customer_id: Unique identifier of the customer.
            update: A callable that receives the existing cart,
                or None if no cart exists, and returns the
                resulting Cart model.

        Returns:
            The Cart model produced by the update operation.

        The file lock remains active throughout the complete
        read-modify-write operation, preventing concurrent
        modifications from overwriting one another.
        """

        with self.lock:
            records = self._load()
            record = records.get(customer_id)

            # Validate the existing record before passing it
            # to the supplied update function.
            cart = update(
                Cart.model_validate(record)
                if record is not None
                else None
            )

            # Computed prices and totals are excluded because
            # they can be recalculated from stored cart fields.
            updated = cart.model_dump(
                mode="json",
                exclude_computed_fields=True,
            )

            # Avoid unnecessary writes when the cart record
            # has not changed.
            if updated != record:
                records[customer_id] = updated
                self._save(records)

            return cart


    # ============================================================
    # Data Persistence
    # ============================================================

    def _save(self, records: dict) -> None:
        """
        Persist all shopping cart records to JSON storage.

        Args:
            records: Dictionary of cart records keyed by
                customer ID.

        Records are written to a temporary file before replacing
        the original storage file. This prevents the original
        file from being partially overwritten if serialization
        or writing fails.

        The caller is responsible for acquiring the file lock
        before invoking this method.
        """

        # Create the temporary file in the same directory as
        # the destination to support atomic file replacement.
        temporary = NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=self.path.parent,
            delete=False,
        )

        temporary_path = Path(temporary.name)

        try:
            with temporary as file:
                json.dump(records, file, indent=4)
                file.write("\n")

            # Replace the original file only after the temporary
            # file has been written and closed successfully.
            temporary_path.replace(self.path)

        finally:
            # Remove any remaining temporary file, including
            # when an exception interrupts the save operation.
            temporary_path.unlink(missing_ok=True)
