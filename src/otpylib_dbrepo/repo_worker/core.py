# otpylib_dbrepo/repo_worker/core.py

"""
Core business logic for repo_worker.

Pure functions for database operations.
All functions are stateless and return results.

FIXED: _direct operations now raise exceptions on errors instead of returning error dicts
This allows transaction() to properly catch failures and rollback.
"""

from typing import Any, Optional
import contextvars
from otpylib import gen_server
from otpylib_pool import Pool
from .data import RepoStats, RepoServerState
from . import atoms


# =============================================================================
# Custom Exceptions
# =============================================================================

class RepoError(Exception):
    """Base exception for repo operations."""
    pass


class ValidationError(RepoError):
    """Raised when changeset validation fails."""
    def __init__(self, errors: dict):
        self.errors = errors
        super().__init__(f"Validation failed: {errors}")


class DatabaseError(RepoError):
    """Raised when database operation fails."""
    pass


# =============================================================================
# Transaction Context
# =============================================================================

# Context variable to track if we're inside a transaction
# Stores the connection when in a transaction, None otherwise
_current_transaction = contextvars.ContextVar('transaction_conn', default=None)


# =============================================================================
# Database Operations (Pure Functions)
# =============================================================================

async def get(adapter: Any, pool_name: str, schema: type, record_id: Any) -> Optional[Any]:
    """
    Get record by primary key.
    
    Args:
        adapter: Database adapter instance
        pool_name: Connection pool manager name (base name, _manager will be appended)
        schema: Schema class
        record_id: Primary key value
    
    Returns:
        Schema instance or None if not found
    """
    # Normal path - checkout from pool
    pool_manager = f"{pool_name}_manager"
    
    async with Pool.transaction(pool_manager) as conn_pid:
        conn = await gen_server.call(conn_pid, 'get_connection')
        sql, params = adapter.build_get(schema, record_id)
        rows = await adapter.execute_query(conn, sql, params)
        
        if not rows:
            return None
        return schema._from_row(rows[0])


async def all(adapter: Any, pool_name: str, query: Any) -> list:
    """
    Get all records matching query.
    
    Args:
        adapter: Database adapter instance
        pool_name: Connection pool manager name (base name, _manager will be appended)
        query: Query object
    
    Returns:
        List of schema instances
    """
    # Normal path - checkout from pool
    pool_manager = f"{pool_name}_manager"
    
    async with Pool.transaction(pool_manager) as conn_pid:
        conn = await gen_server.call(conn_pid, 'get_connection')
        sql, params = adapter.build_select(query)
        rows = await adapter.execute_query(conn, sql, params)
        return [query.schema._from_row(row) for row in rows]


async def insert(adapter: Any, pool_name: str, changeset: Any) -> dict:
    """
    Insert new record.
    
    Args:
        adapter: Database adapter instance
        pool_name: Connection pool manager name (base name, _manager will be appended)
        changeset: Changeset with data to insert
    
    Returns:
        Schema instance on success, or error dict
    """
    # Validate changeset
    if not changeset.valid:
        return {atoms.ERROR: changeset.errors}
    
    # Normal path - checkout from pool
    pool_manager = f"{pool_name}_manager"
    
    async with Pool.transaction(pool_manager) as conn_pid:
        conn = await gen_server.call(conn_pid, 'get_connection')
        sql, params = adapter.build_insert(changeset)
        rows = await adapter.execute_query(conn, sql, params)
        
        if not rows:
            return {atoms.ERROR: 'insert_failed'}
        
        return changeset.schema._from_row(rows[0])


async def update(adapter: Any, pool_name: str, changeset: Any) -> dict:
    """
    Update existing record.
    
    Args:
        adapter: Database adapter instance
        pool_name: Connection pool manager name (base name, _manager will be appended)
        changeset: Changeset with updates
    
    Returns:
        Updated schema instance on success, or error dict
    """
    # Validate changeset
    if not changeset.valid:
        return {atoms.ERROR: changeset.errors}
    
    # Normal path - checkout from pool
    pool_manager = f"{pool_name}_manager"
    
    async with Pool.transaction(pool_manager) as conn_pid:
        conn = await gen_server.call(conn_pid, 'get_connection')
        sql, params = adapter.build_update(changeset)
        rows = await adapter.execute_query(conn, sql, params)
        
        if not rows:
            return {atoms.ERROR: 'update_failed'}
        
        return changeset.schema._from_row(rows[0])


async def delete(adapter: Any, pool_name: str, record: Any) -> dict:
    """
    Delete record.
    
    Args:
        adapter: Database adapter instance
        pool_name: Connection pool manager name (base name, _manager will be appended)
        record: Schema instance to delete
    
    Returns:
        Success dict
    """
    # Normal path - checkout from pool
    pool_manager = f"{pool_name}_manager"
    
    async with Pool.transaction(pool_manager) as conn_pid:
        conn = await gen_server.call(conn_pid, 'get_connection')
        sql, params = adapter.build_delete(record)
        await adapter.execute_command(conn, sql, params)
        return {atoms.OK: True, 'deleted': True}


async def transaction(adapter: Any, pool_name: str, func: Any, repo: Any) -> dict:
    """
    Execute operations in transaction.
    
    FIXED: 
    1. Stores connection in repo instance so nested operations can use it
    2. Disables autocommit mode for aiosqlite connections
    
    Args:
        adapter: Database adapter instance
        pool_name: Connection pool manager name (base name, _manager will be appended)
        func: Async function to execute in transaction (no arguments)
        repo: Repo instance (to store connection)
    
    Returns:
        Result of func on success, or error dict
    
    Example:
        async def create_user_with_posts():
            user = await MainRepo.insert(User.changeset({...}))
            post = await MainRepo.insert(Post.changeset({...}))
            return {'user': user, 'post': post}
        
        result = await MainRepo.transaction(create_user_with_posts)
    """
    pool_manager = f"{pool_name}_manager"
    
    async with Pool.transaction(pool_manager) as conn_pid:
        # Get the actual connection object
        conn = await gen_server.call(conn_pid, 'get_connection')
        
        # CRITICAL FIX: Disable autocommit mode for aiosqlite
        # aiosqlite connections with isolation_level=None are in autocommit mode
        # and cannot participate in transactions
        original_isolation = None
        if hasattr(conn, 'isolation_level'):
            original_isolation = conn.isolation_level
            if conn.isolation_level is None:
                conn.isolation_level = "DEFERRED"
                print("[Transaction] Disabled autocommit (isolation_level: None → DEFERRED)")
        
        try:
            # Begin transaction
            await conn.execute("BEGIN")
            print(f"[Transaction] Started transaction")
            
            # Store connection in repo instance
            # This allows nested operations to bypass gen_server
            repo._transaction_conn = conn
            
            try:
                # Execute user function (no args - they use repo methods)
                result = await func()
                
                # Commit transaction
                await conn.commit()
                print(f"[Transaction] Committed transaction")
                
                return {atoms.OK: result}
                
            finally:
                # Always clear transaction connection
                repo._transaction_conn = None
        
        except Exception as e:
            # Rollback on error
            print(f"[Transaction] Error: {e}, rolling back")
            try:
                await conn.rollback()
                print(f"[Transaction] Rolled back transaction")
            except Exception as rollback_error:
                print(f"[Transaction] Rollback failed: {rollback_error}")
            
            return {atoms.ERROR: str(e), 'type': type(e).__name__}
        
        finally:
            # Restore original isolation level if we changed it
            if original_isolation is not None and hasattr(conn, 'isolation_level'):
                conn.isolation_level = original_isolation


# =============================================================================
# Direct Operations (for use during transactions)
# FIXED: Now raise exceptions instead of returning error dicts
# =============================================================================

async def get_direct(adapter: Any, conn: Any, schema: type, record_id: Any) -> Optional[Any]:
    """
    Get record by primary key using a specific connection.
    
    Used during transactions to bypass gen_server and pool checkout.
    
    Args:
        adapter: Database adapter instance
        conn: Database connection
        schema: Schema class
        record_id: Primary key value
    
    Returns:
        Schema instance or None if not found
    
    Raises:
        DatabaseError: If query execution fails
    """
    try:
        sql, params = adapter.build_get(schema, record_id)
        rows = await adapter.execute_query(conn, sql, params)
        
        if not rows:
            return None
        return schema._from_row(rows[0])
    except Exception as e:
        raise DatabaseError(f"Failed to get record: {e}") from e


async def all_direct(adapter: Any, conn: Any, query: Any) -> list:
    """
    Get all records matching query using a specific connection.
    
    Args:
        adapter: Database adapter instance
        conn: Database connection
        query: Query object
    
    Returns:
        List of schema instances
    
    Raises:
        DatabaseError: If query execution fails
    """
    try:
        sql, params = adapter.build_select(query)
        rows = await adapter.execute_query(conn, sql, params)
        return [query.schema._from_row(row) for row in rows]
    except Exception as e:
        raise DatabaseError(f"Failed to execute query: {e}") from e


async def insert_direct(adapter: Any, conn: Any, changeset: Any) -> Any:
    """
    Insert new record using a specific connection.
    
    FIXED: Now raises exceptions on errors instead of returning error dicts.
    
    Args:
        adapter: Database adapter instance
        conn: Database connection
        changeset: Changeset with data to insert
    
    Returns:
        Schema instance on success
    
    Raises:
        ValidationError: If changeset validation fails
        DatabaseError: If insert operation fails
    """
    # Validate changeset - RAISE on validation error
    if not changeset.valid:
        raise ValidationError(changeset.errors)
    
    try:
        sql, params = adapter.build_insert(changeset)
        rows = await adapter.execute_query(conn, sql, params)
        
        if not rows:
            raise DatabaseError('Insert operation returned no rows')
        
        return changeset.schema._from_row(rows[0])
    except ValidationError:
        # Re-raise validation errors as-is
        raise
    except Exception as e:
        # Wrap database errors
        raise DatabaseError(f"Failed to insert record: {e}") from e


async def update_direct(adapter: Any, conn: Any, changeset: Any) -> Any:
    """
    Update existing record using a specific connection.
    
    FIXED: Now raises exceptions on errors instead of returning error dicts.
    
    Args:
        adapter: Database adapter instance
        conn: Database connection
        changeset: Changeset with updates
    
    Returns:
        Updated schema instance on success
    
    Raises:
        ValidationError: If changeset validation fails
        DatabaseError: If update operation fails
    """
    # Validate changeset - RAISE on validation error
    if not changeset.valid:
        raise ValidationError(changeset.errors)
    
    try:
        sql, params = adapter.build_update(changeset)
        rows = await adapter.execute_query(conn, sql, params)
        
        if not rows:
            raise DatabaseError('Update operation returned no rows')
        
        return changeset.schema._from_row(rows[0])
    except ValidationError:
        # Re-raise validation errors as-is
        raise
    except Exception as e:
        # Wrap database errors
        raise DatabaseError(f"Failed to update record: {e}") from e


async def delete_direct(adapter: Any, conn: Any, record: Any) -> dict:
    """
    Delete record using a specific connection.
    
    FIXED: Now raises exceptions on errors instead of returning error dicts.
    
    Args:
        adapter: Database adapter instance
        conn: Database connection
        record: Schema instance to delete
    
    Returns:
        Success dict
    
    Raises:
        DatabaseError: If delete operation fails
    """
    try:
        sql, params = adapter.build_delete(record)
        await adapter.execute_command(conn, sql, params)
        return {atoms.OK: True, 'deleted': True}
    except Exception as e:
        raise DatabaseError(f"Failed to delete record: {e}") from e


# =============================================================================
# State Manipulation (Pure Functions)
# =============================================================================

def increment_stat(stats: RepoStats, key: str) -> RepoStats:
    """
    Create new RepoStats with incremented counter.
    
    Pure function - does not modify input.
    
    Args:
        stats: Current stats
        key: Counter to increment
    
    Returns:
        New RepoStats instance
    """
    match key:
        case 'queries_executed':
            return RepoStats(
                queries_executed=stats.queries_executed + 1,
                transactions_completed=stats.transactions_completed,
                errors=stats.errors,
                inserts=stats.inserts,
                updates=stats.updates,
                deletes=stats.deletes,
                selects=stats.selects,
            )
        case 'transactions_completed':
            return RepoStats(
                queries_executed=stats.queries_executed,
                transactions_completed=stats.transactions_completed + 1,
                errors=stats.errors,
                inserts=stats.inserts,
                updates=stats.updates,
                deletes=stats.deletes,
                selects=stats.selects,
            )
        case 'errors':
            return RepoStats(
                queries_executed=stats.queries_executed,
                transactions_completed=stats.transactions_completed,
                errors=stats.errors + 1,
                inserts=stats.inserts,
                updates=stats.updates,
                deletes=stats.deletes,
                selects=stats.selects,
            )
        case 'inserts':
            return RepoStats(
                queries_executed=stats.queries_executed,
                transactions_completed=stats.transactions_completed,
                errors=stats.errors,
                inserts=stats.inserts + 1,
                updates=stats.updates,
                deletes=stats.deletes,
                selects=stats.selects,
            )
        case 'updates':
            return RepoStats(
                queries_executed=stats.queries_executed,
                transactions_completed=stats.transactions_completed,
                errors=stats.errors,
                inserts=stats.inserts,
                updates=stats.updates + 1,
                deletes=stats.deletes,
                selects=stats.selects,
            )
        case 'deletes':
            return RepoStats(
                queries_executed=stats.queries_executed,
                transactions_completed=stats.transactions_completed,
                errors=stats.errors,
                inserts=stats.inserts,
                updates=stats.updates,
                deletes=stats.deletes + 1,
                selects=stats.selects,
            )
        case 'selects':
            return RepoStats(
                queries_executed=stats.queries_executed,
                transactions_completed=stats.transactions_completed,
                errors=stats.errors,
                inserts=stats.inserts,
                updates=stats.updates,
                deletes=stats.deletes,
                selects=stats.selects + 1,
            )
        case _:
            return stats


def increment_multiple_stats(stats: RepoStats, keys: list[str]) -> RepoStats:
    """
    Create new RepoStats with multiple counters incremented.
    
    Pure function - does not modify input.
    
    Args:
        stats: Current stats
        keys: List of counters to increment
    
    Returns:
        New RepoStats instance
    """
    new_stats = stats
    for key in keys:
        new_stats = increment_stat(new_stats, key)
    return new_stats


def reset_stats() -> RepoStats:
    """
    Create fresh RepoStats with all counters at zero.
    
    Returns:
        New RepoStats instance
    """
    return RepoStats()


def update_state_stats(state: RepoServerState, keys: list[str]) -> RepoServerState:
    """
    Create new state with updated statistics.
    
    Pure function - does not modify input.
    
    Args:
        state: Current state
        keys: List of stat counters to increment
    
    Returns:
        New RepoServerState instance
    """
    new_stats = increment_multiple_stats(state.stats, keys)
    
    return RepoServerState(
        adapter_type=state.adapter_type,
        pool_name=state.pool_name,
        config_path=state.config_path,
        config=state.config,
        stats=new_stats,
        started_at=state.started_at,
    )


def update_state_config(state: RepoServerState, key: str, value: Any) -> RepoServerState:
    """
    Create new state with updated config value.
    
    Pure function - does not modify input.
    
    Args:
        state: Current state
        key: Config key to update
        value: New value
    
    Returns:
        New RepoServerState instance
    """
    new_config = {**state.config, key: value}
    
    return RepoServerState(
        adapter_type=state.adapter_type,
        pool_name=state.pool_name,
        config_path=state.config_path,
        config=new_config,
        stats=state.stats,
        started_at=state.started_at,
    )


def reset_state_stats(state: RepoServerState) -> RepoServerState:
    """
    Create new state with reset statistics.
    
    Pure function - does not modify input.
    
    Args:
        state: Current state
    
    Returns:
        New RepoServerState instance with fresh stats
    """
    return RepoServerState(
        adapter_type=state.adapter_type,
        pool_name=state.pool_name,
        config_path=state.config_path,
        config=state.config,
        stats=RepoStats(),
        started_at=state.started_at,
    )
