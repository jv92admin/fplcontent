"""
Fixture and Match Data Objects

Handles fixture information, match results, and detailed player
performance within specific matches.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from datetime import datetime
from enum import Enum

from .metadata import DataSource, DataQuality


class FixtureStatus(Enum):
    """Fixture status."""
    SCHEDULED = "scheduled"
    LIVE = "live"
    FINISHED = "finished"
    POSTPONED = "postponed"
    CANCELLED = "cancelled"


@dataclass
class PlayerMatchStats:
    """
    Individual player statistics from a specific match.
    
    Based on FPL fixture stats structure.
    """
    
    master_player_id: str
    fixture_id: str
    
    # Basic stats
    goals_scored: int = 0
    assists: int = 0
    own_goals: int = 0
    penalties_saved: int = 0
    penalties_missed: int = 0
    yellow_cards: int = 0
    red_cards: int = 0
    saves: int = 0
    bonus: int = 0
    bps: int = 0  # Bonus points system score
    
    # Advanced stats
    defensive_contribution: int = 0
    
    # Match context
    minutes_played: Optional[int] = None
    was_home: bool = True
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'master_player_id': self.master_player_id,
            'fixture_id': self.fixture_id,
            'goals_scored': self.goals_scored,
            'assists': self.assists,
            'own_goals': self.own_goals,
            'penalties_saved': self.penalties_saved,
            'penalties_missed': self.penalties_missed,
            'yellow_cards': self.yellow_cards,
            'red_cards': self.red_cards,
            'saves': self.saves,
            'bonus': self.bonus,
            'bps': self.bps,
            'defensive_contribution': self.defensive_contribution,
            'minutes_played': self.minutes_played,
            'was_home': self.was_home
        }


@dataclass
class Fixture:
    """
    Football fixture with detailed match information.
    
    Based on FPL fixtures API structure.
    """
    
    # Core identification
    fixture_id: str  # Unique fixture identifier
    fpl_fixture_id: Optional[int] = None  # Original FPL ID
    
    # Teams
    home_team_id: str  # Master team ID
    away_team_id: str  # Master team ID
    
    # Timing
    gameweek: Optional[int] = None
    season: str = "2024-25"
    kickoff_time: Optional[datetime] = None
    
    # Match status
    status: FixtureStatus = FixtureStatus.SCHEDULED
    finished: bool = False
    finished_provisional: bool = False
    started: bool = False
    minutes: Optional[int] = None
    
    # Scores
    home_score: Optional[int] = None
    away_score: Optional[int] = None
    
    # Difficulty ratings (from FPL)
    home_difficulty: Optional[int] = None  # 1-5 scale
    away_difficulty: Optional[int] = None  # 1-5 scale
    
    # Player statistics (from FPL fixture stats)
    player_stats: List[PlayerMatchStats] = field(default_factory=list)
    
    # Raw fixture data
    raw_fixture_data: Optional[Dict[str, Any]] = None
    
    # Data quality and lineage
    data_sources: List[DataSource] = field(default_factory=list)
    data_quality: Optional[DataQuality] = None
    last_updated: datetime = field(default_factory=datetime.now)
    
    def add_player_stats_from_fpl(self, fpl_stats: List[Dict[str, Any]]) -> None:
        """
        Add player statistics from FPL fixture stats.
        
        Args:
            fpl_stats: List of stat dictionaries from FPL API
        """
        # Clear existing stats
        self.player_stats.clear()
        
        # Process each stat type
        stat_map = {
            'goals_scored': 'goals_scored',
            'assists': 'assists',
            'own_goals': 'own_goals',
            'penalties_saved': 'penalties_saved',
            'penalties_missed': 'penalties_missed',
            'yellow_cards': 'yellow_cards',
            'red_cards': 'red_cards',
            'saves': 'saves',
            'bonus': 'bonus',
            'bps': 'bps',
            'defensive_contribution': 'defensive_contribution'
        }
        
        # Collect all player stats
        player_data = {}
        
        for stat_group in fpl_stats:
            stat_name = stat_group.get('identifier')
            if stat_name not in stat_map:
                continue
            
            # Process home team stats
            for player_stat in stat_group.get('h', []):
                player_id = f"player_{player_stat['element']:03d}"  # Convert to Master ID format
                if player_id not in player_data:
                    player_data[player_id] = {'was_home': True}
                player_data[player_id][stat_map[stat_name]] = player_stat['value']
            
            # Process away team stats
            for player_stat in stat_group.get('a', []):
                player_id = f"player_{player_stat['element']:03d}"  # Convert to Master ID format
                if player_id not in player_data:
                    player_data[player_id] = {'was_home': False}
                player_data[player_id][stat_map[stat_name]] = player_stat['value']
        
        # Create PlayerMatchStats objects
        for player_id, stats in player_data.items():
            player_stats = PlayerMatchStats(
                master_player_id=player_id,
                fixture_id=self.fixture_id,
                was_home=stats.get('was_home', True),
                goals_scored=stats.get('goals_scored', 0),
                assists=stats.get('assists', 0),
                own_goals=stats.get('own_goals', 0),
                penalties_saved=stats.get('penalties_saved', 0),
                penalties_missed=stats.get('penalties_missed', 0),
                yellow_cards=stats.get('yellow_cards', 0),
                red_cards=stats.get('red_cards', 0),
                saves=stats.get('saves', 0),
                bonus=stats.get('bonus', 0),
                bps=stats.get('bps', 0),
                defensive_contribution=stats.get('defensive_contribution', 0)
            )
            self.player_stats.append(player_stats)
    
    def get_player_stats(self, master_player_id: str) -> Optional[PlayerMatchStats]:
        """Get stats for a specific player in this fixture."""
        for stats in self.player_stats:
            if stats.master_player_id == master_player_id:
                return stats
        return None
    
    def get_home_players(self) -> List[PlayerMatchStats]:
        """Get stats for all home team players."""
        return [stats for stats in self.player_stats if stats.was_home]
    
    def get_away_players(self) -> List[PlayerMatchStats]:
        """Get stats for all away team players."""
        return [stats for stats in self.player_stats if not stats.was_home]
    
    def is_finished(self) -> bool:
        """Check if fixture is finished."""
        return self.finished
    
    def get_result(self) -> Optional[str]:
        """Get match result (H/A/D for home/away/draw)."""
        if not self.is_finished() or self.home_score is None or self.away_score is None:
            return None
        
        if self.home_score > self.away_score:
            return "H"
        elif self.away_score > self.home_score:
            return "A"
        else:
            return "D"
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'fixture_id': self.fixture_id,
            'fpl_fixture_id': self.fpl_fixture_id,
            'home_team_id': self.home_team_id,
            'away_team_id': self.away_team_id,
            'gameweek': self.gameweek,
            'season': self.season,
            'kickoff_time': self.kickoff_time.isoformat() if self.kickoff_time else None,
            'status': self.status.value,
            'finished': self.finished,
            'finished_provisional': self.finished_provisional,
            'started': self.started,
            'minutes': self.minutes,
            'home_score': self.home_score,
            'away_score': self.away_score,
            'home_difficulty': self.home_difficulty,
            'away_difficulty': self.away_difficulty,
            'result': self.get_result(),
            'player_stats': [stats.to_dict() for stats in self.player_stats],
            'raw_fixture_data': self.raw_fixture_data,
            'data_sources': [ds.to_dict() for ds in self.data_sources],
            'data_quality': self.data_quality.to_dict() if self.data_quality else None,
            'last_updated': self.last_updated.isoformat()
        }


@dataclass
class GameweekInfo:
    """
    Information about a specific gameweek.
    
    Based on FPL events/gameweeks data.
    """
    
    gameweek: int
    season: str = "2024-25"
    
    # Gameweek metadata
    name: str = ""  # e.g., "Gameweek 1"
    deadline_time: Optional[datetime] = None
    finished: bool = False
    is_current: bool = False
    is_next: bool = False
    is_previous: bool = False
    
    # Gameweek statistics
    average_entry_score: Optional[int] = None
    highest_score: Optional[int] = None
    highest_scoring_entry: Optional[int] = None
    most_captained: Optional[int] = None  # Player ID
    most_selected: Optional[int] = None  # Player ID
    most_transferred_in: Optional[int] = None  # Player ID
    most_vice_captained: Optional[int] = None  # Player ID
    
    # Chip usage
    chip_plays: List[Dict[str, Any]] = field(default_factory=list)
    
    # Transfer activity
    transfers_made: Optional[int] = None
    
    # Raw gameweek data
    raw_gameweek_data: Optional[Dict[str, Any]] = None
    
    # Data quality and lineage
    data_sources: List[DataSource] = field(default_factory=list)
    last_updated: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'gameweek': self.gameweek,
            'season': self.season,
            'name': self.name,
            'deadline_time': self.deadline_time.isoformat() if self.deadline_time else None,
            'finished': self.finished,
            'is_current': self.is_current,
            'is_next': self.is_next,
            'is_previous': self.is_previous,
            'average_entry_score': self.average_entry_score,
            'highest_score': self.highest_score,
            'highest_scoring_entry': self.highest_scoring_entry,
            'most_captained': self.most_captained,
            'most_selected': self.most_selected,
            'most_transferred_in': self.most_transferred_in,
            'most_vice_captained': self.most_vice_captained,
            'chip_plays': self.chip_plays,
            'transfers_made': self.transfers_made,
            'raw_gameweek_data': self.raw_gameweek_data,
            'data_sources': [ds.to_dict() for ds in self.data_sources],
            'last_updated': self.last_updated.isoformat()
        }