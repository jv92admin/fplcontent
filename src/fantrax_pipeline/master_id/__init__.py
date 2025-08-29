"""Master ID System for unified entity identification across platforms."""

from .schema import (
    PlayerMappingRecord,
    TeamMappingRecord,
    ManagerMappingRecord,
    MasterIDSchema
)
from .resolver import MasterIDResolver, ConflictResolution
from .file_manager import MappingFileManager, ValidationError

__all__ = [
    'PlayerMappingRecord',
    'TeamMappingRecord', 
    'ManagerMappingRecord',
    'MasterIDSchema',
    'MasterIDResolver',
    'ConflictResolution',
    'MappingFileManager',
    'ValidationError'
]