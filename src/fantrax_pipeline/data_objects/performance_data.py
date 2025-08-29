"""
Performance Data Objects

Time-series performance data for players, managers, and teams
with gameweek-level granularity and multi-source support.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Union
from datetime import datetime, date
from enum import Enum

from .metadata import DataSource, DataQuality


@dataclass
class PlayerPerformance:
    """
    Player performance data for a specific time period.
    
    Supports both gameweek-level and aggregated performance metrics.
    """
    
    # Identification
    master_player_id: str
    
    # Time period
    gameweek: Optional[int] = None  # None for season aggregates
    season: str = "2024-25"  # Season identifier
    date: Optional[date] = None  # Specific date if applicable
    
    # Core performance metrics
    points: Optional[int] = None  # Fantasy points
    minutes_played: Optional[int] = None
    goals: Optional[int] = None
    assists: Optional[int] = None
    clean_sheets: Optional[int] = None
    
    # Advanced metrics
    expected_goals: Optional[float] = None
    expected_assists: Optional[float] = None
    bonus_points: Optional[int] = None
    
    # Fantasy-specific metrics
    ownership_percentage: Optional[float] = None  # % of managers who own
    captain_percentage: Optional[float] = None  # % who captained
    price: Optional[float] = None  # Player price at this time
    
    # Source-specific metrics
    source_metrics: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    
    # Data quality and lineage
    data_sources: List[DataSource] = field(default_factory=list)
    data_quality: Optional[DataQuality] = None
    last_updated: datetime = field(default_factory=datetime.now)
    
    def __post_init__(self):
        """Validate the performance data."""
        if not self.master_player_id.startswith('player_'):
            raise ValueError(f"Invalid player ID format: {self.master_player_id}")
    
    def add_source_metrics(self, source: str, metrics: Dict[str, Any], 
                          data_source: DataSource) -> None:
        """Add metrics from a specific source."""
        self.source_metrics[source] = metrics
        if data_source not in self.data_sources:
            self.data_sources.append(data_source)
        self.last_updated = datetime.now()
    
    def get_total_fantasy_points(self) -> Optional[int]:
        """Calculate total fantasy points across all sources."""
        if self.points is not None:
            return self.points
        
        # Try to calculate from source metrics
        total = 0
        sources_with_points = 0
        
        for source_data in self.source_metrics.values():
            if 'points' in source_data and source_data['points'] is not None:
                total += source_data['points']
                sources_with_points += 1
        
        return total if sources_with_points > 0 else None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'master_player_id': self.master_player_id,
            'gameweek': self.gameweek,
            'season': self.season,
            'date': self.date.isoformat() if self.date else None,
            'points': self.points,
            'minutes_played': self.minutes_played,
            'goals': self.goals,
            'assists': self.assists,
            'clean_sheets': self.clean_sheets,
            'expected_goals': self.expected_goals,
            'expected_assists': self.expected_assists,
            'bonus_points': self.bonus_points,
            'ownership_percentage': self.ownership_percentage,
            'captain_percentage': self.captain_percentage,
            'price': self.price,
            'source_metrics': self.source_metrics,
            'data_sources': [ds.to_dict() for ds in self.data_sources],
            'data_quality': self.data_quality.to_dict() if self.data_quality else None,
            'last_updated': self.last_updated.isoformat()
        }


@dataclass
class ManagerPerformance:
    """
    Manager performance data for a specific time period.
    
    Tracks fantasy manager performance across leagues and gameweeks.
    """
    
    # Identification
    master_manager_id: str
    league: str  # 'fantrax', 'fpl', etc.
    
    # Time period
    gameweek: Optional[int] = None  # None for season aggregates
    season: str = "2024-25"
    date: Optional[date] = None
    
    # Performance metrics
    points: Optional[int] = None  # Total points for period
    rank: Optional[int] = None  # Current rank
    rank_change: Optional[int] = None  # Change from previous period
    
    # Team composition
    team_value: Optional[float] = None
    bank_balance: Optional[float] = None
    transfers_made: Optional[int] = None
    
    # League-specific metrics
    league_metrics: Dict[str, Any] = field(default_factory=dict)
    
    # Data quality and lineage
    data_sources: List[DataSource] = field(default_factory=list)
    data_quality: Optional[DataQuality] = None
    last_updated: datetime = field(default_factory=datetime.now)
    
    def __post_init__(self):
        """Validate the performance data."""
        if not self.master_manager_id.startswith('manager_'):
            raise ValueError(f"Invalid manager ID format: {self.master_manager_id}")
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'master_manager_id': self.master_manager_id,
            'league': self.league,
            'gameweek': self.gameweek,
            'season': self.season,
            'date': self.date.isoformat() if self.date else None,
            'points': self.points,
            'rank': self.rank,
            'rank_change': self.rank_change,
            'team_value': self.team_value,
            'bank_balance': self.bank_balance,
            'transfers_made': self.transfers_made,
            'league_metrics': self.league_metrics,
            'data_sources': [ds.to_dict() for ds in self.data_sources],
            'data_quality': self.data_quality.to_dict() if self.data_quality else None,
            'last_updated': self.last_updated.isoformat()
        }


@dataclass
class TeamPerformance:
    """
    Real team performance data for a specific time period.
    
    Tracks Premier League team performance and statistics.
    """
    
    # Identification
    master_team_id: str
    
    # Time period
    gameweek: Optional[int] = None  # None for season aggregates
    season: str = "2024-25"
    date: Optional[date] = None
    
    # League performance
    position: Optional[int] = None  # League position
    points: Optional[int] = None  # League points
    games_played: Optional[int] = None
    wins: Optional[int] = None
    draws: Optional[int] = None
    losses: Optional[int] = None
    
    # Goal statistics
    goals_for: Optional[int] = None
    goals_against: Optional[int] = None
    goal_difference: Optional[int] = None
    
    # Advanced metrics
    expected_goals_for: Optional[float] = None
    expected_goals_against: Optional[float] = None
    
    # Form metrics
    form: Optional[str] = None  # e.g., "WWDLL"
    form_points: Optional[int] = None  # Points from last 5 games
    
    # Data quality and lineage
    data_sources: List[DataSource] = field(default_factory=list)
    data_quality: Optional[DataQuality] = None
    last_updated: datetime = field(default_factory=datetime.now)
    
    def __post_init__(self):
        """Validate the performance data."""
        if not self.master_team_id.startswith('team_'):
            raise ValueError(f"Invalid team ID format: {self.master_team_id}")
    
    def calculate_points_per_game(self) -> Optional[float]:
        """Calculate points per game."""
        if self.points is not None and self.games_played and self.games_played > 0:
            return self.points / self.games_played
        return None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'master_team_id': self.master_team_id,
            'gameweek': self.gameweek,
            'season': self.season,
            'date': self.date.isoformat() if self.date else None,
            'position': self.position,
            'points': self.points,
            'games_played': self.games_played,
            'wins': self.wins,
            'draws': self.draws,
            'losses': self.losses,
            'goals_for': self.goals_for,
            'goals_against': self.goals_against,
            'goal_difference': self.goal_difference,
            'expected_goals_for': self.expected_goals_for,
            'expected_goals_against': self.expected_goals_against,
            'form': self.form,
            'form_points': self.form_points,
            'points_per_game': self.calculate_points_per_game(),
            'data_sources': [ds.to_dict() for ds in self.data_sources],
            'data_quality': self.data_quality.to_dict() if self.data_quality else None,
            'last_updated': self.last_updated.isoformat()
        }