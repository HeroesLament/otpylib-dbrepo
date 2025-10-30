# otpylib_dbrepo/repo_worker/data.py

"""
Data structures for repo_worker.

Defines the state dataclass and RPC message definitions - pure data only.
"""

from dataclasses import dataclass, field
from typing import Any, Dict
from datetime import datetime
from . import atoms


# =============================================================================
# State Data
# =============================================================================

@dataclass
class RepoStats:
    """Statistics for repository operations - pure data."""
    queries_executed: int = 0
    transactions_completed: int = 0
    errors: int = 0
    inserts: int = 0
    updates: int = 0
    deletes: int = 0
    selects: int = 0


@dataclass
class RepoServerState:
    """
    State for RepoServer gen_server - pure data only.
    
    Attributes:
        adapter_type: Adapter type atom (POSTGRES, MYSQL, SQLITE)
        pool_name: Name of connection pool manager
        config_path: Config path in otpylib_config (e.g., 'app.MainRepo')
        config: Runtime configuration dict
        stats: Runtime statistics
        started_at: Timestamp when server started
    """
    adapter_type: Any  # Atom: POSTGRES, MYSQL, SQLITE
    pool_name: str
    config_path: str
    config: Dict[str, Any]
    stats: RepoStats = field(default_factory=RepoStats)
    started_at: datetime = field(default_factory=datetime.now)


# =============================================================================
# RPC Call Definitions (atom-based discriminators)
# =============================================================================

class RepoRPC:
    """
    RPC call definitions for RepoServer GenServer.
    
    All operations use atoms as discriminators for pattern matching.
    """
    
    # Query operations (handle_call)
    GET = atoms.GET              # (GET, schema, record_id) -> schema instance or None
    ALL = atoms.ALL              # (ALL, query) -> list of schema instances
    INSERT = atoms.INSERT        # (INSERT, changeset) -> schema instance or error
    UPDATE = atoms.UPDATE        # (UPDATE, changeset) -> schema instance or error
    DELETE = atoms.DELETE        # (DELETE, record) -> success dict
    TRANSACTION = atoms.TRANSACTION  # (TRANSACTION, func) -> result or error
    
    # Administrative operations (handle_call)
    STATS = atoms.STATS          # (STATS,) -> stats dict
    PING = atoms.PING            # (PING,) -> pong response
    
    # Cast operations (handle_cast)
    RESET_STATS = atoms.RESET_STATS  # (RESET_STATS,) -> no reply
    
    # Info messages (handle_info)
    CONFIG_UPDATE = atoms.CONFIG_UPDATE  # (CONFIG_UPDATE, path, old, new) -> no reply
    POOL_STATUS = atoms.POOL_STATUS      # (POOL_STATUS, status) -> no reply
    
    # Response atoms
    OK = atoms.OK
    ERROR = atoms.ERROR


# =============================================================================
# Adapter Type Constants
# =============================================================================

class AdapterType:
    """Adapter type atoms."""
    POSTGRES = atoms.POSTGRES
    MYSQL = atoms.MYSQL
    SQLITE = atoms.SQLITE


# =============================================================================
# Transaction State Constants
# =============================================================================

class TransactionState:
    """Transaction state atoms (for future gen_statem implementation)."""
    BEGIN = atoms.TRANSACTION_BEGIN
    COMMIT = atoms.TRANSACTION_COMMIT
    ROLLBACK = atoms.TRANSACTION_ROLLBACK
