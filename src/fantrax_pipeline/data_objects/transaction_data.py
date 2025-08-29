"""
Transaction and Ownership Data Objects

Tracks player transactions, ownership history, and transfer activity
across fantasy leagues with complete audit trails.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Union
from datetime import datetime, date
from enum import Enum

from .metadata import DataSource, DataQuality


class TransactionType(Enum):
    """Types of fantasy transactions."""
    TRANSFER = "transfer"  # Player moved between managers
    WAIVER = "waiver"  # Player picked up from waivers
    FREE_AGENT = "free_agent"  # Player picked up as free agent
    DROP = "drop"  # Player dropped to waivers
    TRADE = "trade"  # Multi-player trade between managers
    DRAFT = "draft"  # Initial draft pick


class TransactionStatus(Enum):
    """Status of a transaction."""
    PENDING = "pending"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"


@dataclass
class Transaction:
    """
    Represents a single fantasy transaction.
    
    Tracks all player movements with complete audit trail.
    """
    
    # Identification
    transaction_id: str  # Unique transaction identifier
    league: str  # 'fantrax', 'fpl', etc.
    
    # Transaction details
    transaction_type: TransactionType
    transaction_date: datetime
    status: TransactionStatus = TransactionStatus.COMPLETED
    effective_date: Optional[datetime] = None  # When it takes effect
    gameweek: Optional[int] = None
    season: str = "2024-25"
    
    # Parties involved
    from_manager_id: Optional[str] = None  # Master manager ID (None for waivers)
    to_manager_id: Optional[str] = None  # Master manager ID (None for drops)
    
    # Players involved
    players_in: List[str] = field(default_factory=list)  # Master player IDs acquired
    players_out: List[str] = field(default_factory=list)  # Master player IDs released
    
    # Financial details
    cost: Optional[float] = None  # Cost of transaction (waiver priority, etc.)
    
    # Additional details
    notes: Optional[str] = None
    source_transaction_id: Optional[str] = None  # Original ID from source system
    
    # Data quality and lineage
    data_sources: List[DataSource] = field(default_factory=list)
    data_quality: Optional[DataQuality] = None
    last_updated: datetime = field(default_factory=datetime.now)
    
    def __post_init__(self):
        """Validate the transaction data."""
        if self.from_manager_id and not self.from_manager_id.startswith('manager_'):
            raise ValueError(f"Invalid from_manager_id format: {self.from_manager_id}")
        
        if self.to_manager_id and not self.to_manager_id.startswith('manager_'):
            raise ValueError(f"Invalid to_manager_id format: {self.to_manager_id}")
        
        for player_id in self.players_in + self.players_out:
            if not player_id.startswith('player_'):
                raise ValueError(f"Invalid player ID format: {player_id}")
    
    def get_all_players(self) -> List[str]:
        """Get all players involved in the transaction."""
        return list(set(self.players_in + self.players_out))
    
    def get_all_managers(self) -> List[str]:
        """Get all managers involved in the transaction."""
        managers = []
        if self.from_manager_id:
            managers.append(self.from_manager_id)
        if self.to_manager_id:
            managers.append(self.to_manager_id)
        return list(set(managers))
    
    def is_trade(self) -> bool:
        """Check if this is a trade between managers."""
        return (self.transaction_type == TransactionType.TRADE or 
                (self.from_manager_id and self.to_manager_id and 
                 len(self.players_in) > 0 and len(self.players_out) > 0))
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'transaction_id': self.transaction_id,
            'league': self.league,
            'transaction_type': self.transaction_type.value,
            'status': self.status.value,
            'transaction_date': self.transaction_date.isoformat(),
            'effective_date': self.effective_date.isoformat() if self.effective_date else None,
            'gameweek': self.gameweek,
            'season': self.season,
            'from_manager_id': self.from_manager_id,
            'to_manager_id': self.to_manager_id,
            'players_in': self.players_in,
            'players_out': self.players_out,
            'cost': self.cost,
            'notes': self.notes,
            'source_transaction_id': self.source_transaction_id,
            'data_sources': [ds.to_dict() for ds in self.data_sources],
            'data_quality': self.data_quality.to_dict() if self.data_quality else None,
            'last_updated': self.last_updated.isoformat()
        }


@dataclass
class Ownership:
    """
    Represents player ownership at a specific point in time.
    
    Tracks who owns which players and when.
    """
    
    # Identification
    master_player_id: str
    master_manager_id: str
    league: str
    
    # Timing
    start_date: datetime  # When ownership began
    end_date: Optional[datetime] = None  # When ownership ended (None = current)
    start_gameweek: Optional[int] = None
    end_gameweek: Optional[int] = None
    season: str = "2024-25"
    
    # Ownership details
    acquisition_type: TransactionType = TransactionType.TRANSFER
    acquisition_cost: Optional[float] = None
    
    # Performance during ownership
    points_earned: Optional[int] = None  # Points earned while owned
    games_played: Optional[int] = None  # Games played while owned
    
    # Data quality and lineage
    data_sources: List[DataSource] = field(default_factory=list)
    data_quality: Optional[DataQuality] = None
    last_updated: datetime = field(default_factory=datetime.now)
    
    def __post_init__(self):
        """Validate the ownership data."""
        if not self.master_player_id.startswith('player_'):
            raise ValueError(f"Invalid player ID format: {self.master_player_id}")
        
        if not self.master_manager_id.startswith('manager_'):
            raise ValueError(f"Invalid manager ID format: {self.master_manager_id}")
    
    def is_current_ownership(self) -> bool:
        """Check if this represents current ownership."""
        return self.end_date is None
    
    def get_ownership_duration_days(self) -> Optional[int]:
        """Get ownership duration in days."""
        if self.end_date:
            return (self.end_date - self.start_date).days
        else:
            return (datetime.now() - self.start_date).days
    
    def get_ownership_duration_gameweeks(self) -> Optional[int]:
        """Get ownership duration in gameweeks."""
        if self.start_gameweek and self.end_gameweek:
            return self.end_gameweek - self.start_gameweek + 1
        return None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'master_player_id': self.master_player_id,
            'master_manager_id': self.master_manager_id,
            'league': self.league,
            'start_date': self.start_date.isoformat(),
            'end_date': self.end_date.isoformat() if self.end_date else None,
            'start_gameweek': self.start_gameweek,
            'end_gameweek': self.end_gameweek,
            'season': self.season,
            'acquisition_type': self.acquisition_type.value,
            'acquisition_cost': self.acquisition_cost,
            'points_earned': self.points_earned,
            'games_played': self.games_played,
            'ownership_duration_days': self.get_ownership_duration_days(),
            'ownership_duration_gameweeks': self.get_ownership_duration_gameweeks(),
            'is_current': self.is_current_ownership(),
            'data_sources': [ds.to_dict() for ds in self.data_sources],
            'data_quality': self.data_quality.to_dict() if self.data_quality else None,
            'last_updated': self.last_updated.isoformat()
        }


@dataclass
class TransferHistory:
    """
    Aggregated transfer history for analysis.
    
    Provides summary statistics and trends for players and managers.
    """
    
    # Identification
    entity_id: str  # Master player ID or manager ID
    entity_type: str  # 'player' or 'manager'
    league: str
    season: str = "2024-25"
    
    # Transfer statistics
    total_transfers: int = 0
    transfers_in: int = 0  # Times acquired
    transfers_out: int = 0  # Times released
    
    # Timing statistics
    average_ownership_duration: Optional[float] = None  # Days
    shortest_ownership: Optional[int] = None  # Days
    longest_ownership: Optional[int] = None  # Days
    
    # Performance statistics
    total_points_while_owned: Optional[int] = None
    average_points_per_ownership: Optional[float] = None
    
    # Popular periods
    most_owned_gameweeks: List[int] = field(default_factory=list)
    least_owned_gameweeks: List[int] = field(default_factory=list)
    
    # Data quality and lineage
    data_sources: List[DataSource] = field(default_factory=list)
    data_quality: Optional[DataQuality] = None
    last_updated: datetime = field(default_factory=datetime.now)
    
    def calculate_transfer_rate(self) -> float:
        """Calculate transfer rate (transfers per gameweek)."""
        # Assuming 38 gameweeks in a season
        return self.total_transfers / 38.0
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'entity_id': self.entity_id,
            'entity_type': self.entity_type,
            'league': self.league,
            'season': self.season,
            'total_transfers': self.total_transfers,
            'transfers_in': self.transfers_in,
            'transfers_out': self.transfers_out,
            'average_ownership_duration': self.average_ownership_duration,
            'shortest_ownership': self.shortest_ownership,
            'longest_ownership': self.longest_ownership,
            'total_points_while_owned': self.total_points_while_owned,
            'average_points_per_ownership': self.average_points_per_ownership,
            'most_owned_gameweeks': self.most_owned_gameweeks,
            'least_owned_gameweeks': self.least_owned_gameweeks,
            'transfer_rate': self.calculate_transfer_rate(),
            'data_sources': [ds.to_dict() for ds in self.data_sources],
            'data_quality': self.data_quality.to_dict() if self.data_quality else None,
            'last_updated': self.last_updated.isoformat()
        }