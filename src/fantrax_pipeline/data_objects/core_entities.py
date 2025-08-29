"""
Core Entity Data Objects

Standardized representations of players, managers, and teams with
Master ID integration and multi-source data support.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Union
from datetime import datetime, date
from enum import Enum

from .metadata import DataSource, DataQuality


class Position(Enum):
    """Player positions."""
    GOALKEEPER = "G"
    DEFENDER = "D" 
    MIDFIELDER = "M"
    FORWARD = "F"


class PlayerStatus(Enum):
    """Player availability status."""
    AVAILABLE = "available"
    INJURED = "injured"
    SUSPENDED = "suspended"
    DOUBTFUL = "doubtful"
    UNAVAILABLE = "unavailable"


@dataclass
class StandardizedPlayer:
    """
    Standardized player data object with Master ID integration.
    
    Based on actual FPL and Fantrax API data structures.
    Combines data from multiple sources with proper attribution.
    """
    
    # Core identification
    master_player_id: str
    canonical_name: str
    
    # Basic attributes
    position: Position
    real_team_code: str  # 3-letter team code (ARS, LIV, etc.)
    
    # === CORE FPL DATA (from bootstrap-static) ===
    # Pricing and ownership
    current_price: Optional[float] = None  # now_cost / 10 (in millions)
    total_points: Optional[int] = None
    form: Optional[float] = None  # Recent form score
    points_per_game: Optional[float] = None
    selected_by_percent: Optional[float] = None  # Ownership percentage
    
    # Basic performance stats
    goals_scored: Optional[int] = None
    assists: Optional[int] = None
    clean_sheets: Optional[int] = None
    goals_conceded: Optional[int] = None
    saves: Optional[int] = None
    yellow_cards: Optional[int] = None
    red_cards: Optional[int] = None
    bonus: Optional[int] = None
    bps: Optional[int] = None  # Bonus points system
    minutes: Optional[int] = None
    starts: Optional[int] = None
    
    # === ADVANCED FPL METRICS ===
    # Expected stats
    expected_goals: Optional[float] = None
    expected_assists: Optional[float] = None
    expected_goals_conceded: Optional[float] = None
    expected_goal_involvements: Optional[float] = None
    
    # Per-90 stats
    clean_sheets_per_90: Optional[float] = None
    goals_conceded_per_90: Optional[float] = None
    saves_per_90: Optional[float] = None
    expected_goals_per_90: Optional[float] = None
    expected_assists_per_90: Optional[float] = None
    expected_goals_conceded_per_90: Optional[float] = None
    
    # ICT Index components
    ict_index: Optional[float] = None
    influence: Optional[float] = None
    creativity: Optional[float] = None
    threat: Optional[float] = None
    
    # Rankings
    form_rank: Optional[int] = None
    form_rank_type: Optional[int] = None
    ict_index_rank: Optional[int] = None
    ict_index_rank_type: Optional[int] = None
    creativity_rank: Optional[int] = None
    threat_rank: Optional[int] = None
    influence_rank: Optional[int] = None
    points_per_game_rank: Optional[int] = None
    selected_rank: Optional[int] = None
    
    # Transfer activity
    transfers_in: Optional[int] = None
    transfers_out: Optional[int] = None
    transfers_in_event: Optional[int] = None  # This gameweek
    transfers_out_event: Optional[int] = None
    
    # Expected points
    ep_this: Optional[float] = None  # Expected points this gameweek
    ep_next: Optional[float] = None  # Expected points next gameweek
    
    # Dream team
    dreamteam_count: Optional[int] = None
    in_dreamteam: Optional[bool] = None
    
    # Detailed defensive stats
    recoveries: Optional[int] = None
    tackles: Optional[int] = None
    clearances_blocks_interceptions: Optional[int] = None
    defensive_contribution: Optional[int] = None
    defensive_contribution_per_90: Optional[float] = None
    
    # Penalties and set pieces
    penalties_missed: Optional[int] = None
    penalties_saved: Optional[int] = None
    own_goals: Optional[int] = None
    
    # Availability and status
    status: Optional[str] = None  # FPL status code (a=available, d=doubtful, i=injured, etc.)
    chance_of_playing_this_round: Optional[int] = None
    chance_of_playing_next_round: Optional[int] = None
    news: Optional[str] = None  # Injury/news text
    news_added: Optional[datetime] = None
    
    # Value metrics
    value_form: Optional[float] = None
    value_season: Optional[float] = None
    cost_change_start: Optional[int] = None
    cost_change_event: Optional[int] = None
    cost_change_start_fall: Optional[int] = None
    cost_change_event_fall: Optional[int] = None
    
    # Player metadata
    birth_date: Optional[date] = None
    squad_number: Optional[int] = None
    team_join_date: Optional[date] = None
    can_select: Optional[bool] = None
    can_transact: Optional[bool] = None
    
    # Source-specific data (preserves all original data)
    fpl_data: Optional[Dict[str, Any]] = None  # Raw FPL data
    fantrax_data: Optional[Dict[str, Any]] = None  # Raw Fantrax data
    historical_data: Optional[Dict[str, Any]] = None  # Historical CSV data
    
    # Data quality and lineage
    data_sources: List[DataSource] = field(default_factory=list)
    data_quality: Optional[DataQuality] = None
    last_updated: datetime = field(default_factory=datetime.now)
    
    # Additional attributes (extensible)
    attributes: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        """Validate the player data."""
        if not self.master_player_id.startswith('player_'):
            raise ValueError(f"Invalid player ID format: {self.master_player_id}")
        
        if len(self.real_team_code) != 3:
            raise ValueError(f"Team code must be 3 characters: {self.real_team_code}")
    
    def add_fpl_data(self, fpl_player: 'FPLPlayerData', data_source: DataSource) -> None:
        """Add FPL data from FPLPlayerData object."""
        # Map FPL fields to standardized fields
        self.current_price = fpl_player.price
        self.total_points = fpl_player.total_points
        self.selected_by_percent = fpl_player.selected_by_percent
        
        # Store raw FPL data
        self.fpl_data = fpl_player.raw_fpl_data or {}
        
        # Extract ALL fields from raw FPL data if available
        if self.fpl_data:
            # Basic stats
            self.form = self._safe_float(self.fpl_data.get('form'))
            self.points_per_game = self._safe_float(self.fpl_data.get('points_per_game'))
            self.goals_scored = self.fpl_data.get('goals_scored')
            self.assists = self.fpl_data.get('assists')
            self.clean_sheets = self.fpl_data.get('clean_sheets')
            self.goals_conceded = self.fpl_data.get('goals_conceded')
            self.saves = self.fpl_data.get('saves')
            self.yellow_cards = self.fpl_data.get('yellow_cards')
            self.red_cards = self.fpl_data.get('red_cards')
            self.bonus = self.fpl_data.get('bonus')
            self.bps = self.fpl_data.get('bps')
            self.minutes = self.fpl_data.get('minutes')
            self.starts = self.fpl_data.get('starts')
            
            # Expected stats
            self.expected_goals = self._safe_float(self.fpl_data.get('expected_goals'))
            self.expected_assists = self._safe_float(self.fpl_data.get('expected_assists'))
            self.expected_goals_conceded = self._safe_float(self.fpl_data.get('expected_goals_conceded'))
            self.expected_goal_involvements = self._safe_float(self.fpl_data.get('expected_goal_involvements'))
            
            # Per-90 stats
            self.clean_sheets_per_90 = self.fpl_data.get('clean_sheets_per_90')
            self.goals_conceded_per_90 = self.fpl_data.get('goals_conceded_per_90')
            self.saves_per_90 = self.fpl_data.get('saves_per_90')
            self.expected_goals_per_90 = self.fpl_data.get('expected_goals_per_90')
            self.expected_assists_per_90 = self.fpl_data.get('expected_assists_per_90')
            self.expected_goals_conceded_per_90 = self.fpl_data.get('expected_goals_conceded_per_90')
            
            # ICT components
            self.ict_index = self._safe_float(self.fpl_data.get('ict_index'))
            self.influence = self._safe_float(self.fpl_data.get('influence'))
            self.creativity = self._safe_float(self.fpl_data.get('creativity'))
            self.threat = self._safe_float(self.fpl_data.get('threat'))
            
            # Rankings
            self.form_rank = self.fpl_data.get('form_rank')
            self.form_rank_type = self.fpl_data.get('form_rank_type')
            self.ict_index_rank = self.fpl_data.get('ict_index_rank')
            self.ict_index_rank_type = self.fpl_data.get('ict_index_rank_type')
            self.creativity_rank = self.fpl_data.get('creativity_rank')
            self.creativity_rank_type = self.fpl_data.get('creativity_rank_type')
            self.threat_rank = self.fpl_data.get('threat_rank')
            self.threat_rank_type = self.fpl_data.get('threat_rank_type')
            self.influence_rank = self.fpl_data.get('influence_rank')
            self.influence_rank_type = self.fpl_data.get('influence_rank_type')
            self.points_per_game_rank = self.fpl_data.get('points_per_game_rank')
            self.points_per_game_rank_type = self.fpl_data.get('points_per_game_rank_type')
            self.selected_rank = self.fpl_data.get('selected_rank')
            self.selected_rank_type = self.fpl_data.get('selected_rank_type')
            
            # Transfer activity
            self.transfers_in = self.fpl_data.get('transfers_in')
            self.transfers_out = self.fpl_data.get('transfers_out')
            self.transfers_in_event = self.fpl_data.get('transfers_in_event')
            self.transfers_out_event = self.fpl_data.get('transfers_out_event')
            
            # Expected points
            self.ep_this = self._safe_float(self.fpl_data.get('ep_this'))
            self.ep_next = self._safe_float(self.fpl_data.get('ep_next'))
            
            # Dream team
            self.dreamteam_count = self.fpl_data.get('dreamteam_count')
            self.in_dreamteam = self.fpl_data.get('in_dreamteam')
            
            # Detailed defensive stats
            self.recoveries = self.fpl_data.get('recoveries')
            self.tackles = self.fpl_data.get('tackles')
            self.clearances_blocks_interceptions = self.fpl_data.get('clearances_blocks_interceptions')
            self.defensive_contribution = self.fpl_data.get('defensive_contribution')
            self.defensive_contribution_per_90 = self.fpl_data.get('defensive_contribution_per_90')
            
            # Penalties and set pieces
            self.penalties_missed = self.fpl_data.get('penalties_missed')
            self.penalties_saved = self.fpl_data.get('penalties_saved')
            self.own_goals = self.fpl_data.get('own_goals')
            
            # Availability and status
            self.status = self.fpl_data.get('status')
            self.chance_of_playing_this_round = self.fpl_data.get('chance_of_playing_this_round')
            self.chance_of_playing_next_round = self.fpl_data.get('chance_of_playing_next_round')
            self.news = self.fpl_data.get('news')
            self.news_added = self._parse_date(self.fpl_data.get('news_added'))
            
            # Value metrics
            self.value_form = self._safe_float(self.fpl_data.get('value_form'))
            self.value_season = self._safe_float(self.fpl_data.get('value_season'))
            self.cost_change_start = self.fpl_data.get('cost_change_start')
            self.cost_change_event = self.fpl_data.get('cost_change_event')
            self.cost_change_start_fall = self.fpl_data.get('cost_change_start_fall')
            self.cost_change_event_fall = self.fpl_data.get('cost_change_event_fall')
            
            # Player metadata
            self.birth_date = self._parse_date(self.fpl_data.get('birth_date'))
            self.squad_number = self.fpl_data.get('squad_number')
            self.team_join_date = self._parse_date(self.fpl_data.get('team_join_date'))
            self.can_select = self.fpl_data.get('can_select')
            self.can_transact = self.fpl_data.get('can_transact')
        
        if data_source not in self.data_sources:
            self.data_sources.append(data_source)
        self.last_updated = datetime.now()
    
    def add_fantrax_data(self, fantrax_player: 'FantraxPlayerData', data_source: DataSource) -> None:
        """Add Fantrax data from FantraxPlayerData object."""
        # Store raw Fantrax data
        self.fantrax_data = fantrax_player.raw_fantrax_data or {}
        
        # Fantrax has different data structure - store in attributes
        self.attributes['fantrax_status'] = fantrax_player.status
        
        if data_source not in self.data_sources:
            self.data_sources.append(data_source)
        self.last_updated = datetime.now()
    
    def has_fpl_data(self) -> bool:
        """Check if player has FPL data."""
        return self.fpl_data is not None
    
    def has_fantrax_data(self) -> bool:
        """Check if player has Fantrax data."""
        return self.fantrax_data is not None
    
    def _safe_float(self, value: Any) -> Optional[float]:
        """Safely convert value to float."""
        if value is None or value == '':
            return None
        try:
            return float(value)
        except (ValueError, TypeError):
            return None
    
    def _parse_date(self, date_str: Optional[str]) -> Optional[date]:
        """Parse date string to date object."""
        if not date_str:
            return None
        try:
            # Handle different date formats
            if 'T' in date_str:
                return datetime.fromisoformat(date_str.replace('Z', '+00:00')).date()
            else:
                return datetime.strptime(date_str, '%Y-%m-%d').date()
        except (ValueError, TypeError):
            return None
    
    def get_all_names(self) -> List[str]:
        """Get all known names for this player across sources."""
        names = [self.canonical_name]
        
        for source_data in self.source_data.values():
            if 'name' in source_data:
                names.append(source_data['name'])
            if 'display_name' in source_data:
                names.append(source_data['display_name'])
        
        return list(set(names))  # Remove duplicates
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            # Core identification
            'master_player_id': self.master_player_id,
            'canonical_name': self.canonical_name,
            'position': self.position.value,
            'real_team_code': self.real_team_code,
            
            # Basic FPL metrics
            'current_price': self.current_price,
            'total_points': self.total_points,
            'form': self.form,
            'points_per_game': self.points_per_game,
            'selected_by_percent': self.selected_by_percent,
            
            # Performance stats
            'goals_scored': self.goals_scored,
            'assists': self.assists,
            'clean_sheets': self.clean_sheets,
            'goals_conceded': self.goals_conceded,
            'saves': self.saves,
            'yellow_cards': self.yellow_cards,
            'red_cards': self.red_cards,
            'bonus': self.bonus,
            'bps': self.bps,
            'minutes': self.minutes,
            'starts': self.starts,
            
            # Expected stats
            'expected_goals': self.expected_goals,
            'expected_assists': self.expected_assists,
            'expected_goals_conceded': self.expected_goals_conceded,
            'expected_goal_involvements': self.expected_goal_involvements,
            
            # Per-90 stats
            'clean_sheets_per_90': self.clean_sheets_per_90,
            'goals_conceded_per_90': self.goals_conceded_per_90,
            'saves_per_90': self.saves_per_90,
            'expected_goals_per_90': self.expected_goals_per_90,
            'expected_assists_per_90': self.expected_assists_per_90,
            'expected_goals_conceded_per_90': self.expected_goals_conceded_per_90,
            
            # ICT components
            'ict_index': self.ict_index,
            'influence': self.influence,
            'creativity': self.creativity,
            'threat': self.threat,
            
            # Rankings
            'form_rank': self.form_rank,
            'ict_index_rank': self.ict_index_rank,
            'creativity_rank': self.creativity_rank,
            'threat_rank': self.threat_rank,
            'influence_rank': self.influence_rank,
            'points_per_game_rank': self.points_per_game_rank,
            'selected_rank': self.selected_rank,
            
            # Transfer activity
            'transfers_in': self.transfers_in,
            'transfers_out': self.transfers_out,
            'transfers_in_event': self.transfers_in_event,
            'transfers_out_event': self.transfers_out_event,
            
            # Expected points
            'ep_this': self.ep_this,
            'ep_next': self.ep_next,
            
            # Dream team
            'dreamteam_count': self.dreamteam_count,
            'in_dreamteam': self.in_dreamteam,
            
            # Detailed defensive stats
            'recoveries': self.recoveries,
            'tackles': self.tackles,
            'clearances_blocks_interceptions': self.clearances_blocks_interceptions,
            'defensive_contribution': self.defensive_contribution,
            'defensive_contribution_per_90': self.defensive_contribution_per_90,
            
            # Penalties and set pieces
            'penalties_missed': self.penalties_missed,
            'penalties_saved': self.penalties_saved,
            'own_goals': self.own_goals,
            
            # Availability
            'status': self.status,
            'chance_of_playing_this_round': self.chance_of_playing_this_round,
            'chance_of_playing_next_round': self.chance_of_playing_next_round,
            'news': self.news,
            'news_added': self.news_added.isoformat() if self.news_added else None,
            
            # Value metrics
            'value_form': self.value_form,
            'value_season': self.value_season,
            'cost_change_start': self.cost_change_start,
            'cost_change_event': self.cost_change_event,
            'cost_change_start_fall': self.cost_change_start_fall,
            'cost_change_event_fall': self.cost_change_event_fall,
            
            # Player metadata
            'birth_date': self.birth_date.isoformat() if self.birth_date else None,
            'squad_number': self.squad_number,
            'team_join_date': self.team_join_date.isoformat() if self.team_join_date else None,
            'can_select': self.can_select,
            'can_transact': self.can_transact,
            
            # Raw source data (preserves everything)
            'fpl_data': self.fpl_data,
            'fantrax_data': self.fantrax_data,
            'historical_data': self.historical_data,
            
            # Metadata
            'data_sources': [ds.to_dict() for ds in self.data_sources],
            'data_quality': self.data_quality.to_dict() if self.data_quality else None,
            'last_updated': self.last_updated.isoformat(),
            'attributes': self.attributes
        }


@dataclass
class StandardizedManager:
    """
    Standardized manager data object with Master ID integration.
    
    Represents fantasy managers across FPL and Fantrax leagues.
    """
    
    # Core identification
    master_manager_id: str
    canonical_name: str
    
    # Current season data
    current_team_name: Optional[str] = None
    total_points: Optional[int] = None
    current_rank: Optional[int] = None
    
    # League participation
    leagues: List[str] = field(default_factory=list)  # ['fantrax', 'fpl']
    
    # Source-specific data
    source_data: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    
    # Data quality and lineage
    data_sources: List[DataSource] = field(default_factory=list)
    data_quality: Optional[DataQuality] = None
    last_updated: datetime = field(default_factory=datetime.now)
    
    # Additional attributes
    attributes: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        """Validate the manager data."""
        if not self.master_manager_id.startswith('manager_'):
            raise ValueError(f"Invalid manager ID format: {self.master_manager_id}")
    
    def add_source_data(self, source: str, data: Dict[str, Any], 
                       data_source: DataSource) -> None:
        """Add data from a specific source."""
        self.source_data[source] = data
        if data_source not in self.data_sources:
            self.data_sources.append(data_source)
        if source not in self.leagues:
            self.leagues.append(source)
        self.last_updated = datetime.now()
    
    def get_source_data(self, source: str) -> Optional[Dict[str, Any]]:
        """Get data from a specific source."""
        return self.source_data.get(source)
    
    def has_source(self, source: str) -> bool:
        """Check if manager has data from a specific source."""
        return source in self.source_data
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'master_manager_id': self.master_manager_id,
            'canonical_name': self.canonical_name,
            'current_team_name': self.current_team_name,
            'total_points': self.total_points,
            'current_rank': self.current_rank,
            'leagues': self.leagues,
            'source_data': self.source_data,
            'data_sources': [ds.to_dict() for ds in self.data_sources],
            'data_quality': self.data_quality.to_dict() if self.data_quality else None,
            'last_updated': self.last_updated.isoformat(),
            'attributes': self.attributes
        }


@dataclass
class StandardizedTeam:
    """
    Standardized team data object with Master ID integration.
    
    Represents real football teams (Arsenal, Liverpool, etc.)
    """
    
    # Core identification
    master_team_id: str
    canonical_name: str
    canonical_code: str  # 3-letter code
    
    # Basic attributes
    league: str  # Premier League, Championship, etc.
    
    # Current season data
    current_position: Optional[int] = None
    points: Optional[int] = None
    games_played: Optional[int] = None
    
    # Source-specific data
    source_data: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    
    # Data quality and lineage
    data_sources: List[DataSource] = field(default_factory=list)
    data_quality: Optional[DataQuality] = None
    last_updated: datetime = field(default_factory=datetime.now)
    
    # Additional attributes
    attributes: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        """Validate the team data."""
        if not self.master_team_id.startswith('team_'):
            raise ValueError(f"Invalid team ID format: {self.master_team_id}")
        
        if len(self.canonical_code) != 3:
            raise ValueError(f"Team code must be 3 characters: {self.canonical_code}")
    
    def add_source_data(self, source: str, data: Dict[str, Any], 
                       data_source: DataSource) -> None:
        """Add data from a specific source."""
        self.source_data[source] = data
        if data_source not in self.data_sources:
            self.data_sources.append(data_source)
        self.last_updated = datetime.now()
    
    def get_source_data(self, source: str) -> Optional[Dict[str, Any]]:
        """Get data from a specific source."""
        return self.source_data.get(source)
    
    def has_source(self, source: str) -> bool:
        """Check if team has data from a specific source."""
        return source in self.source_data
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'master_team_id': self.master_team_id,
            'canonical_name': self.canonical_name,
            'canonical_code': self.canonical_code,
            'league': self.league,
            'current_position': self.current_position,
            'points': self.points,
            'games_played': self.games_played,
            'source_data': self.source_data,
            'data_sources': [ds.to_dict() for ds in self.data_sources],
            'data_quality': self.data_quality.to_dict() if self.data_quality else None,
            'last_updated': self.last_updated.isoformat(),
            'attributes': self.attributes
        }