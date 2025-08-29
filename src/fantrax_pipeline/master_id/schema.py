"""Master ID schema definitions and data classes for mapping file records."""

from dataclasses import dataclass, field
from typing import Dict, Optional, List, Any
from datetime import datetime
import re


@dataclass
class PlayerMappingRecord:
    """Data class for player mapping file records."""
    
    master_player_id: str
    canonical_name: str
    position: str
    real_team_code: str
    fantrax_2025_name: Optional[str] = None
    fantrax_2024_name: Optional[str] = None
    fpl_2025_name: Optional[str] = None
    fpl_2024_name: Optional[str] = None
    draft_2025_name: Optional[str] = None
    historical_2024_name: Optional[str] = None
    transfers_name: Optional[str] = None
    injuries_name: Optional[str] = None
    setpieces_name: Optional[str] = None
    created_date: Optional[str] = None
    last_updated: Optional[str] = None
    notes: Optional[str] = None
    
    def __post_init__(self):
        """Validate the record after initialization."""
        if not self.master_player_id.startswith('player_'):
            raise ValueError(f"Invalid player ID format: {self.master_player_id}")
        
        if self.position not in ['G', 'D', 'M', 'F']:
            raise ValueError(f"Invalid position: {self.position}")
    
    def get_aliases(self) -> Dict[str, str]:
        """Get all non-null aliases for this player."""
        aliases = {}
        for field_name, value in self.__dict__.items():
            if field_name.endswith('_name') and field_name != 'canonical_name' and value:
                aliases[field_name] = value
        return aliases
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for CSV writing."""
        return {
            'master_player_id': self.master_player_id,
            'canonical_name': self.canonical_name,
            'position': self.position,
            'real_team_code': self.real_team_code,
            'fantrax_2025_name': self.fantrax_2025_name or '',
            'fantrax_2024_name': self.fantrax_2024_name or '',
            'fpl_2025_name': self.fpl_2025_name or '',
            'fpl_2024_name': self.fpl_2024_name or '',
            'draft_2025_name': self.draft_2025_name or '',
            'historical_2024_name': self.historical_2024_name or '',
            'transfers_name': self.transfers_name or '',
            'injuries_name': self.injuries_name or '',
            'setpieces_name': self.setpieces_name or '',
            'created_date': self.created_date or '',
            'last_updated': self.last_updated or '',
            'notes': self.notes or ''
        }


@dataclass
class TeamMappingRecord:
    """Data class for team mapping file records."""
    
    master_team_id: str
    canonical_name: str
    canonical_code: str
    league: str
    fantrax_name: Optional[str] = None
    fantrax_code: Optional[str] = None
    fpl_name: Optional[str] = None
    fpl_code: Optional[str] = None
    draft_name: Optional[str] = None
    draft_code: Optional[str] = None
    fixtures_name: Optional[str] = None
    fixtures_code: Optional[str] = None
    created_date: Optional[str] = None
    last_updated: Optional[str] = None
    notes: Optional[str] = None
    
    def __post_init__(self):
        """Validate the record after initialization."""
        if not self.master_team_id.startswith('team_'):
            raise ValueError(f"Invalid team ID format: {self.master_team_id}")
        
        if len(self.canonical_code) != 3:
            raise ValueError(f"Team code must be 3 characters: {self.canonical_code}")
    
    def get_aliases(self) -> Dict[str, str]:
        """Get all non-null aliases for this team."""
        aliases = {}
        for field_name, value in self.__dict__.items():
            if ('_name' in field_name or '_code' in field_name) and field_name not in ['canonical_name', 'canonical_code'] and value:
                aliases[field_name] = value
        return aliases
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for CSV writing."""
        return {
            'master_team_id': self.master_team_id,
            'canonical_name': self.canonical_name,
            'canonical_code': self.canonical_code,
            'league': self.league,
            'fantrax_name': self.fantrax_name or '',
            'fantrax_code': self.fantrax_code or '',
            'fpl_name': self.fpl_name or '',
            'fpl_code': self.fpl_code or '',
            'draft_name': self.draft_name or '',
            'draft_code': self.draft_code or '',
            'fixtures_name': self.fixtures_name or '',
            'fixtures_code': self.fixtures_code or '',
            'created_date': self.created_date or '',
            'last_updated': self.last_updated or '',
            'notes': self.notes or ''
        }


@dataclass
class ManagerMappingRecord:
    """Data class for manager mapping file records."""
    
    master_manager_id: str
    canonical_name: str
    fantrax_team_name: Optional[str] = None
    fantrax_manager_name: Optional[str] = None
    draft_team_name: Optional[str] = None
    historical_team_name: Optional[str] = None
    current_season: Optional[str] = None
    previous_season_team: Optional[str] = None
    league_code: Optional[str] = None
    status: Optional[str] = None
    created_date: Optional[str] = None
    last_updated: Optional[str] = None
    notes: Optional[str] = None
    
    def __post_init__(self):
        """Validate the record after initialization."""
        if not self.master_manager_id.startswith('manager_'):
            raise ValueError(f"Invalid manager ID format: {self.master_manager_id}")
        
        if self.status and self.status not in ['Active', 'Inactive', 'Former']:
            raise ValueError(f"Invalid status: {self.status}")
    
    def get_aliases(self) -> Dict[str, str]:
        """Get all non-null aliases for this manager."""
        aliases = {}
        for field_name, value in self.__dict__.items():
            if '_name' in field_name and field_name != 'canonical_name' and value:
                aliases[field_name] = value
        return aliases
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for CSV writing."""
        return {
            'master_manager_id': self.master_manager_id,
            'canonical_name': self.canonical_name,
            'fantrax_team_name': self.fantrax_team_name or '',
            'fantrax_manager_name': self.fantrax_manager_name or '',
            'draft_team_name': self.draft_team_name or '',
            'historical_team_name': self.historical_team_name or '',
            'current_season': self.current_season or '',
            'previous_season_team': self.previous_season_team or '',
            'league_code': self.league_code or '',
            'status': self.status or '',
            'created_date': self.created_date or '',
            'last_updated': self.last_updated or '',
            'notes': self.notes or ''
        }


class MasterIDSchema:
    """Schema validation and utilities for Master ID system."""
    
    # ID format patterns
    PLAYER_ID_PATTERN = re.compile(r'^player_\d{3}$')
    TEAM_ID_PATTERN = re.compile(r'^team_\d{3}$')
    MANAGER_ID_PATTERN = re.compile(r'^manager_\d{3}$')
    
    # Valid positions for players
    VALID_POSITIONS = {'G', 'D', 'M', 'F'}
    
    # Valid manager statuses
    VALID_MANAGER_STATUSES = {'Active', 'Inactive', 'Former'}
    
    # CSV column definitions
    PLAYER_COLUMNS = [
        'master_player_id', 'canonical_name', 'position', 'real_team_code',
        'fantrax_2025_name', 'fantrax_2024_name', 'fpl_2025_name', 'fpl_2024_name',
        'draft_2025_name', 'historical_2024_name', 'transfers_name', 'injuries_name',
        'setpieces_name', 'created_date', 'last_updated', 'notes'
    ]
    
    TEAM_COLUMNS = [
        'master_team_id', 'canonical_name', 'canonical_code', 'league',
        'fantrax_name', 'fantrax_code', 'fpl_name', 'fpl_code',
        'draft_name', 'draft_code', 'fixtures_name', 'fixtures_code',
        'created_date', 'last_updated', 'notes'
    ]
    
    MANAGER_COLUMNS = [
        'master_manager_id', 'canonical_name', 'fantrax_team_name', 'fantrax_manager_name',
        'draft_team_name', 'historical_team_name', 'current_season', 'previous_season_team',
        'league_code', 'status', 'created_date', 'last_updated', 'notes'
    ]
    
    @classmethod
    def validate_player_id(cls, player_id: str) -> bool:
        """Validate player ID format."""
        return bool(cls.PLAYER_ID_PATTERN.match(player_id))
    
    @classmethod
    def validate_team_id(cls, team_id: str) -> bool:
        """Validate team ID format."""
        return bool(cls.TEAM_ID_PATTERN.match(team_id))
    
    @classmethod
    def validate_manager_id(cls, manager_id: str) -> bool:
        """Validate manager ID format."""
        return bool(cls.MANAGER_ID_PATTERN.match(manager_id))
    
    @classmethod
    def generate_next_player_id(cls, existing_ids: List[str]) -> str:
        """Generate the next sequential player ID."""
        if not existing_ids:
            return "player_001"
        
        # Extract numeric parts and find max
        numbers = []
        for id_str in existing_ids:
            if cls.validate_player_id(id_str):
                numbers.append(int(id_str.split('_')[1]))
        
        if not numbers:
            return "player_001"
        
        next_num = max(numbers) + 1
        return f"player_{next_num:03d}"
    
    @classmethod
    def generate_next_team_id(cls, existing_ids: List[str]) -> str:
        """Generate the next sequential team ID."""
        if not existing_ids:
            return "team_001"
        
        numbers = []
        for id_str in existing_ids:
            if cls.validate_team_id(id_str):
                numbers.append(int(id_str.split('_')[1]))
        
        if not numbers:
            return "team_001"
        
        next_num = max(numbers) + 1
        return f"team_{next_num:03d}"
    
    @classmethod
    def generate_next_manager_id(cls, existing_ids: List[str]) -> str:
        """Generate the next sequential manager ID."""
        if not existing_ids:
            return "manager_001"
        
        numbers = []
        for id_str in existing_ids:
            if cls.validate_manager_id(id_str):
                numbers.append(int(id_str.split('_')[1]))
        
        if not numbers:
            return "manager_001"
        
        next_num = max(numbers) + 1
        return f"manager_{next_num:03d}"
    
    @classmethod
    def validate_csv_columns(cls, columns: List[str], entity_type: str) -> List[str]:
        """Validate CSV columns match expected schema."""
        expected_columns = {
            'player': cls.PLAYER_COLUMNS,
            'team': cls.TEAM_COLUMNS,
            'manager': cls.MANAGER_COLUMNS
        }
        
        if entity_type not in expected_columns:
            raise ValueError(f"Unknown entity type: {entity_type}")
        
        expected = set(expected_columns[entity_type])
        actual = set(columns)
        
        missing = expected - actual
        extra = actual - expected
        
        errors = []
        if missing:
            errors.append(f"Missing columns: {sorted(missing)}")
        if extra:
            errors.append(f"Extra columns: {sorted(extra)}")
        
        return errors