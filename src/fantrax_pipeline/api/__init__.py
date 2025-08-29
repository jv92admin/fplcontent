"""
API Client Modules for Data Source Connectors

SCOPE & PURPOSE:
================
This package provides standardized API client wrappers with Master ID integration.
These clients complement (not replace) the existing integrations in ../integrations/.

ARCHITECTURE:
=============
- base_client.py: Abstract base class with common HTTP functionality
- response_models.py: Standardized response wrappers and validation
- fpl_client.py: FPL API wrapper with Master ID resolution
- fantrax_client.py: Fantrax API wrapper with Master ID resolution

USAGE PATTERNS:
===============
Use these API clients when you need:
- Master ID resolution for entities
- Standardized data objects
- Discovery of unmapped entities
- Analysis and reporting functionality
- Interactive data exploration

For bulk data processing and pipeline operations, use the integrations in ../integrations/.
"""

from .base_client import BaseAPIClient, APIError, RateLimitError, AuthenticationError, RequestConfig
from .response_models import APIResponse, PaginatedResponse, ValidationResult, ResponseValidator
from .fpl_client import FPLAPIClient, FPLPlayerData, FPLTeamData, FPLManagerData
from .fantrax_client import FantraxAPIClient, FantraxPlayerData, FantraxTeamData, FantraxRosterData

__all__ = [
    # Base components
    'BaseAPIClient',
    'APIError',
    'RateLimitError', 
    'AuthenticationError',
    'RequestConfig',
    'APIResponse',
    'PaginatedResponse',
    'ValidationResult',
    'ResponseValidator',
    
    # FPL client and data models
    'FPLAPIClient',
    'FPLPlayerData',
    'FPLTeamData', 
    'FPLManagerData',
    
    # Fantrax client and data models
    'FantraxAPIClient',
    'FantraxPlayerData',
    'FantraxTeamData',
    'FantraxRosterData'
]