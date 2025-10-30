# otpylib_dbrepo/repo_worker/lifecycle.py

"""
Lifecycle management for repo_worker.

Defines supervision tree and startup logic for the repository system.
Includes:
- RepoServer supervisor
- Connection pool initialization
- Configuration integration
"""

from typing import Optional
from otpylib import supervisor, gen_server, process
from otpylib.supervisor import child_spec, options, ONE_FOR_ONE, PERMANENT
from otpylib_pool import PoolSpec
import otpylib_pool
import otpylib_config

from .boundaries import RepoServer, ConnectionWorker
from otpylib.module import OTPModule, SUPERVISOR


# =============================================================================
# Supervisor Module
# =============================================================================

class RepoSupervisor(metaclass=OTPModule, behavior=SUPERVISOR, version="1.0.0"):
    """
    Supervisor for the repository system.
    
    Manages:
    1. RepoServer (gen_server)
    
    Note: Connection pool is started as part of initialization but managed by otpylib-pool.
    """
    
    async def init(self, config: Optional[dict]):
        """
        Initialize supervisor with child specifications.
        
        Args:
            config: Optional configuration override (uses otpylib_config if None)
        
        Returns:
            Tuple of (child_specs, options)
        """
        # Define child specifications
        child_specs = [
            # RepoServer
            child_spec(
                id="repo_server",
                module=RepoServer,
                args=None,
                restart=PERMANENT,
                name="repo_server",
            ),
        ]
        
        # Supervisor options
        opts = options(
            strategy=ONE_FOR_ONE,
            max_restarts=3,
            max_seconds=5,
        )
        
        return (child_specs, opts)
    
    async def terminate(self, reason, state):
        """
        Cleanup on supervisor termination.
        
        Args:
            reason: Termination reason
            state: Supervisor state
        """
        print(f"[RepoSupervisor] Terminating. Reason: {reason}")


# =============================================================================
# Lifecycle Functions
# =============================================================================

async def start() -> str:
    """
    Start the entire repo system.
    
    Reads all configuration from otpylib_config at path "db.repo.*".
    
    Starts:
    1. Connection pool (via otpylib-pool)
    2. RepoServer supervisor
    
    Returns:
        PID of the repo supervisor
    """
    # Read configuration from otpylib_config
    config_path = "db.repo"
    
    adapter = await otpylib_config.Config.get(f"{config_path}.adapter", "postgres")
    pool_size = await otpylib_config.Config.get(f"{config_path}.pool_size", 10)
    max_overflow = await otpylib_config.Config.get(f"{config_path}.max_overflow", 5)
    pool_name = await otpylib_config.Config.get(f"{config_path}.pool_name", "default_pool")
    host = await otpylib_config.Config.get(f"{config_path}.host", "localhost")
    port = await otpylib_config.Config.get(f"{config_path}.port", 5432)
    database = await otpylib_config.Config.get(f"{config_path}.database", "myapp")
    user = await otpylib_config.Config.get(f"{config_path}.user", "postgres")
    password = await otpylib_config.Config.get(f"{config_path}.password", "secret")
    
    # 1. Start connection pool
    pool_spec = PoolSpec(
        name=pool_name,
        worker_module=ConnectionWorker,
        worker_args={
            'adapter': adapter,
            'host': host,
            'port': port,
            'database': database,
            'user': user,
            'password': password,
        },
        size=pool_size,
        max_overflow=max_overflow,
        strategy="fifo",
        checkout_timeout=5.0,
    )
    
    pool_sup_pid = await otpylib_pool.start(pool_spec)
    print(f"[RepoLifecycle] Connection pool started: {pool_sup_pid}")
    print(f"[RepoLifecycle] Pool size: {pool_spec.size}, max overflow: {pool_spec.max_overflow}")
    
    # 2. Start RepoServer supervisor
    repo_sup_pid = await supervisor.start_link(RepoSupervisor, init_arg=None, name="repo_supervisor")
    print(f"[RepoLifecycle] RepoServer supervisor started: {repo_sup_pid}")
    
    return repo_sup_pid


async def stop(sup_pid: str, reason: str = "shutdown") -> None:
    """
    Stop the repo system.
    
    Args:
        sup_pid: PID of the repo supervisor
        reason: Reason for stopping (default: "shutdown")
    """
    await process.exit(sup_pid, reason)
    print(f"[RepoLifecycle] Supervisor stopped: {reason}")
