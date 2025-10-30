# otpylib_dbrepo/adapters/sqlite.py

"""
SQLite adapter for otpylib-dbrepo.

Implements the database adapter interface for SQLite using aiosqlite.

FIXED: execute_query and execute_command no longer commit during transactions
"""

from typing import Any, List, Tuple, Optional
import aiosqlite


class SQLiteAdapter:
    """
    SQLite database adapter.
    
    Handles SQL generation and query execution for SQLite.
    """
    
    def __init__(self, config: dict):
        """
        Initialize SQLite adapter.
        
        Args:
            config: Configuration dict with 'database' key (file path)
        """
        self.config = config
        self.database = config.get('database', ':memory:')
    
    # =========================================================================
    # Query Building
    # =========================================================================
    
    def build_get(self, schema: type, record_id: Any) -> Tuple[str, List[Any]]:
        """
        Build GET query for fetching by primary key.
        
        Args:
            schema: Schema class
            record_id: Primary key value
        
        Returns:
            Tuple of (sql, params)
        """
        table_name = getattr(schema, '__tablename__', schema.__name__.lower())
        primary_key = getattr(schema, '__primary_key__', 'id')
        
        sql = f"SELECT * FROM {table_name} WHERE {primary_key} = ?"
        params = [record_id]
        
        return (sql, params)
    
    def build_select(self, query: Any) -> Tuple[str, List[Any]]:
        """
        Build SELECT query from Query object.
        
        Args:
            query: Query instance
        
        Returns:
            Tuple of (sql, params)
        """
        # Use Query's to_sql method
        sql, params = query.to_sql()
        return (sql, params)
    
    def build_insert(self, changeset: Any) -> Tuple[str, List[Any]]:
        """
        Build INSERT query from changeset.
        
        Args:
            changeset: Changeset instance
        
        Returns:
            Tuple of (sql, params)
        """
        schema = changeset.schema
        table_name = getattr(schema, '__tablename__', schema.__name__.lower())
        
        # Get fields and values from changeset
        fields = []
        values = []
        
        for field_name, value in changeset.changes.items():
            fields.append(field_name)
            values.append(value)
        
        # Build INSERT with RETURNING
        placeholders = ', '.join(['?' for _ in fields])
        field_names = ', '.join(fields)
        
        sql = f"INSERT INTO {table_name} ({field_names}) VALUES ({placeholders}) RETURNING *"
        
        return (sql, values)
    
    def build_update(self, changeset: Any) -> Tuple[str, List[Any]]:
        """
        Build UPDATE query from changeset.
        
        Args:
            changeset: Changeset instance
        
        Returns:
            Tuple of (sql, params)
        """
        schema = changeset.schema
        table_name = getattr(schema, '__tablename__', schema.__name__.lower())
        primary_key = getattr(schema, '__primary_key__', 'id')
        
        # Get primary key value from data
        pk_value = changeset.data.get(primary_key)
        if pk_value is None:
            raise ValueError(f"Primary key '{primary_key}' not found in changeset data")
        
        # Build SET clause
        set_parts = []
        values = []
        
        for field_name, value in changeset.changes.items():
            if field_name != primary_key:  # Don't update primary key
                set_parts.append(f"{field_name} = ?")
                values.append(value)
        
        if not set_parts:
            raise ValueError("No fields to update")
        
        set_clause = ', '.join(set_parts)
        values.append(pk_value)
        
        sql = f"UPDATE {table_name} SET {set_clause} WHERE {primary_key} = ? RETURNING *"
        
        return (sql, values)
    
    def build_delete(self, record: Any) -> Tuple[str, List[Any]]:
        """
        Build DELETE query for a record.
        
        Args:
            record: Schema instance
        
        Returns:
            Tuple of (sql, params)
        """
        schema = type(record)
        table_name = getattr(schema, '__tablename__', schema.__name__.lower())
        primary_key = getattr(schema, '__primary_key__', 'id')
        
        pk_value = getattr(record, primary_key)
        
        sql = f"DELETE FROM {table_name} WHERE {primary_key} = ?"
        params = [pk_value]
        
        return (sql, params)
    
    # =========================================================================
    # Query Execution
    # =========================================================================
    
    async def execute_query(self, conn: aiosqlite.Connection, sql: str, params: List[Any]) -> List[Any]:
        """
        Execute a query (SELECT or INSERT/UPDATE with RETURNING) and return results.
        
        FIXED: Checks transaction state BEFORE executing SQL to handle implicit transactions correctly.
        
        Args:
            conn: Database connection
            sql: SQL query string
            params: Query parameters
        
        Returns:
            List of row dicts
        """
        # CRITICAL: Check if in transaction BEFORE executing SQL
        # SQLite implicitly starts transactions on writes, so checking AFTER would always be True
        was_in_transaction = conn.in_transaction
        
        # Enable row factory to get dict-like rows
        conn.row_factory = aiosqlite.Row
        
        async with conn.execute(sql, params) as cursor:
            rows = await cursor.fetchall()
            
            # Convert Row objects to dicts
            result = []
            for row in rows:
                row_dict = dict(row)
                result.append(row_dict)
        
        # Only commit if we were NOT in a transaction before executing
        # If we were already in a transaction, let that transaction handle the commit
        if sql.strip().upper().startswith(('INSERT', 'UPDATE', 'DELETE')):
            if not was_in_transaction:
                await conn.commit()
        
        return result
    
    async def execute_command(self, conn: aiosqlite.Connection, sql: str, params: List[Any]) -> None:
        """
        Execute a command (INSERT/UPDATE/DELETE without RETURNING).
        
        FIXED: Checks transaction state BEFORE executing SQL to handle implicit transactions correctly.
        
        Args:
            conn: Database connection
            sql: SQL command string
            params: Command parameters
        """
        # CRITICAL: Check if in transaction BEFORE executing SQL
        was_in_transaction = conn.in_transaction
        
        await conn.execute(sql, params)
        
        # Only commit if we were NOT in a transaction before executing
        if not was_in_transaction:
            await conn.commit()
    
    # =========================================================================
    # Schema/Migration Support
    # =========================================================================
    
    def build_create_table(self, table_name: str, columns: List[Any]) -> str:
        """
        Build CREATE TABLE statement.
        
        Args:
            table_name: Name of table
            columns: List of ColumnDefinition objects
        
        Returns:
            SQL CREATE TABLE statement
        """
        column_defs = []
        
        for col in columns:
            col_def = f"{col.name} {col.type}"
            
            if col.primary_key:
                col_def += " PRIMARY KEY"
            
            if col.auto_increment:
                col_def += " AUTOINCREMENT"
            
            if not col.null and not col.primary_key:
                col_def += " NOT NULL"
            
            if col.unique:
                col_def += " UNIQUE"
            
            if col.default is not None:
                col_def += f" DEFAULT {col.default}"
            
            column_defs.append(col_def)
        
        columns_sql = ',\n    '.join(column_defs)
        sql = f"CREATE TABLE {table_name} (\n    {columns_sql}\n)"
        
        return sql
    
    def build_drop_table(self, table_name: str) -> str:
        """
        Build DROP TABLE statement.
        
        Args:
            table_name: Name of table
        
        Returns:
            SQL DROP TABLE statement
        """
        return f"DROP TABLE IF EXISTS {table_name}"
    
    def build_add_column(self, table_name: str, column: Any) -> str:
        """
        Build ALTER TABLE ADD COLUMN statement.
        
        Args:
            table_name: Name of table
            column: ColumnDefinition object
        
        Returns:
            SQL ALTER TABLE statement
        """
        col_def = f"{column.name} {column.type}"
        
        if not column.null:
            col_def += " NOT NULL"
        
        if column.default is not None:
            col_def += f" DEFAULT {column.default}"
        
        return f"ALTER TABLE {table_name} ADD COLUMN {col_def}"
    
    def build_create_index(self, table_name: str, columns: List[str], 
                          unique: bool = False, name: Optional[str] = None) -> str:
        """
        Build CREATE INDEX statement.
        
        Args:
            table_name: Name of table
            columns: List of column names
            unique: Whether to create unique index
            name: Optional index name
        
        Returns:
            SQL CREATE INDEX statement
        """
        index_name = name or f"{table_name}_{'_'.join(columns)}_idx"
        unique_str = "UNIQUE " if unique else ""
        columns_str = ', '.join(columns)
        
        return f"CREATE {unique_str}INDEX {index_name} ON {table_name} ({columns_str})"
    
    def build_drop_index(self, index_name: str) -> str:
        """
        Build DROP INDEX statement.
        
        Args:
            index_name: Name of index
        
        Returns:
            SQL DROP INDEX statement
        """
        return f"DROP INDEX IF EXISTS {index_name}"
