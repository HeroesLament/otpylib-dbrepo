# otpylib_dbrepo/fields.py

"""
Field types for otpylib-dbrepo schemas.

Defines all the field types that can be used in schema definitions.
Each field type handles validation and type conversion.
"""

from typing import Any, Optional, Callable
from datetime import datetime, date, time
import json


# =============================================================================
# Base Field Class
# =============================================================================

class Field:
    """
    Base class for all field types.
    
    All fields support common options:
    - primary_key: Is this the primary key?
    - required: Is this field required?
    - default: Default value (can be callable)
    - null: Allow NULL values?
    - unique: Should this field be unique?
    """
    
    def __init__(
        self,
        primary_key: bool = False,
        required: bool = False,
        default: Any = None,
        null: bool = True,
        unique: bool = False,
        **kwargs
    ):
        self.primary_key = primary_key
        self.required = required
        self.default = default
        self.null = null
        self.unique = unique
        
        # Store all options for subclasses
        self.options = {
            'primary_key': primary_key,
            'required': required,
            'default': default,
            'null': null,
            'unique': unique,
            **kwargs
        }
    
    def validate(self, value: Any) -> tuple[bool, Optional[str]]:
        """
        Validate a value for this field.
        
        Args:
            value: Value to validate
        
        Returns:
            Tuple of (is_valid, error_message)
        """
        # Check for NULL
        if value is None:
            if self.required:
                return (False, "is required")
            if not self.null:
                return (False, "cannot be null")
            return (True, None)
        
        # Subclasses override to add type-specific validation
        return (True, None)
    
    def cast(self, value: Any) -> Any:
        """
        Cast a value to the appropriate type.
        
        Args:
            value: Value to cast
        
        Returns:
            Casted value
        """
        # Subclasses override
        return value
    
    def get_default(self) -> Any:
        """Get the default value (call if callable)."""
        if callable(self.default):
            return self.default()
        return self.default


# =============================================================================
# Numeric Fields
# =============================================================================

class Integer(Field):
    """Integer field."""
    
    def __init__(
        self,
        min_value: Optional[int] = None,
        max_value: Optional[int] = None,
        auto_increment: bool = False,
        **kwargs
    ):
        super().__init__(**kwargs)
        self.min_value = min_value
        self.max_value = max_value
        self.auto_increment = auto_increment
        self.options.update({
            'min_value': min_value,
            'max_value': max_value,
            'auto_increment': auto_increment,
        })
    
    def validate(self, value: Any) -> tuple[bool, Optional[str]]:
        is_valid, error = super().validate(value)
        if not is_valid or value is None:
            return (is_valid, error)
        
        if not isinstance(value, int):
            try:
                int(value)
            except (ValueError, TypeError):
                return (False, "must be an integer")
        
        if self.min_value is not None and value < self.min_value:
            return (False, f"must be at least {self.min_value}")
        
        if self.max_value is not None and value > self.max_value:
            return (False, f"must be at most {self.max_value}")
        
        return (True, None)
    
    def cast(self, value: Any) -> Optional[int]:
        if value is None:
            return None
        return int(value)


class Float(Field):
    """Float/decimal field."""
    
    def __init__(
        self,
        min_value: Optional[float] = None,
        max_value: Optional[float] = None,
        **kwargs
    ):
        super().__init__(**kwargs)
        self.min_value = min_value
        self.max_value = max_value
        self.options.update({
            'min_value': min_value,
            'max_value': max_value,
        })
    
    def validate(self, value: Any) -> tuple[bool, Optional[str]]:
        is_valid, error = super().validate(value)
        if not is_valid or value is None:
            return (is_valid, error)
        
        if not isinstance(value, (int, float)):
            try:
                float(value)
            except (ValueError, TypeError):
                return (False, "must be a number")
        
        if self.min_value is not None and value < self.min_value:
            return (False, f"must be at least {self.min_value}")
        
        if self.max_value is not None and value > self.max_value:
            return (False, f"must be at most {self.max_value}")
        
        return (True, None)
    
    def cast(self, value: Any) -> Optional[float]:
        if value is None:
            return None
        return float(value)


# =============================================================================
# String Fields
# =============================================================================

class String(Field):
    """String/varchar field."""
    
    def __init__(
        self,
        max_length: Optional[int] = None,
        min_length: Optional[int] = None,
        **kwargs
    ):
        super().__init__(**kwargs)
        self.max_length = max_length
        self.min_length = min_length
        self.options.update({
            'max_length': max_length,
            'min_length': min_length,
        })
    
    def validate(self, value: Any) -> tuple[bool, Optional[str]]:
        is_valid, error = super().validate(value)
        if not is_valid or value is None:
            return (is_valid, error)
        
        if not isinstance(value, str):
            return (False, "must be a string")
        
        if self.min_length is not None and len(value) < self.min_length:
            return (False, f"must be at least {self.min_length} characters")
        
        if self.max_length is not None and len(value) > self.max_length:
            return (False, f"must be at most {self.max_length} characters")
        
        return (True, None)
    
    def cast(self, value: Any) -> Optional[str]:
        if value is None:
            return None
        return str(value)


class Text(Field):
    """Text field (unlimited length)."""
    
    def validate(self, value: Any) -> tuple[bool, Optional[str]]:
        is_valid, error = super().validate(value)
        if not is_valid or value is None:
            return (is_valid, error)
        
        if not isinstance(value, str):
            return (False, "must be a string")
        
        return (True, None)
    
    def cast(self, value: Any) -> Optional[str]:
        if value is None:
            return None
        return str(value)


# =============================================================================
# Boolean Field
# =============================================================================

class Boolean(Field):
    """Boolean field."""
    
    def validate(self, value: Any) -> tuple[bool, Optional[str]]:
        is_valid, error = super().validate(value)
        if not is_valid or value is None:
            return (is_valid, error)
        
        if not isinstance(value, bool):
            return (False, "must be a boolean")
        
        return (True, None)
    
    def cast(self, value: Any) -> Optional[bool]:
        if value is None:
            return None
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.lower() in ('true', '1', 'yes', 't', 'y')
        return bool(value)


# =============================================================================
# Date/Time Fields
# =============================================================================

class DateTime(Field):
    """DateTime field."""
    
    def __init__(self, auto_now: bool = False, auto_now_add: bool = False, **kwargs):
        super().__init__(**kwargs)
        self.auto_now = auto_now  # Update on every save
        self.auto_now_add = auto_now_add  # Set on insert only
        self.options.update({
            'auto_now': auto_now,
            'auto_now_add': auto_now_add,
        })
    
    def validate(self, value: Any) -> tuple[bool, Optional[str]]:
        is_valid, error = super().validate(value)
        if not is_valid or value is None:
            return (is_valid, error)
        
        if not isinstance(value, datetime):
            return (False, "must be a datetime")
        
        return (True, None)
    
    def cast(self, value: Any) -> Optional[datetime]:
        if value is None:
            return None
        if isinstance(value, datetime):
            return value
        if isinstance(value, str):
            # Try to parse ISO format
            try:
                return datetime.fromisoformat(value)
            except ValueError:
                return None
        return None
    
    def get_default(self) -> Any:
        if self.auto_now or self.auto_now_add:
            return datetime.now()
        return super().get_default()


class Date(Field):
    """Date field."""
    
    def validate(self, value: Any) -> tuple[bool, Optional[str]]:
        is_valid, error = super().validate(value)
        if not is_valid or value is None:
            return (is_valid, error)
        
        if not isinstance(value, date):
            return (False, "must be a date")
        
        return (True, None)
    
    def cast(self, value: Any) -> Optional[date]:
        if value is None:
            return None
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            try:
                return date.fromisoformat(value)
            except ValueError:
                return None
        return None


class Time(Field):
    """Time field."""
    
    def validate(self, value: Any) -> tuple[bool, Optional[str]]:
        is_valid, error = super().validate(value)
        if not is_valid or value is None:
            return (is_valid, error)
        
        if not isinstance(value, time):
            return (False, "must be a time")
        
        return (True, None)
    
    def cast(self, value: Any) -> Optional[time]:
        if value is None:
            return None
        if isinstance(value, time):
            return value
        if isinstance(value, str):
            try:
                return time.fromisoformat(value)
            except ValueError:
                return None
        return None


# =============================================================================
# JSON Field
# =============================================================================

class JSON(Field):
    """JSON field (stored as text, parsed as dict/list)."""
    
    def validate(self, value: Any) -> tuple[bool, Optional[str]]:
        is_valid, error = super().validate(value)
        if not is_valid or value is None:
            return (is_valid, error)
        
        # Accept dict, list, or JSON string
        if isinstance(value, str):
            try:
                json.loads(value)
            except json.JSONDecodeError:
                return (False, "must be valid JSON")
        
        return (True, None)
    
    def cast(self, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return None
        return value


# =============================================================================
# Relationship Fields
# =============================================================================

class ForeignKey(Field):
    """
    Foreign key field.
    
    References another schema. Can use string name for forward references.
    """
    
    def __init__(self, references, foreign_key: str, on_delete: str = "CASCADE", **kwargs):
        """
        Args:
            references: Schema class or string name
            foreign_key: Name of the foreign key column
            on_delete: What to do on delete (CASCADE, SET_NULL, RESTRICT)
        """
        super().__init__(**kwargs)
        self.references = references  # Can be string (lazy) or class
        self.foreign_key_column = foreign_key
        self.on_delete = on_delete
        self.options.update({
            'references': references,
            'foreign_key': foreign_key,
            'on_delete': on_delete,
        })


class HasMany(Field):
    """
    Has-many relationship field.
    
    Represents the "many" side of a one-to-many relationship.
    """
    
    def __init__(self, references, foreign_key: str, **kwargs):
        """
        Args:
            references: Schema class or string name
            foreign_key: Name of the foreign key column on the other table
        """
        super().__init__(**kwargs)
        self.references = references  # Can be string (lazy) or class
        self.foreign_key_column = foreign_key
        self.options.update({
            'references': references,
            'foreign_key': foreign_key,
        })


class BelongsTo(Field):
    """
    Belongs-to relationship field.
    
    Similar to ForeignKey but used for the inverse relationship.
    """
    
    def __init__(self, references, foreign_key: str, **kwargs):
        """
        Args:
            references: Schema class or string name
            foreign_key: Name of the foreign key column
        """
        super().__init__(**kwargs)
        self.references = references
        self.foreign_key_column = foreign_key
        self.options.update({
            'references': references,
            'foreign_key': foreign_key,
        })


# =============================================================================
# Helper for timestamps
# =============================================================================

def timestamps():
    """
    Helper to create inserted_at and updated_at fields.
    
    Returns:
        Tuple of (inserted_at, updated_at) fields
    """
    return (
        DateTime(auto_now_add=True),
        DateTime(auto_now=True),
    )
