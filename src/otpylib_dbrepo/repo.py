# otpylib_dbrepo/repo.py

"""
Repo class for otpylib-dbrepo.

Provides the main repository interface that users instantiate.
Each Repo instance manages its own RepoServer and connection pool.

FIXED: Transaction support that actually works by storing transaction
connection in the Repo instance and bypassing gen_server during transactions.
"""

from typing import Optional, Any
from otpylib import gen_server
import otpylib_config

from .repo_worker import lifecycle
from .repo_worker.data import RepoRPC


class Repo:
    """
    Repository class.
    
    Usage:
        MainRepo = dbrepo.Repo(
            otp_app="my_app",
            config_path="my_app.MainRepo"
        )
        
        await MainRepo.start()
        user = await MainRepo.get(User, 1)
    """
    
    # Global registry of all repos
    _registry = {}
    
    def __init__(self, otp_app: str, config_path: str, name: Optional[str] = None):
        """
        Initialize a Repo instance.
        
        Args:
            otp_app: OTP application name
            config_path: Path in otpylib_config (e.g., "my_app.MainRepo")
            name: Optional name for the repo (defaults to last part of config_path)
        """
        self.otp_app = otp_app
        self.config_path = config_path
        self.name = name or config_path.split('.')[-1]
        
        # Store config for lifecycle
        self._config = {
            'otp_app': otp_app,
            'config_path': config_path,
        }
        
        # Track if started
        self._started = False
        self._supervisor_pid = None
        
        # Transaction state
        self._transaction_conn = None  # Stores connection during transaction
        self._adapter = None  # Stores adapter instance
        self._pool_name = None  # Stores pool name
        
        # Register this repo
        Repo._registry[self.name] = self
    
    async def start(self) -> str:
        """
        Start the repository.
        
        This:
        1. Resolves all schema foreign key relations
        2. Starts the RepoServer gen_server
        3. Starts the connection pool
        
        Returns:
            Supervisor PID
        """
        if self._started:
            raise RuntimeError(f"Repo {self.name} already started")
        
        # Import Schema metaclass to trigger relation resolution
        from .schema import Schema
        Schema.resolve_relations(repo=self)
        
        # Start lifecycle (RepoServer + pool)
        sup_pid = await lifecycle.start()
        
        self._supervisor_pid = sup_pid
        self._started = True
        
        adapter_type = await otpylib_config.Config.get("db.repo.adapter", "sqlite")
        config = {
            'host': await otpylib_config.Config.get("db.repo.host", "localhost"),
            'port': await otpylib_config.Config.get("db.repo.port", 5432),
            'database': await otpylib_config.Config.get("db.repo.database", "myapp"),
            'user': await otpylib_config.Config.get("db.repo.user", "postgres"),
            'password': await otpylib_config.Config.get("db.repo.password", ""),
        }
        
        # Create adapter instance
        if adapter_type == 'sqlite':
            from .adapters.sqlite import SQLiteAdapter
            self._adapter = SQLiteAdapter(config)
        elif adapter_type == 'postgres':
            from .adapters.postgres import PostgresAdapter
            self._adapter = PostgresAdapter(config)
        elif adapter_type == 'mysql':
            from .adapters.mysql import MySQLAdapter
            self._adapter = MySQLAdapter(config)
        else:
            raise ValueError(f"Unknown adapter type: {adapter_type}")
        
        self._pool_name = await otpylib_config.Config.get("db.repo.pool_name", "main_pool")
        
        print(f"[Repo:{self.name}] Started with supervisor {sup_pid}")
        return sup_pid
    
    async def stop(self, reason: str = "shutdown") -> None:
        """
        Stop the repository.
        
        Args:
            reason: Reason for stopping
        """
        if not self._started:
            return
        
        await lifecycle.stop(self._supervisor_pid, reason)
        
        self._started = False
        self._supervisor_pid = None
        
        print(f"[Repo:{self.name}] Stopped")
    
    # =========================================================================
    # Query Operations
    # =========================================================================
    
    async def get(self, schema: type, record_id: Any) -> Optional[Any]:
        """
        Get a record by primary key.
        
        Args:
            schema: Schema class
            record_id: Primary key value
        
        Returns:
            Schema instance or None if not found
        """
        self._ensure_started()
        
        # Check if we're in a transaction
        if self._transaction_conn is not None:
            # Direct call to core, bypassing gen_server
            from .repo_worker import core
            result = await core.get_direct(
                self._adapter,
                self._transaction_conn,
                schema,
                record_id
            )
            return result
        else:
            # Normal RPC path
            result = await gen_server.call("repo_server", (RepoRPC.GET, schema, record_id))
            return result
    
    async def all(self, query: Any) -> list:
        """
        Get all records matching a query.
        
        Args:
            query: Query object
        
        Returns:
            List of schema instances
        """
        self._ensure_started()
        
        # Check if we're in a transaction
        if self._transaction_conn is not None:
            # Direct call to core, bypassing gen_server
            from .repo_worker import core
            result = await core.all_direct(
                self._adapter,
                self._transaction_conn,
                query
            )
            return result
        else:
            # Normal RPC path
            result = await gen_server.call("repo_server", (RepoRPC.ALL, query))
            return result
    
    async def insert(self, changeset: Any) -> dict:
        """
        Insert a new record.
        
        Args:
            changeset: Changeset with data to insert
        
        Returns:
            Schema instance on success, or error dict
        """
        self._ensure_started()
        
        # Check if we're in a transaction
        if self._transaction_conn is not None:
            # Direct call to core, bypassing gen_server
            from .repo_worker import core
            result = await core.insert_direct(
                self._adapter,
                self._transaction_conn,
                changeset
            )
            return result
        else:
            # Normal RPC path
            result = await gen_server.call("repo_server", (RepoRPC.INSERT, changeset))
            return result
    
    async def update(self, changeset: Any) -> dict:
        """
        Update an existing record.
        
        Args:
            changeset: Changeset with updates
        
        Returns:
            Updated schema instance on success, or error dict
        """
        self._ensure_started()
        
        # Check if we're in a transaction
        if self._transaction_conn is not None:
            # Direct call to core, bypassing gen_server
            from .repo_worker import core
            result = await core.update_direct(
                self._adapter,
                self._transaction_conn,
                changeset
            )
            return result
        else:
            # Normal RPC path
            result = await gen_server.call("repo_server", (RepoRPC.UPDATE, changeset))
            return result
    
    async def delete(self, record: Any) -> dict:
        """
        Delete a record.
        
        Args:
            record: Schema instance to delete
        
        Returns:
            Success dict
        """
        self._ensure_started()
        
        # Check if we're in a transaction
        if self._transaction_conn is not None:
            # Direct call to core, bypassing gen_server
            from .repo_worker import core
            result = await core.delete_direct(
                self._adapter,
                self._transaction_conn,
                record
            )
            return result
        else:
            # Normal RPC path
            result = await gen_server.call("repo_server", (RepoRPC.DELETE, record))
            return result
    
    async def transaction(self, func: Any) -> Any:
        """
        Execute operations in a transaction.
        
        Args:
            func: Async function to execute in transaction context
        
        Returns:
            Result of func on success, or error dict
        """
        self._ensure_started()
        
        # Call the transaction handler, passing self so it can set _transaction_conn
        result = await gen_server.call(
            "repo_server",
            (RepoRPC.TRANSACTION, func, self)
        )
        return result
    
    # =========================================================================
    # Migration Operations
    # =========================================================================
    
    async def migrate(self, version: Optional[str] = None, steps: Optional[int] = None) -> None:
        """
        Run migrations.
        
        Args:
            version: Optional specific version to migrate to
            steps: Optional number of steps to migrate
        """
        self._ensure_started()
        # TODO: Implement migration runner
        raise NotImplementedError("Migrations not yet implemented")
    
    async def rollback(self, version: Optional[str] = None, steps: int = 1) -> None:
        """
        Rollback migrations.
        
        Args:
            version: Optional specific version to rollback to
            steps: Number of steps to rollback (default: 1)
        """
        self._ensure_started()
        # TODO: Implement migration rollback
        raise NotImplementedError("Migration rollback not yet implemented")
    
    async def migration_status(self) -> list:
        """
        Get migration status.
        
        Returns:
            List of migration info dicts
        """
        self._ensure_started()
        # TODO: Implement migration status
        raise NotImplementedError("Migration status not yet implemented")
    
    # =========================================================================
    # Helper Methods
    # =========================================================================
    
    def _ensure_started(self):
        """Ensure the repo has been started."""
        if not self._started:
            raise RuntimeError(
                f"Repo {self.name} not started. Call await {self.name}.start() first."
            )
    
    @classmethod
    def get_repo(cls, name: str) -> 'Repo':
        """
        Get a repo by name from the registry.
        
        Args:
            name: Repo name
        
        Returns:
            Repo instance
        """
        if name not in cls._registry:
            raise ValueError(f"Repo '{name}' not found in registry")
        return cls._registry[name]
