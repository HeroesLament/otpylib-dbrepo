# otpylib_dbrepo/changeset.py

"""
Changeset for otpylib-dbrepo.

Handles data validation, type casting, and change tracking for insert/update operations.
Inspired by Ecto.Changeset.
"""

from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass, field


@dataclass
class Changeset:
    """
    Changeset for validating and tracking changes to schema data.
    
    A changeset represents a set of changes to be applied to a record,
    along with validation rules and error tracking.
    
    Usage:
        # Create changeset for insert
        changeset = User.changeset({
            'name': 'Alice',
            'email': 'alice@example.com',
            'age': 30
        })
        
        if changeset.valid:
            user = await Repo.insert(changeset)
        else:
            print(changeset.errors)
        
        # Create changeset for update
        changeset = user.changeset({'age': 31})
        updated_user = await Repo.update(changeset)
    """
    
    schema: type
    data: Dict[str, Any]
    changes: Dict[str, Any] = field(default_factory=dict)
    errors: Dict[str, List[str]] = field(default_factory=dict)
    valid: bool = True
    action: Optional[str] = None  # 'insert' or 'update'
    
    def __post_init__(self):
        """Process the changeset after initialization."""
        # Cast and validate all data
        self._cast_and_validate()
    
    def _cast_and_validate(self):
        """Cast data types and run field-level validation."""
        schema_fields = getattr(self.schema, '__fields__', {})
        
        for field_name, field_def in schema_fields.items():
            if field_name in self.data:
                value = self.data[field_name]
                
                # Cast the value
                try:
                    casted_value = field_def.cast(value)
                except Exception as e:
                    self._add_error(field_name, f"cannot cast: {str(e)}")
                    continue
                
                # Validate the casted value
                is_valid, error_msg = field_def.validate(casted_value)
                
                if is_valid:
                    self.changes[field_name] = casted_value
                else:
                    self._add_error(field_name, error_msg)
            else:
                # Check if field is required
                if field_def.required:
                    self._add_error(field_name, "is required")
        
        # Update valid flag
        self.valid = len(self.errors) == 0
    
    def _add_error(self, field: str, message: str):
        """Add an error for a field."""
        if field not in self.errors:
            self.errors[field] = []
        self.errors[field].append(message)
        self.valid = False
    
    def put_change(self, field: str, value: Any) -> 'Changeset':
        """
        Add a change to the changeset.
        
        Args:
            field: Field name
            value: New value
        
        Returns:
            Self for chaining
        """
        schema_fields = getattr(self.schema, '__fields__', {})
        
        if field not in schema_fields:
            self._add_error(field, "unknown field")
            return self
        
        field_def = schema_fields[field]
        
        # Cast and validate
        try:
            casted_value = field_def.cast(value)
        except Exception as e:
            self._add_error(field, f"cannot cast: {str(e)}")
            return self
        
        is_valid, error_msg = field_def.validate(casted_value)
        
        if is_valid:
            self.changes[field] = casted_value
            # Remove any previous errors for this field
            if field in self.errors:
                del self.errors[field]
            self.valid = len(self.errors) == 0
        else:
            self._add_error(field, error_msg)
        
        return self
    
    def validate_required(self, fields: List[str]) -> 'Changeset':
        """
        Validate that required fields are present.
        
        Args:
            fields: List of required field names
        
        Returns:
            Self for chaining
        """
        for field_name in fields:
            if field_name not in self.changes:
                self._add_error(field_name, "is required")
        
        return self
    
    def validate_length(
        self,
        field: str,
        min: Optional[int] = None,
        max: Optional[int] = None,
        exact: Optional[int] = None
    ) -> 'Changeset':
        """
        Validate the length of a string field.
        
        Args:
            field: Field name
            min: Minimum length
            max: Maximum length
            exact: Exact length
        
        Returns:
            Self for chaining
        """
        if field not in self.changes:
            return self
        
        value = self.changes[field]
        
        if not isinstance(value, str):
            return self
        
        length = len(value)
        
        if exact is not None and length != exact:
            self._add_error(field, f"must be exactly {exact} characters")
        elif min is not None and length < min:
            self._add_error(field, f"must be at least {min} characters")
        elif max is not None and length > max:
            self._add_error(field, f"must be at most {max} characters")
        
        return self
    
    def validate_number(
        self,
        field: str,
        min: Optional[float] = None,
        max: Optional[float] = None,
        greater_than: Optional[float] = None,
        less_than: Optional[float] = None
    ) -> 'Changeset':
        """
        Validate a numeric field.
        
        Args:
            field: Field name
            min: Minimum value (inclusive)
            max: Maximum value (inclusive)
            greater_than: Must be greater than this value
            less_than: Must be less than this value
        
        Returns:
            Self for chaining
        """
        if field not in self.changes:
            return self
        
        value = self.changes[field]
        
        if not isinstance(value, (int, float)):
            return self
        
        if min is not None and value < min:
            self._add_error(field, f"must be at least {min}")
        
        if max is not None and value > max:
            self._add_error(field, f"must be at most {max}")
        
        if greater_than is not None and value <= greater_than:
            self._add_error(field, f"must be greater than {greater_than}")
        
        if less_than is not None and value >= less_than:
            self._add_error(field, f"must be less than {less_than}")
        
        return self
    
    def validate_format(self, field: str, pattern: str) -> 'Changeset':
        """
        Validate field value against a regex pattern.
        
        Args:
            field: Field name
            pattern: Regex pattern string
        
        Returns:
            Self for chaining
        """
        import re
        
        if field not in self.changes:
            return self
        
        value = self.changes[field]
        
        if not isinstance(value, str):
            return self
        
        if not re.match(pattern, value):
            self._add_error(field, f"has invalid format")
        
        return self
    
    def validate_inclusion(self, field: str, values: List[Any]) -> 'Changeset':
        """
        Validate that field value is in a list of allowed values.
        
        Args:
            field: Field name
            values: List of allowed values
        
        Returns:
            Self for chaining
        """
        if field not in self.changes:
            return self
        
        value = self.changes[field]
        
        if value not in values:
            self._add_error(field, f"must be one of: {', '.join(map(str, values))}")
        
        return self
    
    def validate_exclusion(self, field: str, values: List[Any]) -> 'Changeset':
        """
        Validate that field value is NOT in a list of disallowed values.
        
        Args:
            field: Field name
            values: List of disallowed values
        
        Returns:
            Self for chaining
        """
        if field not in self.changes:
            return self
        
        value = self.changes[field]
        
        if value in values:
            self._add_error(field, f"is reserved")
        
        return self
    
    def validate_change(self, field: str, validator: Callable[[Any], tuple[bool, Optional[str]]]) -> 'Changeset':
        """
        Validate a field with a custom validator function.
        
        Args:
            field: Field name
            validator: Function that takes value and returns (is_valid, error_message)
        
        Returns:
            Self for chaining
        """
        if field not in self.changes:
            return self
        
        value = self.changes[field]
        is_valid, error_msg = validator(value)
        
        if not is_valid:
            self._add_error(field, error_msg or "is invalid")
        
        return self
    
    def validate_confirmation(self, field: str, confirmation_field: Optional[str] = None) -> 'Changeset':
        """
        Validate that a field matches its confirmation field.
        
        Args:
            field: Field name
            confirmation_field: Confirmation field name (defaults to field + '_confirmation')
        
        Returns:
            Self for chaining
        """
        if confirmation_field is None:
            confirmation_field = f"{field}_confirmation"
        
        if field not in self.changes:
            return self
        
        if confirmation_field not in self.data:
            self._add_error(confirmation_field, "is missing")
            return self
        
        if self.changes[field] != self.data[confirmation_field]:
            self._add_error(confirmation_field, "does not match")
        
        return self
    
    def add_error(self, field: str, message: str) -> 'Changeset':
        """
        Manually add an error to the changeset.
        
        Args:
            field: Field name
            message: Error message
        
        Returns:
            Self for chaining
        """
        self._add_error(field, message)
        return self
    
    def apply_changes(self) -> Dict[str, Any]:
        """
        Apply changes to get the final data dict.
        
        Returns:
            Dict with all changes applied
        """
        return {**self.data, **self.changes}
    
    def get_change(self, field: str, default: Any = None) -> Any:
        """
        Get a changed value.
        
        Args:
            field: Field name
            default: Default value if not changed
        
        Returns:
            Changed value or default
        """
        return self.changes.get(field, default)
    
    def __repr__(self) -> str:
        """String representation of changeset."""
        status = "valid" if self.valid else "invalid"
        return f"<Changeset {self.schema.__name__} {status} changes={len(self.changes)} errors={len(self.errors)}>"


# =============================================================================
# Helper Functions
# =============================================================================

def cast(schema: type, data: Dict[str, Any]) -> Changeset:
    """
    Create a changeset by casting data.
    
    Args:
        schema: Schema class
        data: Data dict
    
    Returns:
        Changeset
    """
    return Changeset(schema=schema, data=data)


def change(schema: type, record: Any, changes: Dict[str, Any]) -> Changeset:
    """
    Create a changeset for updating an existing record.
    
    Args:
        schema: Schema class
        record: Existing record instance
        changes: Changes to apply
    
    Returns:
        Changeset
    """
    # Extract current data from record
    current_data = {}
    for field_name in getattr(schema, '__fields__', {}).keys():
        if hasattr(record, field_name):
            current_data[field_name] = getattr(record, field_name)
    
    # Merge with changes
    data = {**current_data, **changes}
    
    changeset = Changeset(schema=schema, data=data, action='update')
    return changeset
