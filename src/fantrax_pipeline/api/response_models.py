"""Response models for API clients."""

from dataclasses import dataclass
from typing import Dict, Any, Optional, List, Generic, TypeVar
from datetime import datetime


T = TypeVar('T')


@dataclass
class APIResponse:
    """Standard response wrapper for all API calls."""
    
    data: Dict[str, Any]
    metadata: Dict[str, Any]
    success: bool
    error_message: Optional[str] = None
    
    @property
    def status_code(self) -> Optional[int]:
        """Get HTTP status code from metadata."""
        return self.metadata.get('status_code')
    
    @property
    def duration(self) -> Optional[float]:
        """Get request duration from metadata."""
        return self.metadata.get('duration')
    
    @property
    def rate_limit_info(self) -> Optional[Dict[str, Any]]:
        """Get rate limit information from metadata."""
        return self.metadata.get('rate_limit')
    
    @property
    def headers(self) -> Optional[Dict[str, str]]:
        """Get response headers from metadata."""
        return self.metadata.get('headers')
    
    def is_success(self) -> bool:
        """Check if the response indicates success."""
        return self.success and self.error_message is None
    
    def get_data(self, key: Optional[str] = None, default: Any = None) -> Any:
        """
        Get data from response.
        
        Args:
            key: Specific key to retrieve from data dict
            default: Default value if key not found
            
        Returns:
            Data value or entire data dict if key is None
        """
        if key is None:
            return self.data
        return self.data.get(key, default)


@dataclass
class PaginatedResponse(APIResponse):
    """Response wrapper for paginated API results."""
    
    page: int = 1
    per_page: Optional[int] = None
    total_pages: Optional[int] = None
    total_items: Optional[int] = None
    has_next: bool = False
    has_previous: bool = False
    next_page_url: Optional[str] = None
    previous_page_url: Optional[str] = None
    
    @classmethod
    def from_api_response(
        cls, 
        response: APIResponse, 
        page: int = 1,
        per_page: Optional[int] = None,
        total_pages: Optional[int] = None,
        total_items: Optional[int] = None,
        has_next: bool = False,
        has_previous: bool = False,
        next_page_url: Optional[str] = None,
        previous_page_url: Optional[str] = None
    ) -> 'PaginatedResponse':
        """Create PaginatedResponse from APIResponse."""
        return cls(
            data=response.data,
            metadata=response.metadata,
            success=response.success,
            error_message=response.error_message,
            page=page,
            per_page=per_page,
            total_pages=total_pages,
            total_items=total_items,
            has_next=has_next,
            has_previous=has_previous,
            next_page_url=next_page_url,
            previous_page_url=previous_page_url
        )
    
    def get_items(self, items_key: str = 'items') -> List[Dict[str, Any]]:
        """
        Get list of items from paginated response.
        
        Args:
            items_key: Key in data dict that contains the items list
            
        Returns:
            List of items or empty list if not found
        """
        items = self.data.get(items_key, [])
        if not isinstance(items, list):
            return []
        return items


@dataclass
class ValidationResult:
    """Result of response validation."""
    
    is_valid: bool
    errors: List[str]
    warnings: List[str]
    
    def add_error(self, message: str):
        """Add validation error."""
        self.errors.append(message)
        self.is_valid = False
    
    def add_warning(self, message: str):
        """Add validation warning."""
        self.warnings.append(message)
    
    def has_errors(self) -> bool:
        """Check if there are validation errors."""
        return len(self.errors) > 0
    
    def has_warnings(self) -> bool:
        """Check if there are validation warnings."""
        return len(self.warnings) > 0


class ResponseValidator:
    """Utility class for validating API responses."""
    
    @staticmethod
    def validate_required_fields(data: Dict[str, Any], required_fields: List[str]) -> ValidationResult:
        """
        Validate that required fields are present in response data.
        
        Args:
            data: Response data to validate
            required_fields: List of required field names
            
        Returns:
            ValidationResult with any errors found
        """
        result = ValidationResult(is_valid=True, errors=[], warnings=[])
        
        for field in required_fields:
            if field not in data:
                result.add_error(f"Required field '{field}' is missing")
            elif data[field] is None:
                result.add_error(f"Required field '{field}' is null")
        
        return result
    
    @staticmethod
    def validate_field_types(data: Dict[str, Any], field_types: Dict[str, type]) -> ValidationResult:
        """
        Validate that fields have expected types.
        
        Args:
            data: Response data to validate
            field_types: Dict mapping field names to expected types
            
        Returns:
            ValidationResult with any errors found
        """
        result = ValidationResult(is_valid=True, errors=[], warnings=[])
        
        for field, expected_type in field_types.items():
            if field in data and data[field] is not None:
                if not isinstance(data[field], expected_type):
                    result.add_error(
                        f"Field '{field}' has type {type(data[field]).__name__}, "
                        f"expected {expected_type.__name__}"
                    )
        
        return result
    
    @staticmethod
    def validate_list_items(
        data: Dict[str, Any], 
        list_field: str, 
        item_validator: callable
    ) -> ValidationResult:
        """
        Validate items in a list field.
        
        Args:
            data: Response data to validate
            list_field: Name of the field containing the list
            item_validator: Function to validate each item
            
        Returns:
            ValidationResult with any errors found
        """
        result = ValidationResult(is_valid=True, errors=[], warnings=[])
        
        if list_field not in data:
            result.add_error(f"List field '{list_field}' is missing")
            return result
        
        items = data[list_field]
        if not isinstance(items, list):
            result.add_error(f"Field '{list_field}' is not a list")
            return result
        
        for i, item in enumerate(items):
            item_result = item_validator(item)
            if item_result.has_errors():
                for error in item_result.errors:
                    result.add_error(f"Item {i}: {error}")
            if item_result.has_warnings():
                for warning in item_result.warnings:
                    result.add_warning(f"Item {i}: {warning}")
        
        return result