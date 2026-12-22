
"""
Central configuration for the backend application.

This module defines:
    - Application and data directory locations.
    - JSON file paths used by the repository layer.
    - Authentication and access token settings.

Centralizing configuration allows application components
to share consistent settings without duplicating values
or hardcoding file paths throughout the backend.
"""


import os
from pathlib import Path


# ============================================================
# Project Directories
# ============================================================

# Resolve the backend directory relative to this configuration
# file, independently of the terminal's working directory.
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Directory containing the application's persistent JSON data.
DATA_DIR = Path(os.environ.get("DATA_DIR", BASE_DIR / "data"))


# ============================================================
# JSON Data Files
# ============================================================

# Restaurant records, including details and ownership information.
RESTAURANTS_FILE = DATA_DIR / "restaurants.json"

# Menu item records associated with restaurants.
MENU_ITEMS_FILE = DATA_DIR / "menu_items.json"

# Order records, including customer information and order details.
ORDERS_FILE = DATA_DIR / "orders.json"

# Delivery records associated with customer orders.
DELIVERIES_FILE = DATA_DIR / "deliveries.json"

# Active shopping carts associated with customers.
CARTS_FILE = DATA_DIR / "carts.json"

# Customer and staff accounts, including roles, account status,
# and hashed passwords.
CUSTOMERS_FILE = DATA_DIR / "customers.json"


# ============================================================
# Authentication Settings
# ============================================================

# Secret used to sign and verify JSON Web Tokens.
#
# Production deployments must provide a secure JWT_SECRET
# environment variable. The default value is intended only
# for local development and testing.
JWT_SECRET = os.environ.get(
    "JWT_SECRET",
    "development-only-secret-change-before-deploying",
)

# HS256 uses the same secret to sign and verify access tokens.
JWT_ALGORITHM = "HS256"

# Access tokens expire 60 minutes after they are issued.
ACCESS_TOKEN_EXPIRE_MINUTES = 60
