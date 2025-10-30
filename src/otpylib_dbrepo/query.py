# otpylib_dbrepo/query.py

"""
Query builder for otpylib-dbrepo.

Provides a fluent interface for building database queries.
Inspired by Ecto.Query.
"""

from typing import Any, List, Optional, Dict, Union
from dataclasses import dataclass, field
from enum import Enum


# =============================================================================
# Query Operators
# =============================================================================

class Operator(Enum):
    """SQL operators for query conditions."""
    EQ = "="           # Equal
    NE = "!="          # Not equal
    GT = ">"           # Greater than
    GTE = ">="         # Greater than or equal
    LT = "<"           # Less than
    LTE = "<="         # Less than or equal
    LIKE = "LIKE"      # Pattern match
    ILIKE = "ILIKE"    # Case-insensitive pattern match
    IN = "IN"          # In list
    NOT_IN = "NOT IN"  # Not in list
    IS_NULL = "IS NULL"
    IS_NOT_NULL = "IS NOT NULL"


# =============================================================================
# Query Data Structures
# =============================================================================

@dataclass
class Condition:
    """Represents a WHERE condition."""
    field: str
    operator: Operator
    value: Any = None
    
    def to_sql(self) -> tuple[str, List[Any]]:
        """
        Convert condition to SQL.
        
        Returns:
            Tuple of (sql_string, params)
        """
        if self.operator in (Operator.IS_NULL, Operator.IS_NOT_NULL):
            return (f"{self.field} {self.operator.value}", [])
        
        return (f"{self.field} {self.operator.value} ?", [self.value])


@dataclass
class Join:
    """Represents a JOIN clause."""
    join_type: str  # "INNER", "LEFT", "RIGHT", "FULL"
    table: str
    on_condition: str


@dataclass
class OrderBy:
    """Represents an ORDER BY clause."""
    field: str
    direction: str = "ASC"  # "ASC" or "DESC"


# =============================================================================
# Query Builder
# =============================================================================

@dataclass
class Query:
    """
    Query builder for constructing database queries.
    
    Usage:
        # Simple query
        query = Query.from_schema(User).where(age__gte=18).order_by('name')
        users = await Repo.all(query)
        
        # Complex query
        query = (Query.from_schema(User)
                 .where(active=True)
                 .where(age__gte=18, age__lte=65)
                 .order_by('name')
                 .limit(10)
                 .offset(20))
        
        # With OR conditions
        query = Query.from_schema(User).or_where([
            {'name': 'Alice'},
            {'email': 'alice@example.com'}
        ])
    """
    
    schema: type
    conditions: List[Condition] = field(default_factory=list)
    or_conditions: List[List[Condition]] = field(default_factory=list)
    joins: List[Join] = field(default_factory=list)
    order_by_clauses: List[OrderBy] = field(default_factory=list)
    limit_value: Optional[int] = None
    offset_value: Optional[int] = None
    select_fields: Optional[List[str]] = None
    distinct_value: bool = False
    group_by_fields: Optional[List[str]] = None
    having_conditions: List[Condition] = field(default_factory=list)
    
    @classmethod
    def from_schema(cls, schema: type) -> 'Query':
        """
        Create a query for a schema.
        
        Args:
            schema: Schema class
        
        Returns:
            New Query instance
        """
        return cls(schema=schema)
    
    def where(self, **kwargs) -> 'Query':
        """
        Add WHERE conditions.
        
        Supports Django-style lookups:
        - field=value: Exact match
        - field__gt=value: Greater than
        - field__gte=value: Greater than or equal
        - field__lt=value: Less than
        - field__lte=value: Less than or equal
        - field__ne=value: Not equal
        - field__like=value: LIKE pattern
        - field__ilike=value: Case-insensitive LIKE
        - field__in=values: IN list
        - field__not_in=values: NOT IN list
        - field__is_null=True/False: IS NULL / IS NOT NULL
        
        Args:
            **kwargs: Field conditions
        
        Returns:
            Self for chaining
        """
        for key, value in kwargs.items():
            # Parse field__operator syntax
            if '__' in key:
                field, lookup = key.rsplit('__', 1)
                operator = self._parse_lookup(lookup)
            else:
                field = key
                operator = Operator.EQ
            
            # Handle IS NULL / IS NOT NULL
            if key.endswith('__is_null'):
                if value:
                    operator = Operator.IS_NULL
                else:
                    operator = Operator.IS_NOT_NULL
                value = None
            
            condition = Condition(field=field, operator=operator, value=value)
            self.conditions.append(condition)
        
        return self
    
    def or_where(self, conditions_list: List[Dict[str, Any]]) -> 'Query':
        """
        Add OR conditions.
        
        Args:
            conditions_list: List of condition dicts (each dict is AND'ed together, then OR'ed)
        
        Returns:
            Self for chaining
        
        Example:
            query.or_where([
                {'name': 'Alice'},
                {'email': 'alice@example.com'}
            ])
            # Generates: WHERE (name = 'Alice') OR (email = 'alice@example.com')
        """
        for condition_dict in conditions_list:
            or_group = []
            for key, value in condition_dict.items():
                if '__' in key:
                    field, lookup = key.rsplit('__', 1)
                    operator = self._parse_lookup(lookup)
                else:
                    field = key
                    operator = Operator.EQ
                
                condition = Condition(field=field, operator=operator, value=value)
                or_group.append(condition)
            
            if or_group:
                self.or_conditions.append(or_group)
        
        return self
    
    def order_by(self, *fields: str) -> 'Query':
        """
        Add ORDER BY clauses.
        
        Args:
            *fields: Field names (prefix with '-' for DESC)
        
        Returns:
            Self for chaining
        
        Example:
            query.order_by('name', '-created_at')
            # ORDER BY name ASC, created_at DESC
        """
        for field in fields:
            if field.startswith('-'):
                field_name = field[1:]
                direction = "DESC"
            else:
                field_name = field
                direction = "ASC"
            
            self.order_by_clauses.append(OrderBy(field=field_name, direction=direction))
        
        return self
    
    def limit(self, count: int) -> 'Query':
        """
        Add LIMIT clause.
        
        Args:
            count: Maximum number of results
        
        Returns:
            Self for chaining
        """
        self.limit_value = count
        return self
    
    def offset(self, count: int) -> 'Query':
        """
        Add OFFSET clause.
        
        Args:
            count: Number of results to skip
        
        Returns:
            Self for chaining
        """
        self.offset_value = count
        return self
    
    def select(self, *fields: str) -> 'Query':
        """
        Specify fields to SELECT.
        
        Args:
            *fields: Field names to select
        
        Returns:
            Self for chaining
        """
        self.select_fields = list(fields)
        return self
    
    def distinct(self) -> 'Query':
        """
        Add DISTINCT clause.
        
        Returns:
            Self for chaining
        """
        self.distinct_value = True
        return self
    
    def group_by(self, *fields: str) -> 'Query':
        """
        Add GROUP BY clause.
        
        Args:
            *fields: Field names to group by
        
        Returns:
            Self for chaining
        """
        self.group_by_fields = list(fields)
        return self
    
    def having(self, **kwargs) -> 'Query':
        """
        Add HAVING conditions (used with GROUP BY).
        
        Args:
            **kwargs: Same format as where()
        
        Returns:
            Self for chaining
        """
        for key, value in kwargs.items():
            if '__' in key:
                field, lookup = key.rsplit('__', 1)
                operator = self._parse_lookup(lookup)
            else:
                field = key
                operator = Operator.EQ
            
            condition = Condition(field=field, operator=operator, value=value)
            self.having_conditions.append(condition)
        
        return self
    
    def join(self, table: str, on: str, join_type: str = "INNER") -> 'Query':
        """
        Add a JOIN clause.
        
        Args:
            table: Table to join
            on: ON condition
            join_type: Type of join (INNER, LEFT, RIGHT, FULL)
        
        Returns:
            Self for chaining
        """
        join_clause = Join(join_type=join_type, table=table, on_condition=on)
        self.joins.append(join_clause)
        return self
    
    def _parse_lookup(self, lookup: str) -> Operator:
        """Parse a lookup string to an Operator."""
        lookup_map = {
            'gt': Operator.GT,
            'gte': Operator.GTE,
            'lt': Operator.LT,
            'lte': Operator.LTE,
            'ne': Operator.NE,
            'like': Operator.LIKE,
            'ilike': Operator.ILIKE,
            'in': Operator.IN,
            'not_in': Operator.NOT_IN,
        }
        
        return lookup_map.get(lookup, Operator.EQ)
    
    def to_sql(self) -> tuple[str, List[Any]]:
        """
        Convert query to SQL.
        
        Returns:
            Tuple of (sql_string, params)
        
        Note: This is adapter-specific and should be delegated to the adapter.
        This is a basic implementation for reference.
        """
        params = []
        
        # SELECT
        if self.select_fields:
            select_clause = f"SELECT {', '.join(self.select_fields)}"
        else:
            select_clause = "SELECT *"
        
        if self.distinct_value:
            select_clause = select_clause.replace("SELECT", "SELECT DISTINCT")
        
        # FROM
        table_name = getattr(self.schema, '__tablename__', self.schema.__name__.lower())
        from_clause = f"FROM {table_name}"
        
        # JOIN
        join_clauses = []
        for join in self.joins:
            join_clauses.append(f"{join.join_type} JOIN {join.table} ON {join.on_condition}")
        
        # WHERE
        where_parts = []
        
        # AND conditions
        for condition in self.conditions:
            sql, cond_params = condition.to_sql()
            where_parts.append(sql)
            params.extend(cond_params)
        
        # OR conditions
        if self.or_conditions:
            or_parts = []
            for or_group in self.or_conditions:
                and_parts = []
                for condition in or_group:
                    sql, cond_params = condition.to_sql()
                    and_parts.append(sql)
                    params.extend(cond_params)
                if and_parts:
                    or_parts.append(f"({' AND '.join(and_parts)})")
            
            if or_parts:
                where_parts.append(f"({' OR '.join(or_parts)})")
        
        where_clause = ""
        if where_parts:
            where_clause = f"WHERE {' AND '.join(where_parts)}"
        
        # GROUP BY
        group_by_clause = ""
        if self.group_by_fields:
            group_by_clause = f"GROUP BY {', '.join(self.group_by_fields)}"
        
        # HAVING
        having_clause = ""
        if self.having_conditions:
            having_parts = []
            for condition in self.having_conditions:
                sql, cond_params = condition.to_sql()
                having_parts.append(sql)
                params.extend(cond_params)
            having_clause = f"HAVING {' AND '.join(having_parts)}"
        
        # ORDER BY
        order_by_clause = ""
        if self.order_by_clauses:
            order_parts = [f"{ob.field} {ob.direction}" for ob in self.order_by_clauses]
            order_by_clause = f"ORDER BY {', '.join(order_parts)}"
        
        # LIMIT
        limit_clause = ""
        if self.limit_value is not None:
            limit_clause = f"LIMIT {self.limit_value}"
        
        # OFFSET
        offset_clause = ""
        if self.offset_value is not None:
            offset_clause = f"OFFSET {self.offset_value}"
        
        # Combine all parts
        sql_parts = [
            select_clause,
            from_clause,
        ]
        
        if join_clauses:
            sql_parts.extend(join_clauses)
        
        if where_clause:
            sql_parts.append(where_clause)
        
        if group_by_clause:
            sql_parts.append(group_by_clause)
        
        if having_clause:
            sql_parts.append(having_clause)
        
        if order_by_clause:
            sql_parts.append(order_by_clause)
        
        if limit_clause:
            sql_parts.append(limit_clause)
        
        if offset_clause:
            sql_parts.append(offset_clause)
        
        sql = ' '.join(sql_parts)
        
        return (sql, params)
    
    def __repr__(self) -> str:
        """String representation of query."""
        table_name = getattr(self.schema, '__tablename__', self.schema.__name__.lower())
        return f"<Query {table_name} conditions={len(self.conditions)} limit={self.limit_value}>"


# =============================================================================
# Helper Functions
# =============================================================================

def from_schema(schema: type) -> Query:
    """
    Create a query from a schema.
    
    Args:
        schema: Schema class
    
    Returns:
        Query instance
    """
    return Query.from_schema(schema)


# Alias for convenience
from_ = from_schema
