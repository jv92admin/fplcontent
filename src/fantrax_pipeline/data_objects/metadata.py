"""
Metadata and Data Quality Objects

Provides data lineage, quality metrics, and schema versioning
for the standardized data objects.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from datetime import datetime
from enum import Enum


class SourceType(Enum):
    """Types of data sources."""
    API = "api"
    FILE = "file"
    DATABASE = "database"
    MANUAL = "manual"


class QualityLevel(Enum):
    """Data quality levels."""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNKNOWN = "unknown"


@dataclass
class DataSource:
    """
    Represents the source of a piece of data.
    
    Provides complete data lineage and attribution.
    """
    
    name: str  # e.g., "FPL_API", "Fantrax_API", "historical_csv"
    source_type: SourceType
    version: Optional[str] = None  # API version, file version, etc.
    
    # Temporal information
    extracted_at: datetime = field(default_factory=datetime.now)
    data_date: Optional[datetime] = None  # When the data represents
    
    # Source details
    endpoint: Optional[str] = None  # API endpoint or file path
    parameters: Dict[str, Any] = field(default_factory=dict)
    
    # Quality indicators
    confidence: float = 1.0  # 0.0 to 1.0
    completeness: float = 1.0  # 0.0 to 1.0 (how complete is the data)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'name': self.name,
            'source_type': self.source_type.value,
            'version': self.version,
            'extracted_at': self.extracted_at.isoformat(),
            'data_date': self.data_date.isoformat() if self.data_date else None,
            'endpoint': self.endpoint,
            'parameters': self.parameters,
            'confidence': self.confidence,
            'completeness': self.completeness
        }


@dataclass
class DataQuality:
    """
    Represents the quality assessment of a data object.
    
    Tracks completeness, accuracy, and freshness metrics.
    """
    
    overall_quality: QualityLevel
    
    # Quality dimensions
    completeness_score: float = 1.0  # 0.0 to 1.0
    accuracy_score: float = 1.0  # 0.0 to 1.0
    freshness_score: float = 1.0  # 0.0 to 1.0
    consistency_score: float = 1.0  # 0.0 to 1.0
    
    # Detailed metrics
    missing_fields: List[str] = field(default_factory=list)
    validation_errors: List[str] = field(default_factory=list)
    data_conflicts: List[str] = field(default_factory=list)
    
    # Assessment metadata
    assessed_at: datetime = field(default_factory=datetime.now)
    assessment_version: str = "1.0"
    
    def calculate_overall_score(self) -> float:
        """Calculate overall quality score."""
        return (
            self.completeness_score * 0.3 +
            self.accuracy_score * 0.3 +
            self.freshness_score * 0.2 +
            self.consistency_score * 0.2
        )
    
    def add_validation_error(self, error: str) -> None:
        """Add a validation error."""
        if error not in self.validation_errors:
            self.validation_errors.append(error)
        self._update_quality_level()
    
    def add_data_conflict(self, conflict: str) -> None:
        """Add a data conflict."""
        if conflict not in self.data_conflicts:
            self.data_conflicts.append(conflict)
        self._update_quality_level()
    
    def _update_quality_level(self) -> None:
        """Update overall quality level based on scores and issues."""
        overall_score = self.calculate_overall_score()
        
        if len(self.validation_errors) > 5 or len(self.data_conflicts) > 3:
            self.overall_quality = QualityLevel.LOW
        elif overall_score >= 0.8 and len(self.validation_errors) == 0:
            self.overall_quality = QualityLevel.HIGH
        elif overall_score >= 0.6:
            self.overall_quality = QualityLevel.MEDIUM
        else:
            self.overall_quality = QualityLevel.LOW
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'overall_quality': self.overall_quality.value,
            'completeness_score': self.completeness_score,
            'accuracy_score': self.accuracy_score,
            'freshness_score': self.freshness_score,
            'consistency_score': self.consistency_score,
            'overall_score': self.calculate_overall_score(),
            'missing_fields': self.missing_fields,
            'validation_errors': self.validation_errors,
            'data_conflicts': self.data_conflicts,
            'assessed_at': self.assessed_at.isoformat(),
            'assessment_version': self.assessment_version
        }


@dataclass
class SchemaVersion:
    """
    Represents the schema version for data objects.
    
    Enables schema evolution and backward compatibility.
    """
    
    major: int
    minor: int
    patch: int
    
    # Schema metadata
    release_date: datetime
    description: str
    breaking_changes: List[str] = field(default_factory=list)
    
    def __str__(self) -> str:
        """String representation of version."""
        return f"{self.major}.{self.minor}.{self.patch}"
    
    def is_compatible_with(self, other: 'SchemaVersion') -> bool:
        """Check if this version is compatible with another."""
        # Same major version = compatible
        return self.major == other.major
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'version': str(self),
            'major': self.major,
            'minor': self.minor,
            'patch': self.patch,
            'release_date': self.release_date.isoformat(),
            'description': self.description,
            'breaking_changes': self.breaking_changes
        }


# Current schema version
CURRENT_SCHEMA_VERSION = SchemaVersion(
    major=1,
    minor=0,
    patch=0,
    release_date=datetime(2025, 8, 18),
    description="Initial standardized data objects schema",
    breaking_changes=[]
)