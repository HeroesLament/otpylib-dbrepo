# otpylib_dbrepo/migrations.py

"""
Migrations for otpylib-dbrepo.

Provides the Migration metaclass for defining database schema changes.
Supports auto-reversible migrations via change() method, or manual up/down.
"""

from typing import Any, List, Optional, Dict, Type
from datetime import datetime
from dataclasses import dataclass
import inspect
import os


# =============================================================================
# Migration Data Structures
# =============================================================================

@dataclass
class MigrationInfo:
    """Information about a migration."""
    version: str  # Timestamp
    name: str  # Class name
    module: str  # Module path
    migration_class: Type
    applied: bool = False
    applied_at: Optional[datetime] = None


@dataclass
class TableDefinition:
    """Definition of a table to create."""
    name: str
    columns: List['ColumnDefinition']
    primary_key: Optional[str] = None
    indexes: List['IndexDefinition'] = None
    foreign_keys: List['ForeignKeyDefinition'] = None


@dataclass
class ColumnDefinition:
    """Definition of a table column."""
    name: str
    type: str
    null: bool = True
    default: Any = None
    primary_key: bool = False
    unique: bool = False
    auto_increment: bool = False


@dataclass
class IndexDefinition:
    """Definition of an index."""
    table: str
    columns: List[str]
    unique: bool = False
    name: Optional[str] = None


@dataclass
class ForeignKeyDefinition:
    """Definition of a foreign key."""
    table: str
    column: str
    references_table: str
    references_column: str
    on_delete: str = "CASCADE"
    on_update: str = "CASCADE"
    name: Optional[str] = None


# =============================================================================
# Migration Operation Tracking
# =============================================================================

class Operation:
    """Base class for migration operations."""
    
    def can_reverse(self) -> bool:
        """Check if this operation can be automatically reversed."""
        return False
    
    def reverse(self) -> 'Operation':
        """Get the reverse operation."""
        raise NotImplementedError(f"Cannot reverse {self.__class__.__name__}")


class CreateTableOp(Operation):
    """Create table operation."""
    
    def __init__(self, table: str, columns: List[ColumnDefinition]):
        self.table = table
        self.columns = columns
    
    def can_reverse(self) -> bool:
        return True
    
    def reverse(self) -> Operation:
        return DropTableOp(self.table)


class DropTableOp(Operation):
    """Drop table operation."""
    
    def __init__(self, table: str):
        self.table = table
    
    # Cannot auto-reverse drop table (would need to know structure)


class AddColumnOp(Operation):
    """Add column operation."""
    
    def __init__(self, table: str, column: ColumnDefinition):
        self.table = table
        self.column = column
    
    def can_reverse(self) -> bool:
        return True
    
    def reverse(self) -> Operation:
        return DropColumnOp(self.table, self.column.name)


class DropColumnOp(Operation):
    """Drop column operation."""
    
    def __init__(self, table: str, column: str):
        self.table = table
        self.column = column
    
    # Cannot auto-reverse drop column (would need to know type)


class CreateIndexOp(Operation):
    """Create index operation."""
    
    def __init__(self, table: str, columns: List[str], unique: bool = False, name: Optional[str] = None):
        self.table = table
        self.columns = columns
        self.unique = unique
        self.name = name
    
    def can_reverse(self) -> bool:
        return True
    
    def reverse(self) -> Operation:
        return DropIndexOp(self.table, self.name or f"{self.table}_{'_'.join(self.columns)}_idx")


class DropIndexOp(Operation):
    """Drop index operation."""
    
    def __init__(self, table: str, name: str):
        self.table = table
        self.name = name


class AddForeignKeyOp(Operation):
    """Add foreign key operation."""
    
    def __init__(self, table: str, column: str, references_table: str, references_column: str, 
                 on_delete: str = "CASCADE", name: Optional[str] = None):
        self.table = table
        self.column = column
        self.references_table = references_table
        self.references_column = references_column
        self.on_delete = on_delete
        self.name = name
    
    def can_reverse(self) -> bool:
        return True
    
    def reverse(self) -> Operation:
        return DropForeignKeyOp(self.table, self.name or f"{self.table}_{self.column}_fkey")


class DropForeignKeyOp(Operation):
    """Drop foreign key operation."""
    
    def __init__(self, table: str, name: str):
        self.table = table
        self.name = name


# =============================================================================
# Migration Metaclass
# =============================================================================

class Migration(type):
    """
    Metaclass for Migration classes.
    
    Usage:
        class CreateUsers(metaclass=Migration):
            '''Create users table.'''
            
            async def change(self):
                await self.create_table("users", [
                    self.integer("id", primary_key=True, auto_increment=True),
                    self.string("name", null=False),
                    self.string("email", null=False),
                    self.integer("age"),
                    self.timestamps(),
                ])
                
                await self.create_unique_index("users", ["email"])
    """
    
    # Global registry of all migrations (keyed by timestamp)
    _registry: Dict[str, MigrationInfo] = {}
    
    # Track which migrations belong to which repo
    _repo_migrations: Dict[Any, List[str]] = {}
    
    def __new__(mcs, name, bases, namespace, repo=None):
        """
        Create a new Migration class.
        
        Args:
            name: Class name
            bases: Base classes
            namespace: Class namespace
            repo: Repo instance this migration belongs to
        """
        # Create the class
        cls = super().__new__(mcs, name, bases, namespace)
        
        # Store metadata
        cls.__repo__ = repo
        cls.__migration_name__ = name
        
        # Generate timestamp (when class is defined)
        cls.__timestamp__ = datetime.now().strftime("%Y%m%d%H%M%S")
        
        # Get the module where this migration is defined
        frame = inspect.currentframe()
        if frame and frame.f_back:
            module_name = frame.f_back.f_globals.get('__name__', 'unknown')
            module_file = frame.f_back.f_globals.get('__file__', 'unknown')
        else:
            module_name = 'unknown'
            module_file = 'unknown'
        
        cls.__module_name__ = module_name
        cls.__module_file__ = module_file
        
        # Track operations for auto-reversal
        cls.__operations__ = []
        
        # Register in global registry
        version = cls.__timestamp__
        migration_info = MigrationInfo(
            version=version,
            name=name,
            module=module_name,
            migration_class=cls,
        )
        mcs._registry[version] = migration_info
        
        # Track migrations by repo
        if repo is not None:
            if repo not in mcs._repo_migrations:
                mcs._repo_migrations[repo] = []
            mcs._repo_migrations[repo].append(version)
        
        # Add DDL helper methods to the class
        cls.create_table = mcs._create_table
        cls.drop_table = mcs._drop_table
        cls.add_column = mcs._add_column
        cls.drop_column = mcs._drop_column
        cls.create_index = mcs._create_index
        cls.create_unique_index = mcs._create_unique_index
        cls.drop_index = mcs._drop_index
        cls.add_foreign_key = mcs._add_foreign_key
        cls.drop_foreign_key = mcs._drop_foreign_key
        
        # Field type helpers
        cls.integer = mcs._field_integer
        cls.string = mcs._field_string
        cls.text = mcs._field_text
        cls.boolean = mcs._field_boolean
        cls.datetime = mcs._field_datetime
        cls.date = mcs._field_date
        cls.float = mcs._field_float
        cls.json = mcs._field_json
        cls.timestamps = mcs._field_timestamps
        
        print(f"[Migration] Registered {name} with version {version}")
        
        return cls
    
    # =========================================================================
    # DDL Operations
    # =========================================================================
    
    async def _create_table(self, table: str, columns: List[ColumnDefinition]):
        """
        Create a table.
        
        Args:
            table: Table name
            columns: List of column definitions
        """
        op = CreateTableOp(table, columns)
        self.__operations__.append(op)
        
        # TODO: Send to adapter to execute
        print(f"[Migration] CREATE TABLE {table} with {len(columns)} columns")
    
    async def _drop_table(self, table: str):
        """
        Drop a table.
        
        Args:
            table: Table name
        """
        op = DropTableOp(table)
        self.__operations__.append(op)
        
        print(f"[Migration] DROP TABLE {table}")
    
    async def _add_column(self, table: str, column: ColumnDefinition):
        """
        Add a column to a table.
        
        Args:
            table: Table name
            column: Column definition
        """
        op = AddColumnOp(table, column)
        self.__operations__.append(op)
        
        print(f"[Migration] ADD COLUMN {column.name} to {table}")
    
    async def _drop_column(self, table: str, column: str):
        """
        Drop a column from a table.
        
        Args:
            table: Table name
            column: Column name
        """
        op = DropColumnOp(table, column)
        self.__operations__.append(op)
        
        print(f"[Migration] DROP COLUMN {column} from {table}")
    
    async def _create_index(self, table: str, columns: List[str], unique: bool = False, name: Optional[str] = None):
        """
        Create an index.
        
        Args:
            table: Table name
            columns: List of column names
            unique: Create unique index
            name: Optional index name
        """
        op = CreateIndexOp(table, columns, unique, name)
        self.__operations__.append(op)
        
        index_type = "UNIQUE INDEX" if unique else "INDEX"
        print(f"[Migration] CREATE {index_type} on {table}({', '.join(columns)})")
    
    async def _create_unique_index(self, table: str, columns: List[str], name: Optional[str] = None):
        """
        Create a unique index.
        
        Args:
            table: Table name
            columns: List of column names
            name: Optional index name
        """
        await self._create_index(table, columns, unique=True, name=name)
    
    async def _drop_index(self, table: str, name: str):
        """
        Drop an index.
        
        Args:
            table: Table name
            name: Index name
        """
        op = DropIndexOp(table, name)
        self.__operations__.append(op)
        
        print(f"[Migration] DROP INDEX {name} on {table}")
    
    async def _add_foreign_key(self, table: str, column: str, references_table: str, 
                               references_column: str, on_delete: str = "CASCADE", name: Optional[str] = None):
        """
        Add a foreign key constraint.
        
        Args:
            table: Table name
            column: Column name
            references_table: Referenced table
            references_column: Referenced column
            on_delete: ON DELETE action (CASCADE, SET NULL, RESTRICT)
            name: Optional constraint name
        """
        op = AddForeignKeyOp(table, column, references_table, references_column, on_delete, name)
        self.__operations__.append(op)
        
        print(f"[Migration] ADD FOREIGN KEY {table}.{column} -> {references_table}.{references_column}")
    
    async def _drop_foreign_key(self, table: str, name: str):
        """
        Drop a foreign key constraint.
        
        Args:
            table: Table name
            name: Constraint name
        """
        op = DropForeignKeyOp(table, name)
        self.__operations__.append(op)
        
        print(f"[Migration] DROP FOREIGN KEY {name} on {table}")
    
    # =========================================================================
    # Field Type Helpers
    # =========================================================================
    
    def _field_integer(self, name: str, **kwargs) -> ColumnDefinition:
        """Create an integer column definition."""
        return ColumnDefinition(name=name, type="INTEGER", **kwargs)
    
    def _field_string(self, name: str, max_length: int = 255, **kwargs) -> ColumnDefinition:
        """Create a string/varchar column definition."""
        return ColumnDefinition(name=name, type=f"VARCHAR({max_length})", **kwargs)
    
    def _field_text(self, name: str, **kwargs) -> ColumnDefinition:
        """Create a text column definition."""
        return ColumnDefinition(name=name, type="TEXT", **kwargs)
    
    def _field_boolean(self, name: str, **kwargs) -> ColumnDefinition:
        """Create a boolean column definition."""
        return ColumnDefinition(name=name, type="BOOLEAN", **kwargs)
    
    def _field_datetime(self, name: str, **kwargs) -> ColumnDefinition:
        """Create a datetime column definition."""
        return ColumnDefinition(name=name, type="TIMESTAMP", **kwargs)
    
    def _field_date(self, name: str, **kwargs) -> ColumnDefinition:
        """Create a date column definition."""
        return ColumnDefinition(name=name, type="DATE", **kwargs)
    
    def _field_float(self, name: str, **kwargs) -> ColumnDefinition:
        """Create a float column definition."""
        return ColumnDefinition(name=name, type="FLOAT", **kwargs)
    
    def _field_json(self, name: str, **kwargs) -> ColumnDefinition:
        """Create a JSON column definition."""
        return ColumnDefinition(name=name, type="JSON", **kwargs)
    
    def _field_timestamps(self) -> List[ColumnDefinition]:
        """
        Create inserted_at and updated_at timestamp columns.
        
        Returns:
            List with two column definitions
        """
        return [
            ColumnDefinition(name="inserted_at", type="TIMESTAMP", null=False),
            ColumnDefinition(name="updated_at", type="TIMESTAMP", null=False),
        ]
    
    # =========================================================================
    # Migration Execution
    # =========================================================================
    
    @classmethod
    async def run_up(mcs, migration_class: Type) -> None:
        """
        Run a migration forward.
        
        Args:
            migration_class: Migration class to run
        """
        instance = migration_class()
        
        # Check if migration has change() or up() method
        if hasattr(instance, 'change'):
            print(f"[Migration] Running change() for {migration_class.__migration_name__}")
            await instance.change()
        elif hasattr(instance, 'up'):
            print(f"[Migration] Running up() for {migration_class.__migration_name__}")
            await instance.up()
        else:
            raise ValueError(f"Migration {migration_class.__migration_name__} has no change() or up() method")
    
    @classmethod
    async def run_down(mcs, migration_class: Type) -> None:
        """
        Run a migration backward.
        
        Args:
            migration_class: Migration class to rollback
        """
        instance = migration_class()
        
        # Check if migration has explicit down() method
        if hasattr(instance, 'down'):
            print(f"[Migration] Running down() for {migration_class.__migration_name__}")
            await instance.down()
        elif hasattr(instance, 'change'):
            # Try to auto-reverse operations
            print(f"[Migration] Auto-reversing change() for {migration_class.__migration_name__}")
            
            # Run change() to record operations
            await instance.change()
            
            # Reverse operations
            operations = migration_class.__operations__
            for op in reversed(operations):
                if op.can_reverse():
                    reversed_op = op.reverse()
                    # TODO: Execute reversed operation
                    print(f"[Migration] Reversing {op.__class__.__name__}")
                else:
                    raise ValueError(f"Cannot auto-reverse operation {op.__class__.__name__}")
        else:
            raise ValueError(f"Migration {migration_class.__migration_name__} has no down() or change() method")
    
    @classmethod
    def get_migrations_for_repo(mcs, repo) -> List[MigrationInfo]:
        """
        Get all migrations for a repo, sorted by version.
        
        Args:
            repo: Repo instance
        
        Returns:
            List of MigrationInfo sorted by version
        """
        versions = mcs._repo_migrations.get(repo, [])
        migrations = [mcs._registry[v] for v in versions]
        return sorted(migrations, key=lambda m: m.version)
    
    @classmethod
    def get_migration(mcs, version: str) -> Optional[MigrationInfo]:
        """Get migration by version."""
        return mcs._registry.get(version)
