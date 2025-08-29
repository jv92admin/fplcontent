"""
Standardized Data Objects

This module provides standardized data classes for representing entities
and their associated data across all sources (FPL, Fantrax, historical).

Key Design Principles:
- Master ID integration for entity resolution
- Source attribution for data lineage
- Time-series support for historical analysis
- Extensible schema for new data types
- Validation and type safety
"""

from .core_entities import (
    StandardizedPlayer,
    StandardizedManager, 
    StandardizedTeam
)

from .performance_data import (
    PlayerPerformance,
    ManagerPerformance,
    TeamPerformance
)

from .transaction_data import (
    Transaction,
    Ownership,
    TransferHistory
)

# from .fixture_data import (
#     Fixture,
#     PlayerMatchStats,
#     GameweekInfo
# )

from .metadata import (
    DataSource,
    DataQuality,
    SchemaVersion
)

__all__ = [
    # Core entities
    'StandardizedPlayer',
    'StandardizedManager',
    'StandardizedTeam',
    
    # Performance data
    'PlayerPerformance',
    'ManagerPerformance', 
    'TeamPerformance',
    
    # Transaction data
    'Transaction',
    'Ownership',
    'TransferHistory',
    
    # Fixture data (not implemented yet)
    # 'Fixture',
    # 'PlayerMatchStats',
    # 'GameweekInfo',
    
    # Metadata
    'DataSource',
    'DataQuality',
    'SchemaVersion'
]