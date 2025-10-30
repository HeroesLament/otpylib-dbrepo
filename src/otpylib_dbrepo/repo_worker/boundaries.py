# otpylib_dbrepo/repo_worker/boundaries.py

"""
Boundary layer for repo_worker.

Defines the RepoServer gen_server and ConnectionWorker gen_server.
RepoServer handles high-level repository operations.
ConnectionWorker manages individual database connections for pooling.
"""

from typing import Any, TYPE_CHECKING, Union
import asyncio
from otpylib.module import OTPModule, GEN_SERVER
from otpylib.gen_server.data import Reply, NoReply
from otpylib import process
import otpylib_config
from .data import RepoServerState, RepoStats, RepoRPC, AdapterType
from . import core
from . import atoms

# Type checking imports - only used by IDE/mypy, not at runtime
if TYPE_CHECKING:
    import asyncpg
    import aiomysql
    import aiosqlite


# =============================================================================
# Database Adapter Availability Check
# =============================================================================

# Check for asyncpg (PostgreSQL)
try:
    import asyncpg
    ASYNCPG_AVAILABLE = True
except ImportError:
    ASYNCPG_AVAILABLE = False
    asyncpg = None  # type: ignore
    print("[dbrepo] asyncpg not available - PostgreSQL support disabled")

# Check for aiomysql (MySQL)
try:
    import aiomysql
    AIOMYSQL_AVAILABLE = True
except ImportError:
    AIOMYSQL_AVAILABLE = False
    aiomysql = None  # type: ignore
    print("[dbrepo] aiomysql not available - MySQL support disabled")

# Check for aiosqlite (SQLite)
try:
    import aiosqlite
    AIOSQLITE_AVAILABLE = True
except ImportError:
    AIOSQLITE_AVAILABLE = False
    aiosqlite = None  # type: ignore
    print("[dbrepo] aiosqlite not available - SQLite support disabled")


# =============================================================================
# RepoServer - Main Repository Gen_Server
# =============================================================================

class RepoServer(metaclass=OTPModule, behavior=GEN_SERVER, version="1.0.0"):
    """
    Repository gen_server.
    
    The boundary between the OTP world and database operations.
    State is RepoServerState dataclass (used directly).
    Reads configuration from otpylib_config at startup and subscribes to changes.
    """
    
    # =========================================================================
    # Required Gen_Server Callbacks
    # =========================================================================
    
    async def init(self, args) -> RepoServerState:
        """
        Initialize repository server.
        
        Reads all configuration from otpylib_config.
        
        Returns:
            Initial state as RepoServerState dataclass
        """
        # Read configuration from otpylib_config
        config_path = "db.repo"
        
        host = await otpylib_config.Config.get(f"{config_path}.host", "localhost")
        port = await otpylib_config.Config.get(f"{config_path}.port", 5432)
        database = await otpylib_config.Config.get(f"{config_path}.database", "myapp")
        user = await otpylib_config.Config.get(f"{config_path}.user", "postgres")
        password = await otpylib_config.Config.get(f"{config_path}.password", "secret")
        adapter = await otpylib_config.Config.get(f"{config_path}.adapter", "postgres")
        pool_name = await otpylib_config.Config.get(f"{config_path}.pool_name", "default_pool")
        
        # Subscribe to configuration changes
        my_pid = process.self()
        
        async def config_change_handler(subscriber_pid, path: str, old_value, new_value):
            """Handle config changes - send to self as info message."""
            await process.send(my_pid, (RepoRPC.CONFIG_UPDATE, path, old_value, new_value))
        
        await otpylib_config.Config.subscribe(
            f"{config_path}.*",
            config_change_handler,
            my_pid
        )
        
        # Determine adapter type atom and check availability
        match adapter:
            case 'postgres':
                if not ASYNCPG_AVAILABLE:
                    raise RuntimeError(
                        "PostgreSQL adapter requested but asyncpg not installed. "
                        "Install with: pip install asyncpg"
                    )
                adapter_type = AdapterType.POSTGRES
            case 'mysql':
                if not AIOMYSQL_AVAILABLE:
                    raise RuntimeError(
                        "MySQL adapter requested but aiomysql not installed. "
                        "Install with: pip install aiomysql"
                    )
                adapter_type = AdapterType.MYSQL
            case 'sqlite':
                if not AIOSQLITE_AVAILABLE:
                    raise RuntimeError(
                        "SQLite adapter requested but aiosqlite not installed. "
                        "Install with: pip install aiosqlite"
                    )
                adapter_type = AdapterType.SQLITE
            case _:
                adapter_type = AdapterType.POSTGRES  # default
        
        # Create initial state
        state = RepoServerState(
            adapter_type=adapter_type,
            pool_name=pool_name,
            config_path=config_path,
            config={
                'host': host,
                'port': port,
                'database': database,
                'user': user,
                'password': password,
                'adapter': adapter,
            },
            stats=RepoStats(),
        )
        
        print(f"[RepoServer] Initialized with adapter={adapter}, pool={pool_name}")
        print(f"[RepoServer] Config: host={host}, database={database}")
        
        return state
    
    async def handle_call(self, request: tuple, from_pid: Any, state: RepoServerState):
        """
        Handle synchronous database operations.
        
        Uses atom-based message discrimination via RepoRPC.
        Message format: (ATOM, *args)
        """
        try:
            # Load adapter for this operation
            adapter = self._load_adapter(state.adapter_type, state.config)
            pool_name = state.pool_name
            
            # Match on message structure
            match request:
                case (subject, schema, record_id) if subject == RepoRPC.GET:
                    result = await core.get(adapter, pool_name, schema, record_id)
                    new_state = core.update_state_stats(state, ['selects', 'queries_executed'])
                    return (Reply(result), new_state)
                
                case (subject, query) if subject == RepoRPC.ALL:
                    result = await core.all(adapter, pool_name, query)
                    new_state = core.update_state_stats(state, ['selects', 'queries_executed'])
                    return (Reply(result), new_state)
                
                case (subject, changeset) if subject == RepoRPC.INSERT:
                    result = await core.insert(adapter, pool_name, changeset)
                    new_state = core.update_state_stats(state, ['inserts', 'queries_executed'])
                    return (Reply(result), new_state)
                
                case (subject, changeset) if subject == RepoRPC.UPDATE:
                    result = await core.update(adapter, pool_name, changeset)
                    new_state = core.update_state_stats(state, ['updates', 'queries_executed'])
                    return (Reply(result), new_state)
                
                case (subject, record) if subject == RepoRPC.DELETE:
                    result = await core.delete(adapter, pool_name, record)
                    new_state = core.update_state_stats(state, ['deletes', 'queries_executed'])
                    return (Reply(result), new_state)
                
                case (subject, func, repo) if subject == RepoRPC.TRANSACTION:
                    result = await core.transaction(adapter, pool_name, func, repo)
                    new_state = core.update_state_stats(state, ['transactions_completed'])
                    return (Reply(result), new_state)
                
                case (subject,) if subject == RepoRPC.STATS:
                    stats_dict = {
                        'queries_executed': state.stats.queries_executed,
                        'transactions_completed': state.stats.transactions_completed,
                        'errors': state.stats.errors,
                        'inserts': state.stats.inserts,
                        'updates': state.stats.updates,
                        'deletes': state.stats.deletes,
                        'selects': state.stats.selects,
                    }
                    return (Reply(stats_dict), state)
                
                case (subject,) if subject == RepoRPC.PING:
                    result = {
                        RepoRPC.OK: True,
                        'adapter': state.adapter_type.name if hasattr(state.adapter_type, 'name') else str(state.adapter_type),
                        'pool': pool_name,
                    }
                    return (Reply(result), state)
                
                case _:
                    error = {RepoRPC.ERROR: 'unknown_request', 'request': str(request)}
                    new_state = core.update_state_stats(state, ['errors'])
                    return (Reply(error), new_state)
        
        except Exception as e:
            print(f"[RepoServer] Error handling request {request}: {e}")
            import traceback
            traceback.print_exc()
            
            error = {RepoRPC.ERROR: str(e), 'type': type(e).__name__}
            new_state = core.update_state_stats(state, ['errors'])
            return (Reply(error), new_state)
    
    async def handle_cast(self, message: Any, state: RepoServerState):
        """
        Handle asynchronous messages.
        
        Supported casts:
        - (RESET_STATS,): Reset statistics counters
        """
        match message:
            case (subject,) if subject == RepoRPC.RESET_STATS:
                print("[RepoServer] Resetting statistics")
                new_state = core.reset_state_stats(state)
                return (NoReply(), new_state)
            
            case _:
                print(f"[RepoServer] Unknown cast: {message}")
                return (NoReply(), state)
    
    async def handle_info(self, message: Any, state: RepoServerState):
        """
        Handle info messages.
        
        Supported info messages:
        - ('DOWN', pid, reason): Monitored process death
        - (CONFIG_UPDATE, path, old_value, new_value): Config change notification
        """
        match message:
            case ('DOWN', pid, reason):
                print(f"[RepoServer] Process {pid} died: {reason}")
                return (NoReply(), state)
            
            case (subject, path, old_value, new_value) if subject == RepoRPC.CONFIG_UPDATE:
                print(f"[RepoServer] Config changed: {path} = {new_value}")
                
                # Extract the config key from the path
                config_key = path.split('.')[-1]
                
                # Update config using core function
                new_state = core.update_state_config(state, config_key, new_value)
                
                return (NoReply(), new_state)
            
            case _:
                print(f"[RepoServer] Unknown info: {message}")
                return (NoReply(), state)
    
    async def terminate(self, reason: Any, state: RepoServerState):
        """Cleanup on termination."""
        print(f"[RepoServer] Terminating. Reason: {reason}")
        print(f"[RepoServer] Final stats: queries={state.stats.queries_executed}, errors={state.stats.errors}")
        print("[RepoServer] Terminated successfully")
    
    # =========================================================================
    # Helper Methods
    # =========================================================================
    
    def _load_adapter(self, adapter_type, config: dict):
        """Load database adapter."""
        match adapter_type:
            case t if t == AdapterType.POSTGRES:
                from ..adapters.postgres import PostgresAdapter
                return PostgresAdapter(config)
            case t if t == AdapterType.MYSQL:
                from ..adapters.mysql import MySQLAdapter
                return MySQLAdapter(config)
            case t if t == AdapterType.SQLITE:
                from ..adapters.sqlite import SQLiteAdapter
                return SQLiteAdapter(config)
            case _:
                raise ValueError(f"Unknown adapter type: {adapter_type}")


# =============================================================================
# ConnectionWorker - Database Connection Gen_Server (for pooling)
# =============================================================================

class ConnectionWorker(metaclass=OTPModule, behavior=GEN_SERVER, version="1.0.0"):
    """
    Database connection worker.
    
    Holds a single database connection and handles queries.
    Managed by otpylib-pool for connection pooling.
    
    State: {'connection': conn, 'adapter': str, 'in_transaction': bool}
    """
    
    async def init(self, config: dict):
        """
        Initialize connection worker.
        
        Args:
            config: Configuration dict containing:
                - adapter: 'postgres', 'mysql', 'sqlite'
                - host, port, database, user, password
        
        Returns:
            State dict with connection
        """
        adapter_name = config.get('adapter', 'postgres')
        
        match adapter_name:
            case 'postgres':
                if not ASYNCPG_AVAILABLE:
                    raise RuntimeError(
                        "PostgreSQL adapter requested but asyncpg not installed. "
                        "Install with: pip install asyncpg"
                    )
                conn = await asyncpg.connect(
                    host=config.get('host', 'localhost'),
                    port=config.get('port', 5432),
                    database=config['database'],
                    user=config['user'],
                    password=config.get('password', ''),
                )
            
            case 'mysql':
                if not AIOMYSQL_AVAILABLE:
                    raise RuntimeError(
                        "MySQL adapter requested but aiomysql not installed. "
                        "Install with: pip install aiomysql"
                    )
                conn = await aiomysql.connect(
                    host=config.get('host', 'localhost'),
                    port=config.get('port', 3306),
                    db=config['database'],
                    user=config['user'],
                    password=config.get('password', ''),
                )
            
            case 'sqlite':
                if not AIOSQLITE_AVAILABLE:
                    raise RuntimeError(
                        "SQLite adapter requested but aiosqlite not installed. "
                        "Install with: pip install aiosqlite"
                    )
                conn = await aiosqlite.connect(config['database'])
            
            case _:
                raise ValueError(f"Unknown adapter: {adapter_name}")
        
        state = {
            'connection': conn,
            'adapter': adapter_name,
            'in_transaction': False,
        }
        
        print(f"[ConnectionWorker] Connected to {adapter_name} database")
        
        return state
    
    async def handle_call(self, request, from_pid, state):
        """
        Handle connection requests.
        
        Supported operations:
        - 'get_connection': Return raw connection
        - ('execute', sql, params): Execute query
        - (TRANSACTION_BEGIN,): Start transaction
        - (TRANSACTION_COMMIT,): Commit transaction
        - (TRANSACTION_ROLLBACK,): Rollback transaction
        """
        conn = state['connection']
        adapter = state['adapter']
        
        match request:
            case 'get_connection':
                # Return the raw connection
                return (Reply(conn), state)
            
            case ('execute', sql, params):
                # Execute query
                match adapter:
                    case 'postgres':
                        result = await conn.fetch(sql, *params)
                    case 'mysql':
                        async with conn.cursor() as cur:
                            await cur.execute(sql, params)
                            result = await cur.fetchall()
                    case 'sqlite':
                        async with conn.execute(sql, params) as cur:
                            result = await cur.fetchall()
                    case _:
                        result = None
                
                return (Reply(result), state)
            
            case (subject,) if subject == atoms.TRANSACTION_BEGIN:
                # Start transaction
                match adapter:
                    case 'postgres':
                        await conn.execute('BEGIN')
                    case 'mysql':
                        await conn.begin()
                    case 'sqlite':
                        await conn.execute('BEGIN')
                
                new_state = {**state, 'in_transaction': True}
                return (Reply({atoms.OK: True}), new_state)
            
            case (subject,) if subject == atoms.TRANSACTION_COMMIT:
                # Commit transaction
                match adapter:
                    case 'postgres':
                        await conn.execute('COMMIT')
                    case 'mysql':
                        await conn.commit()
                    case 'sqlite':
                        await conn.commit()
                
                new_state = {**state, 'in_transaction': False}
                return (Reply({atoms.OK: True}), new_state)
            
            case (subject,) if subject == atoms.TRANSACTION_ROLLBACK:
                # Rollback transaction
                match adapter:
                    case 'postgres':
                        await conn.execute('ROLLBACK')
                    case 'mysql':
                        await conn.rollback()
                    case 'sqlite':
                        await conn.rollback()
                
                new_state = {**state, 'in_transaction': False}
                return (Reply({atoms.OK: True}), new_state)
            
            case _:
                return (Reply({atoms.ERROR: 'unknown_request'}), state)
    
    async def handle_cast(self, message, state):
        """Handle asynchronous messages."""
        return (NoReply(), state)
    
    async def handle_info(self, message, state):
        """Handle info messages."""
        return (NoReply(), state)
    
    async def terminate(self, reason, state):
        """Close connection on termination."""
        conn = state.get('connection')
        if conn:
            try:
                await conn.close()
                print(f"[ConnectionWorker] Connection closed")
            except Exception as e:
                print(f"[ConnectionWorker] Error closing connection: {e}")
