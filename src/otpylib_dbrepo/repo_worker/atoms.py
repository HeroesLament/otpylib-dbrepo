# otpylib_dbrepo/repo_worker/atoms.py

"""
Atoms for repo_worker domain.

Defines all atoms used in the repo worker system for message discrimination.
"""

from otpylib import atom

# ============================================================================
# Message Type Atoms (for discriminating incoming messages)
# ============================================================================

# Query operations
GET = atom.ensure("get")
ALL = atom.ensure("all")
INSERT = atom.ensure("insert")
UPDATE = atom.ensure("update")
DELETE = atom.ensure("delete")
TRANSACTION = atom.ensure("transaction")

# Administrative operations
STATS = atom.ensure("stats")
PING = atom.ensure("ping")
RESET_STATS = atom.ensure("reset_stats")
CONFIG_UPDATE = atom.ensure("config_update")

# Pool-related
POOL_STATUS = atom.ensure("pool_status")
CONNECTION_ERROR = atom.ensure("connection_error")

# Transaction states (if we use gen_statem)
TRANSACTION_BEGIN = atom.ensure("transaction_begin")
TRANSACTION_COMMIT = atom.ensure("transaction_commit")
TRANSACTION_ROLLBACK = atom.ensure("transaction_rollback")

# Adapter types
POSTGRES = atom.ensure("postgres")
MYSQL = atom.ensure("mysql")
SQLITE = atom.ensure("sqlite")

# Status atoms
OK = atom.ensure("ok")
ERROR = atom.ensure("error")