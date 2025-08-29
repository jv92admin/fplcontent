"""Base API client with common functionality for all data source connectors."""

import logging
import time
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, Union, List
from dataclasses import dataclass
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import json

from .response_models import APIResponse


logger = logging.getLogger(__name__)


class APIError(Exception):
    """Base exception for API-related errors."""
    
    def __init__(self, message: str, status_code: Optional[int] = None, response_data: Optional[Dict] = None):
        super().__init__(message)
        self.status_code = status_code
        self.response_data = response_data


class RateLimitError(APIError):
    """Exception raised when API rate limit is exceeded."""
    
    def __init__(self, message: str, retry_after: Optional[int] = None):
        super().__init__(message)
        self.retry_after = retry_after


class AuthenticationError(APIError):
    """Exception raised when API authentication fails."""
    pass


@dataclass
class RequestConfig:
    """Configuration for API requests."""
    timeout: int = 30
    max_retries: int = 3
    backoff_factor: float = 1.0
    retry_on_status: List[int] = None
    headers: Dict[str, str] = None
    
    def __post_init__(self):
        if self.retry_on_status is None:
            self.retry_on_status = [429, 500, 502, 503, 504]
        if self.headers is None:
            self.headers = {}


class BaseAPIClient(ABC):
    """
    Abstract base class for all API clients.
    
    Provides common functionality:
    - HTTP session management with retry logic
    - Error handling and logging
    - Rate limiting and backoff
    - Response validation
    - Monitoring and metrics collection
    """
    
    def __init__(self, base_url: str, config: Optional[RequestConfig] = None):
        self.base_url = base_url.rstrip('/')
        self.config = config or RequestConfig()
        self.session = self._create_session()
        
        # Metrics tracking
        self.request_count = 0
        self.error_count = 0
        self.rate_limit_count = 0
        self.last_request_time = None
        
        logger.info(f"Initialized {self.__class__.__name__} with base URL: {self.base_url}")
    
    def _create_session(self) -> requests.Session:
        """Create HTTP session with retry strategy."""
        session = requests.Session()
        
        # Configure retry strategy
        retry_strategy = Retry(
            total=self.config.max_retries,
            backoff_factor=self.config.backoff_factor,
            status_forcelist=self.config.retry_on_status,
            allowed_methods=["GET", "POST", "PUT", "DELETE"]
        )
        
        adapter = HTTPAdapter(max_retries=retry_strategy)
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        
        # Set default headers
        session.headers.update({
            'User-Agent': f'fantrax-pipeline/{self.__class__.__name__}',
            'Accept': 'application/json',
            'Content-Type': 'application/json'
        })
        session.headers.update(self.config.headers)
        
        return session
    
    @abstractmethod
    def authenticate(self) -> bool:
        """
        Authenticate with the API.
        
        Returns:
            bool: True if authentication successful, False otherwise
        """
        pass
    
    @abstractmethod
    def get_rate_limit_info(self) -> Dict[str, Any]:
        """
        Get current rate limit information.
        
        Returns:
            Dict containing rate limit status (remaining, reset time, etc.)
        """
        pass
    
    def make_request(
        self, 
        method: str, 
        endpoint: str, 
        params: Optional[Dict] = None,
        data: Optional[Dict] = None,
        json_data: Optional[Dict] = None,
        headers: Optional[Dict] = None,
        timeout: Optional[int] = None
    ) -> APIResponse:
        """
        Make HTTP request with error handling and retry logic.
        
        Args:
            method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint (relative to base_url)
            params: Query parameters
            data: Form data
            json_data: JSON data
            headers: Additional headers
            timeout: Request timeout override
            
        Returns:
            APIResponse object with response data and metadata
            
        Raises:
            APIError: For general API errors
            RateLimitError: When rate limit is exceeded
            AuthenticationError: When authentication fails
        """
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        timeout = timeout or self.config.timeout
        
        # Merge headers
        request_headers = self.session.headers.copy()
        if headers:
            request_headers.update(headers)
        
        # Rate limiting check
        self._check_rate_limit()
        
        # Log request
        logger.debug(f"Making {method} request to {url}")
        if params:
            logger.debug(f"Query params: {params}")
        
        start_time = time.time()
        
        try:
            response = self.session.request(
                method=method,
                url=url,
                params=params,
                data=data,
                json=json_data,
                headers=request_headers,
                timeout=timeout
            )
            
            # Update metrics
            self.request_count += 1
            self.last_request_time = time.time()
            request_duration = self.last_request_time - start_time
            
            logger.debug(f"Request completed in {request_duration:.2f}s with status {response.status_code}")
            
            # Handle response
            return self._handle_response(response, request_duration)
            
        except requests.exceptions.Timeout:
            self.error_count += 1
            raise APIError(f"Request timeout after {timeout}s", response_data={'url': url})
            
        except requests.exceptions.ConnectionError as e:
            self.error_count += 1
            raise APIError(f"Connection error: {str(e)}", response_data={'url': url})
            
        except requests.exceptions.RequestException as e:
            self.error_count += 1
            raise APIError(f"Request failed: {str(e)}", response_data={'url': url})
    
    def _handle_response(self, response: requests.Response, duration: float) -> APIResponse:
        """Handle HTTP response and convert to APIResponse."""
        
        # Check for rate limiting
        if response.status_code == 429:
            self.rate_limit_count += 1
            retry_after = self._extract_retry_after(response)
            raise RateLimitError(
                f"Rate limit exceeded. Retry after {retry_after}s",
                retry_after=retry_after
            )
        
        # Check for authentication errors
        if response.status_code == 401:
            raise AuthenticationError("Authentication failed", status_code=401)
        
        # Check for other client/server errors
        if response.status_code >= 400:
            self.error_count += 1
            error_data = self._extract_error_data(response)
            raise APIError(
                f"HTTP {response.status_code}: {error_data.get('message', 'Unknown error')}",
                status_code=response.status_code,
                response_data=error_data
            )
        
        # Parse response data
        try:
            if response.content:
                data = response.json()
            else:
                data = {}
        except (json.JSONDecodeError, ValueError):
            # If JSON parsing fails, return raw text
            data = {'raw_content': response.text}
        
        # Extract metadata
        metadata = {
            'status_code': response.status_code,
            'headers': dict(response.headers),
            'duration': duration,
            'url': response.url,
            'request_count': self.request_count
        }
        
        # Add rate limit info if available
        rate_limit_info = self._extract_rate_limit_info(response)
        if rate_limit_info:
            metadata['rate_limit'] = rate_limit_info
        
        return APIResponse(
            data=data,
            metadata=metadata,
            success=True
        )
    
    def _extract_retry_after(self, response: requests.Response) -> int:
        """Extract retry-after value from response headers."""
        retry_after = response.headers.get('Retry-After')
        if retry_after:
            try:
                return int(retry_after)
            except ValueError:
                pass
        
        # Default retry after 60 seconds
        return 60
    
    def _extract_error_data(self, response: requests.Response) -> Dict[str, Any]:
        """Extract error information from response."""
        try:
            return response.json()
        except (json.JSONDecodeError, ValueError):
            return {
                'message': response.text or f'HTTP {response.status_code}',
                'status_code': response.status_code
            }
    
    def _extract_rate_limit_info(self, response: requests.Response) -> Optional[Dict[str, Any]]:
        """Extract rate limit information from response headers."""
        headers = response.headers
        rate_limit_info = {}
        
        # Common rate limit headers
        if 'X-RateLimit-Remaining' in headers:
            rate_limit_info['remaining'] = int(headers['X-RateLimit-Remaining'])
        if 'X-RateLimit-Limit' in headers:
            rate_limit_info['limit'] = int(headers['X-RateLimit-Limit'])
        if 'X-RateLimit-Reset' in headers:
            rate_limit_info['reset'] = int(headers['X-RateLimit-Reset'])
        
        return rate_limit_info if rate_limit_info else None
    
    def _check_rate_limit(self):
        """Check if we should wait before making request due to rate limiting."""
        # This is a basic implementation - subclasses can override for specific logic
        if hasattr(self, '_rate_limit_reset') and hasattr(self, '_rate_limit_remaining'):
            if self._rate_limit_remaining <= 1:
                wait_time = max(0, self._rate_limit_reset - time.time())
                if wait_time > 0:
                    logger.info(f"Rate limit reached, waiting {wait_time:.1f}s")
                    time.sleep(wait_time)
    
    def get(self, endpoint: str, params: Optional[Dict] = None, **kwargs) -> APIResponse:
        """Make GET request."""
        return self.make_request('GET', endpoint, params=params, **kwargs)
    
    def post(self, endpoint: str, data: Optional[Dict] = None, json_data: Optional[Dict] = None, **kwargs) -> APIResponse:
        """Make POST request."""
        return self.make_request('POST', endpoint, data=data, json_data=json_data, **kwargs)
    
    def put(self, endpoint: str, data: Optional[Dict] = None, json_data: Optional[Dict] = None, **kwargs) -> APIResponse:
        """Make PUT request."""
        return self.make_request('PUT', endpoint, data=data, json_data=json_data, **kwargs)
    
    def delete(self, endpoint: str, **kwargs) -> APIResponse:
        """Make DELETE request."""
        return self.make_request('DELETE', endpoint, **kwargs)
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get client metrics for monitoring."""
        return {
            'request_count': self.request_count,
            'error_count': self.error_count,
            'rate_limit_count': self.rate_limit_count,
            'error_rate': self.error_count / max(1, self.request_count),
            'last_request_time': self.last_request_time,
            'base_url': self.base_url
        }
    
    def reset_metrics(self):
        """Reset client metrics."""
        self.request_count = 0
        self.error_count = 0
        self.rate_limit_count = 0
        self.last_request_time = None
    
    def close(self):
        """Close the HTTP session."""
        if self.session:
            self.session.close()
            logger.info(f"Closed {self.__class__.__name__} session")
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()