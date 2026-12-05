
"""
Role definitions used for authentication and authorization.

These constants define the account roles supported by the
backend.

Importing these constants instead of using hardcoded strings
ensures consistent role names throughout the application
and reduces the risk of authorization errors caused by typos.
"""


# ============================================================
# Account Roles
# ============================================================

CUSTOMER = "customer"
RESTAURANT_OWNER = "restaurant_owner"
ADMIN = "admin"
DRIVER = "driver"
