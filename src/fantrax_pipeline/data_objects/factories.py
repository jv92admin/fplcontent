"""
Factory Functions for Creating Standardized Data Objects

Creates standardized data objects from existing API response models
with proper data mapping and validation.
"""

from typing import Optional, List
from datetime import datetime

from .core_entities import StandardizedPlayer, StandardizedManager, StandardizedTeam, Position
from .metadata import DataSource, SourceType
from ..api.fpl_client import FPLPlayerData, FPLTeamData, FPLManagerData
from ..api.fantrax_client import FantraxPlayerData, FantraxTeamData


class DataObjectFactory:
    """Factory for creating standardized data objects from API responses."""
    
    @staticmethod
    def create_player_from_fpl(fpl_player: FPLPlayerData, 
                              master_player_id: Optional[str] = None) -> StandardizedPlayer:
        """
        Create StandardizedPlayer from FPLPlayerData.
        
        Args:
            fpl_player: FPL player data
            master_player_id: Override Master ID if provided
            
        Returns:
            StandardizedPlayer object
        """
        # Map FPL position to our enum
        position_map = {
            'GKP': Position.GOALKEEPER,
            'DEF': Position.DEFENDER,
            'MID': Position.MIDFIELDER,
            'FWD': Position.FORWARD
        }
        position = position_map.get(fpl_player.position, Position.MIDFIELDER)
        
        # Create data source
        fpl_source = DataSource(
            name="FPL_API",
            source_type=SourceType.API,
            endpoint="bootstrap-static",
            confidence=1.0,
            completeness=1.0
        )
        
        # Create standardized player with FPL data directly populated
        player = StandardizedPlayer(
            master_player_id=master_player_id or fpl_player.master_player_id or "",
            canonical_name=fpl_player.full_name,
            position=position,
            real_team_code=DataObjectFactory._get_team_code_from_name(fpl_player.team_name),
            
            # Populate FPL data directly
            current_price=fpl_player.price,
            total_points=fpl_player.total_points,
            selected_by_percent=fpl_player.selected_by_percent,
            
            # Store raw FPL data for additional fields
            fpl_data=fpl_player.raw_fpl_data or {}
        )
        
        # Extract additional FPL data from raw_fpl_data if available
        if fpl_player.raw_fpl_data:
            raw_data = fpl_player.raw_fpl_data
            
            # Basic performance stats
            player.form = DataObjectFactory._safe_float(raw_data.get('form'))
            player.points_per_game = DataObjectFactory._safe_float(raw_data.get('points_per_game'))
            player.goals_scored = raw_data.get('goals_scored', 0)
            player.assists = raw_data.get('assists', 0)
            player.clean_sheets = raw_data.get('clean_sheets', 0)
            player.goals_conceded = raw_data.get('goals_conceded', 0)
            player.saves = raw_data.get('saves', 0)
            player.yellow_cards = raw_data.get('yellow_cards', 0)
            player.red_cards = raw_data.get('red_cards', 0)
            player.bonus = raw_data.get('bonus', 0)
            player.bps = raw_data.get('bps', 0)
            player.minutes = raw_data.get('minutes', 0)
            player.starts = raw_data.get('starts', 0)
            
            # Expected stats
            player.expected_goals = DataObjectFactory._safe_float(raw_data.get('expected_goals'))
            player.expected_assists = DataObjectFactory._safe_float(raw_data.get('expected_assists'))
            player.expected_goals_conceded = DataObjectFactory._safe_float(raw_data.get('expected_goals_conceded'))
            player.expected_goal_involvements = DataObjectFactory._safe_float(raw_data.get('expected_goal_involvements'))
            
            # ICT components
            player.ict_index = DataObjectFactory._safe_float(raw_data.get('ict_index'))
            player.influence = DataObjectFactory._safe_float(raw_data.get('influence'))
            player.creativity = DataObjectFactory._safe_float(raw_data.get('creativity'))
            player.threat = DataObjectFactory._safe_float(raw_data.get('threat'))
            
            # Rankings
            player.form_rank = raw_data.get('form_rank')
            player.ict_index_rank = raw_data.get('ict_index_rank')
            player.influence_rank = raw_data.get('influence_rank')
            player.creativity_rank = raw_data.get('creativity_rank')
            player.threat_rank = raw_data.get('threat_rank')
            player.points_per_game_rank = raw_data.get('points_per_game_rank')
            
            # Transfer data
            player.transfers_in = raw_data.get('transfers_in', 0)
            player.transfers_out = raw_data.get('transfers_out', 0)
            player.transfers_in_event = raw_data.get('transfers_in_event', 0)
            player.transfers_out_event = raw_data.get('transfers_out_event', 0)
        
        # Add data source
        player.data_sources.append(fpl_source)
        
        return player
    
    @staticmethod
    def _safe_float(value) -> Optional[float]:
        """Safely convert value to float."""
        if value is None or value == '':
            return None
        try:
            return float(value)
        except (ValueError, TypeError):
            return None
    
    @staticmethod
    def create_player_from_fantrax(fantrax_player: FantraxPlayerData,
                                  master_player_id: Optional[str] = None) -> StandardizedPlayer:
        """
        Create StandardizedPlayer from FantraxPlayerData.
        
        Args:
            fantrax_player: Fantrax player data
            master_player_id: Override Master ID if provided
            
        Returns:
            StandardizedPlayer object
        """
        # Map Fantrax position to our enum
        position_map = {
            'G': Position.GOALKEEPER,
            'D': Position.DEFENDER,
            'M': Position.MIDFIELDER,
            'F': Position.FORWARD,
            'GK': Position.GOALKEEPER,
            'DEF': Position.DEFENDER,
            'MID': Position.MIDFIELDER,
            'FWD': Position.FORWARD
        }
        
        # Handle multiple positions (e.g., "M,F")
        fantrax_position = fantrax_player.position.split(',')[0].strip()
        position = position_map.get(fantrax_position, Position.MIDFIELDER)
        
        # Create data source
        fantrax_source = DataSource(
            name="Fantrax_API",
            source_type=SourceType.API,
            endpoint="rosters",
            confidence=0.9,  # Slightly lower as Fantrax data can be less complete
            completeness=0.8
        )
        
        # Create standardized player
        player = StandardizedPlayer(
            master_player_id=master_player_id or fantrax_player.master_player_id or "",
            canonical_name=fantrax_player.name,
            position=position,
            real_team_code=DataObjectFactory._get_team_code_from_name(fantrax_player.team_name)
        )
        
        # Add Fantrax data
        player.add_fantrax_data(fantrax_player, fantrax_source)
        
        return player
    
    @staticmethod
    def merge_player_data(fpl_player: Optional[StandardizedPlayer],
                         fantrax_player: Optional[StandardizedPlayer]) -> Optional[StandardizedPlayer]:
        """
        Merge FPL and Fantrax player data into a single StandardizedPlayer.
        
        Args:
            fpl_player: Player with FPL data
            fantrax_player: Player with Fantrax data
            
        Returns:
            Merged StandardizedPlayer or None if both are None
        """
        if not fpl_player and not fantrax_player:
            return None
        
        if not fpl_player:
            return fantrax_player
        
        if not fantrax_player:
            return fpl_player
        
        # Use FPL player as base (more complete data)
        merged_player = fpl_player
        
        # Add Fantrax data
        if fantrax_player.fantrax_data:
            merged_player.fantrax_data = fantrax_player.fantrax_data
        
        # Merge data sources
        for source in fantrax_player.data_sources:
            if source not in merged_player.data_sources:
                merged_player.data_sources.append(source)
        
        # Merge attributes
        merged_player.attributes.update(fantrax_player.attributes)
        
        merged_player.last_updated = datetime.now()
        
        return merged_player
    
    @staticmethod
    def create_manager_from_fpl(fpl_manager: FPLManagerData,
                               master_manager_id: Optional[str] = None) -> StandardizedManager:
        """
        Create StandardizedManager from FPLManagerData.
        
        Args:
            fpl_manager: FPL manager data
            master_manager_id: Override Master ID if provided
            
        Returns:
            StandardizedManager object
        """
        # Create data source
        fpl_source = DataSource(
            name="FPL_API",
            source_type=SourceType.API,
            endpoint="league-standings",
            confidence=1.0,
            completeness=1.0
        )
        
        # Create standardized manager
        manager = StandardizedManager(
            master_manager_id=master_manager_id or fpl_manager.master_manager_id or "",
            canonical_name=f"{fpl_manager.player_first_name} {fpl_manager.player_last_name}",
            total_points=fpl_manager.summary_overall_points,
            current_rank=fpl_manager.summary_overall_rank,
            leagues=["fpl"]
        )
        
        # Add FPL-specific data
        manager.add_source_data("fpl", {
            "fpl_id": fpl_manager.fpl_id,
            "player_first_name": fpl_manager.player_first_name,
            "player_last_name": fpl_manager.player_last_name,
            "player_region_name": fpl_manager.player_region_name,
            "summary_overall_points": fpl_manager.summary_overall_points,
            "summary_overall_rank": fpl_manager.summary_overall_rank
        }, fpl_source)
        
        return manager
    
    @staticmethod
    def create_manager_from_fantrax(fantrax_team: FantraxTeamData,
                                   master_manager_id: Optional[str] = None) -> StandardizedManager:
        """
        Create StandardizedManager from FantraxTeamData.
        
        Args:
            fantrax_team: Fantrax team data
            master_manager_id: Override Master ID if provided
            
        Returns:
            StandardizedManager object
        """
        # Create data source
        fantrax_source = DataSource(
            name="Fantrax_API",
            source_type=SourceType.API,
            endpoint="teams",
            confidence=1.0,
            completeness=0.8
        )
        
        # Create standardized manager
        manager = StandardizedManager(
            master_manager_id=master_manager_id or fantrax_team.master_manager_id or "",
            canonical_name=fantrax_team.manager_name,
            current_team_name=fantrax_team.team_name,
            leagues=["fantrax"]
        )
        
        # Add Fantrax-specific data
        manager.add_source_data("fantrax", {
            "fantrax_team_id": fantrax_team.fantrax_team_id,
            "team_name": fantrax_team.team_name,
            "manager_name": fantrax_team.manager_name,
            "league_id": fantrax_team.league_id
        }, fantrax_source)
        
        return manager
    
    @staticmethod
    def create_team_from_fpl(fpl_team: FPLTeamData,
                            master_team_id: Optional[str] = None) -> StandardizedTeam:
        """
        Create StandardizedTeam from FPLTeamData.
        
        Args:
            fpl_team: FPL team data
            master_team_id: Override Master ID if provided
            
        Returns:
            StandardizedTeam object
        """
        # Create data source
        fpl_source = DataSource(
            name="FPL_API",
            source_type=SourceType.API,
            endpoint="bootstrap-static",
            confidence=1.0,
            completeness=1.0
        )
        
        # Create standardized team
        team = StandardizedTeam(
            master_team_id=master_team_id or fpl_team.master_team_id or "",
            canonical_name=fpl_team.name,
            canonical_code=fpl_team.short_name,
            league="Premier League"
        )
        
        # Add FPL-specific data
        team.add_source_data("fpl", {
            "fpl_id": fpl_team.fpl_id,
            "name": fpl_team.name,
            "short_name": fpl_team.short_name,
            "code": fpl_team.code
        }, fpl_source)
        
        return team
    
    @staticmethod
    def _get_team_code_from_name(team_name: str) -> str:
        """Get 3-letter team code from team name."""
        team_codes = {
            'Arsenal': 'ARS',
            'Aston Villa': 'AVL',
            'Brighton': 'BHA',
            'Brentford': 'BRE',
            'Bournemouth': 'BOU',
            'Burnley': 'BUR',
            'Chelsea': 'CHE',
            'Crystal Palace': 'CRY',
            'Everton': 'EVE',
            'Fulham': 'FUL',
            'Ipswich Town': 'IPS',
            'Leicester City': 'LEI',
            'Leeds United': 'LEE',
            'Liverpool': 'LIV',
            'Luton Town': 'LUT',
            'Manchester City': 'MCI',
            'Manchester United': 'MUN',
            'Newcastle United': 'NEW',
            'Nottingham Forest': 'NFO',
            'Sheffield United': 'SHU',
            'Southampton': 'SOU',
            'Tottenham': 'TOT',
            'West Ham': 'WHU',
            'Wolverhampton': 'WOL'
        }
        
        return team_codes.get(team_name, 'UNK')


# Convenience functions
def create_standardized_player_from_apis(fpl_player: Optional[FPLPlayerData] = None,
                                       fantrax_player: Optional[FantraxPlayerData] = None,
                                       master_player_id: Optional[str] = None) -> Optional[StandardizedPlayer]:
    """
    Create a StandardizedPlayer from API data sources.
    
    Args:
        fpl_player: FPL player data
        fantrax_player: Fantrax player data
        master_player_id: Master ID to use
        
    Returns:
        StandardizedPlayer with merged data from available sources
    """
    factory = DataObjectFactory()
    
    std_fpl_player = None
    if fpl_player:
        std_fpl_player = factory.create_player_from_fpl(fpl_player, master_player_id)
    
    std_fantrax_player = None
    if fantrax_player:
        std_fantrax_player = factory.create_player_from_fantrax(fantrax_player, master_player_id)
    
    return factory.merge_player_data(std_fpl_player, std_fantrax_player)