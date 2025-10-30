# otpylib_dbrepo/schema.py

"""
Schema metaclass for otpylib-dbrepo.

Provides the Schema metaclass that users use to define database tables.
Collects field definitions, resolves foreign key references, and provides
helper methods for working with records.
"""

from typing import Any, Optional, Dict, Type, TYPE_CHECKING
from dataclasses import dataclass
from . import fields
if TYPE_CHECKING:
    from .changeset import Changeset


class Schema(type):
    """
    Metaclass for Schema classes.
    
    Usage:
        class User(metaclass=Schema, repo=MainRepo, tablename="users"):
            id = fields.Integer(primary_key=True)
            name = fields.String(required=True)
            email = fields.String(required=True)
    """
    
    # Global registry of all schemas (by name)
    _registry: Dict[str, Type] = {}
    
    # Unresolved foreign key relationships
    _unresolved_relations = []
    
    # Track which schemas belong to which repo
    _repo_schemas: Dict[Any, list] = {}
    
    def __new__(mcs, name, bases, namespace, repo=None, tablename=None):
        """
        Create a new Schema class.
        
        Args:
            name: Class name
            bases: Base classes
            namespace: Class namespace
            repo: Repo instance this schema belongs to
            tablename: Database table name
        """
        # Create the class
        cls = super().__new__(mcs, name, bases, namespace)
        
        # Store metadata
        cls.__repo__ = repo
        cls.__tablename__ = tablename
        cls.__schema_name__ = name
        
        # Collect fields from the class definition
        schema_fields = {}
        relationships = {}
        primary_key = None
        
        for key, value in namespace.items():
            # Check if it's a Field from fields.py
            if isinstance(value, fields.Field):
                # Separate relationships from regular fields
                if isinstance(value, (fields.ForeignKey, fields.HasMany, fields.BelongsTo)):
                    relationships[key] = value
                else:
                    schema_fields[key] = value
                
                # Track primary key
                if getattr(value, 'primary_key', False):
                    if primary_key is not None:
                        raise ValueError(f"Multiple primary keys defined in {name}")
                    primary_key = key
        
        cls.__fields__ = schema_fields
        cls.__relationships__ = relationships
        cls.__primary_key__ = primary_key
        
        # Register in global registry
        mcs._registry[name] = cls
        
        # Track schemas by repo
        if repo is not None:
            if repo not in mcs._repo_schemas:
                mcs._repo_schemas[repo] = []
            mcs._repo_schemas[repo].append(cls)
        
        # Store unresolved foreign keys for later resolution
        for field_name, field in relationships.items():
            if isinstance(field.references, str):
                mcs._unresolved_relations.append((cls, field_name, field))
        
        # Add helper methods to the class
        cls._from_row = classmethod(mcs._from_row)
        cls.changeset = classmethod(mcs.changeset)
        
        return cls
    
    @staticmethod
    def _from_row(cls, row: tuple) -> Any:
        """
        Create a schema instance from a database row.
        
        Args:
            row: Database row tuple
        
        Returns:
            Schema instance
        """
        # TODO: Map row columns to fields
        # For now, assume row is a dict-like object
        instance = cls()
        
        if isinstance(row, dict):
            for key, value in row.items():
                if hasattr(instance, key):
                    setattr(instance, key, value)
        elif hasattr(row, '_asdict'):
            # Named tuple
            row_dict = row._asdict()
            for key, value in row_dict.items():
                if hasattr(instance, key):
                    setattr(instance, key, value)
        else:
            # Regular tuple - need column names from somewhere
            # TODO: Handle this case
            pass
        
        return instance
    
    @staticmethod
    def changeset(cls, data: dict) -> 'Changeset':
        """
        Create a changeset for validation and insertion/update.
        
        Args:
            data: Dict of field values
        
        Returns:
            Changeset instance
        """
        from .changeset import Changeset
        return Changeset(schema=cls, data=data)
    
    @classmethod
    def resolve_relations(mcs, repo=None):
        """
        Resolve all string references to actual Schema classes.
        
        Args:
            repo: Optional repo to resolve relations for (resolves all if None)
        """
        # Filter relations by repo if specified
        relations_to_resolve = mcs._unresolved_relations
        
        if repo is not None:
            # Only resolve relations for schemas in this repo
            repo_schema_set = set(mcs._repo_schemas.get(repo, []))
            relations_to_resolve = [
                (cls, field_name, field)
                for cls, field_name, field in mcs._unresolved_relations
                if cls in repo_schema_set
            ]
        
        # Resolve each relation
        resolved = []
        for cls, field_name, field in relations_to_resolve:
            schema_name = field.references
            
            if schema_name not in mcs._registry:
                raise ValueError(
                    f"Schema '{schema_name}' not found for relationship "
                    f"{cls.__schema_name__}.{field_name}"
                )
            
            # Resolve string to actual class
            field.references = mcs._registry[schema_name]
            resolved.append((cls, field_name, field))
            
            print(f"[Schema] Resolved {cls.__schema_name__}.{field_name} -> {schema_name}")
        
        # Remove resolved relations from unresolved list
        for item in resolved:
            if item in mcs._unresolved_relations:
                mcs._unresolved_relations.remove(item)
        
        if repo is not None:
            repo_name = getattr(repo, 'name', 'unknown')
            print(f"[Schema] Resolved {len(resolved)} relations for repo '{repo_name}'")
        else:
            print(f"[Schema] Resolved {len(resolved)} relations globally")
    
    @classmethod
    def get_schema(mcs, name: str) -> Type:
        """
        Get a schema by name from the registry.
        
        Args:
            name: Schema class name
        
        Returns:
            Schema class
        """
        if name not in mcs._registry:
            raise ValueError(f"Schema '{name}' not found in registry")
        return mcs._registry[name]
