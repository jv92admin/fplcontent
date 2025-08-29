"""
Multi-Platform Data Merger

This module implements the DataMerger class that combines data from multiple
fantasy football platforms (FPL, Fantrax) using Master IDs to create a
unified flat file with all available variables.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Union, Tuple
from datetime import datetime
import pandas as pd
import numpy as np
import logging
from pathlib import Path

from ..data_objects.flat_file_schema import (
    create_complete_flat_file_schema, 
    FlatFileSchema, 
    SourcePlatform,
    DataType
)
from ..data_objects.core_entities import (
    StandardizedPlayer,
    StandardizedManager, 
    StandardizedTeam
)


logger = logging.getLogger(__name__)


@dataclass
class MergeConflict:
    """Represents a data conflict during merging."""
    field_name: str
    master_id: str
    fpl_value: Any
    fantrax_value: Any
    resolution: str
    confidence: float


@dataclass
class MergeStatistics:
    """Statistics about the merge operation."""
    total_players: int = 0
    fpl_only_players: int = 0
    fantrax_only_players: int = 0
    merged_players: int = 0
    conflicts_detected: int = 0
    conflicts_resolved: int = 0
    data_quality_score: float = 0.0
    merge_timestamp: datetime = field(default_factory=datetime.now)


class ConflictResolutionStrategy:
    """Strategies for resolving data conflicts between platforms."""
    
    @staticmethod
    def prefer_fpl(fpl_value: Any, fantrax_value: Any) -> Tuple[Any, str]:
        """Prefer FPL value when available."""
        if pd.notna(fpl_value) and fpl_value != 0:
            return fpl_value, "preferred_fpl"
        return fantrax_value, "fallback_fantrax"
    
    @staticmethod
    def prefer_fantrax(fpl_value: Any, fantrax_value: Any) -> Tuple[Any, str]:
        """Prefer Fantrax value when available."""
        if pd.notna(fantrax_value) and fantrax_value != 0:
            return fantrax_value, "preferred_fantrax"
        return fpl_value, "fallback_fpl"
    
    @staticmethod
    def prefer_non_zero(fpl_value: Any, fantrax_value: Any) -> Tuple[Any, str]:
        """Prefer non-zero/non-null value."""
        if pd.notna(fpl_value) and fpl_value != 0:
            return fpl_value, "fpl_non_zero"
        elif pd.notna(fantrax_value) and fantrax_value != 0:
            return fantrax_value, "fantrax_non_zero"
        return fpl_value, "both_zero_or_null"
    
    @staticmethod
    def average_numeric(fpl_value: Any, fantrax_value: Any) -> Tuple[Any, str]:
        """Average numeric values if both are available."""
        if pd.notna(fpl_value) and pd.notna(fantrax_value):
            try:
                avg = (float(fpl_value) + float(fantrax_value)) / 2
                return avg, "averaged"
            except (ValueError, TypeError):
                pass
        return ConflictResolutionStrategy.prefer_non_zero(fpl_value, fantrax_value)


class DataMerger:
    """
    Merges data from multiple fantasy football platforms into a unified flat file.
    
    Uses Master IDs to link entities across platforms and applies conflict
    resolution strategies for overlapping data fields.
    """
    
    def __init__(self, schema: Optional[FlatFileSchema] = None, master_id_resolver=None):
        """Initialize the DataMerger with a schema and optional master ID resolver."""
        self.schema = schema or create_complete_flat_file_schema()
        self.master_id_resolver = master_id_resolver
        self.conflicts: List[MergeConflict] = []
        self.statistics = MergeStatistics()
        
        # Default conflict resolution strategies by field type
        self.conflict_strategies = {
            # Identity fields - prefer FPL as primary source
            "player_name": ConflictResolutionStrategy.prefer_fpl,
            "position": ConflictResolutionStrategy.prefer_fpl,
            "real_team_name": ConflictResolutionStrategy.prefer_fpl,
            
            # Performance metrics - prefer non-zero values
            "fpl_total_points": ConflictResolutionStrategy.prefer_non_zero,
            "fantrax_fppg": ConflictResolutionStrategy.prefer_non_zero,
            
            # Default strategy for unspecified fields
            "default": ConflictResolutionStrategy.prefer_non_zero
        }
    
    def merge_player_data(
        self,
        fpl_players: List[StandardizedPlayer],
        fantrax_players: List[StandardizedPlayer],
        historical_data: Optional[pd.DataFrame] = None
    ) -> pd.DataFrame:
        """
        Merge player data from multiple platforms into a unified DataFrame.
        
        Args:
            fpl_players: List of standardized FPL player objects
            fantrax_players: List of standardized Fantrax player objects
            historical_data: Optional historical data for time-series fields
            
        Returns:
            Unified DataFrame with all player data
        """
        logger.info(f"Starting merge: {len(fpl_players)} FPL players, {len(fantrax_players)} Fantrax players")
        
        # Reset statistics
        self.statistics = MergeStatistics()
        self.conflicts = []
        
        # Create master player index
        master_players = self._create_master_player_index(fpl_players, fantrax_players)
        
        # Initialize result DataFrame with schema
        result_df = self._initialize_result_dataframe(len(master_players))
        
        # Merge data for each master player
        for idx, (master_id, player_data) in enumerate(master_players.items()):
            merged_row = self._merge_single_player(master_id, player_data, historical_data)
            
            # Add row to result DataFrame
            for col_name, value in merged_row.items():
                if col_name in result_df.columns and value is not None:
                    # Handle categorical fields specially
                    field_def = self.schema.fields.get(col_name)
                    if field_def and field_def.data_type == DataType.CATEGORY:
                        # Ensure the value is in the allowed categories
                        if field_def.category_values and value in field_def.category_values:
                            result_df.at[idx, col_name] = value
                    else:
                        result_df.loc[idx, col_name] = value
        
        # Apply final data quality checks
        result_df = self._apply_data_quality_checks(result_df)
        
        # Update statistics
        self._update_merge_statistics(result_df, master_players)
        
        logger.info(f"Merge completed: {len(result_df)} players, {len(self.conflicts)} conflicts")
        return result_df
    
    def _create_master_player_index(
        self,
        fpl_players: List[StandardizedPlayer],
        fantrax_players: List[StandardizedPlayer]
    ) -> Dict[str, Dict[str, StandardizedPlayer]]:
        """Create index of all players by master ID."""
        master_index = {}
        
        # Index FPL players
        for player in fpl_players:
            if player.master_player_id not in master_index:
                master_index[player.master_player_id] = {}
            master_index[player.master_player_id]['fpl'] = player
        
        # Index Fantrax players
        for player in fantrax_players:
            if player.master_player_id not in master_index:
                master_index[player.master_player_id] = {}
            master_index[player.master_player_id]['fantrax'] = player
        
        return master_index
    
    def _initialize_result_dataframe(self, num_players: int) -> pd.DataFrame:
        """Initialize result DataFrame with proper schema and dtypes."""
        # Get column names and types from schema
        dtypes = self.schema.get_pandas_dtypes()
        
        # Create empty DataFrame with correct columns
        df = pd.DataFrame(index=range(num_players), columns=list(dtypes.keys()))
        
        # Set default values for each column
        for col_name, field_def in self.schema.fields.items():
            if field_def.default_value is not None:
                df[col_name] = field_def.default_value
            else:
                # Set appropriate default based on data type
                if field_def.data_type == DataType.INTEGER:
                    df[col_name] = 0
                elif field_def.data_type == DataType.FLOAT:
                    df[col_name] = 0.0
                elif field_def.data_type == DataType.BOOLEAN:
                    df[col_name] = False
                elif field_def.data_type == DataType.STRING:
                    df[col_name] = ""
                elif field_def.data_type == DataType.CATEGORY:
                    # For categorical fields, set to first valid category or None
                    if field_def.category_values:
                        df[col_name] = pd.Categorical([None] * num_players, categories=field_def.category_values)
                    else:
                        df[col_name] = None
                else:
                    df[col_name] = None
        
        # Apply dtypes where possible, but skip categorical fields that need special handling
        for col_name, dtype in dtypes.items():
            if dtype != 'category':
                try:
                    df[col_name] = df[col_name].astype(dtype, errors='ignore')
                except (ValueError, TypeError):
                    pass  # Keep original type if conversion fails
        
        return df
    
    def _merge_single_player(
        self,
        master_id: str,
        player_data: Dict[str, StandardizedPlayer],
        historical_data: Optional[pd.DataFrame] = None
    ) -> Dict[str, Any]:
        """Merge data for a single player from all available sources."""
        merged_row = {}
        
        # Set master ID
        merged_row['master_player_id'] = master_id
        
        # Get player objects
        fpl_player = player_data.get('fpl')
        fantrax_player = player_data.get('fantrax')
        
        # Merge core identity fields
        merged_row.update(self._merge_identity_fields(fpl_player, fantrax_player))
        
        # Merge platform-specific fields
        if fpl_player:
            merged_row.update(self._extract_fpl_fields(fpl_player))
        
        if fantrax_player:
            merged_row.update(self._extract_fantrax_fields(fantrax_player))
        
        # Add historical data if available
        if historical_data is not None:
            merged_row.update(self._merge_historical_data(master_id, historical_data))
        
        # Add metadata fields
        merged_row.update(self._generate_metadata_fields(fpl_player, fantrax_player))
        
        return merged_row
    
    def _merge_identity_fields(
        self,
        fpl_player: Optional[StandardizedPlayer],
        fantrax_player: Optional[StandardizedPlayer]
    ) -> Dict[str, Any]:
        """Merge core identity fields using Master ID aliases (no conflicts for platform-specific data)."""
        identity_fields = {}
        
        # Use Master ID system to resolve canonical identity
        # The Master ID resolver already handles name variations through aliases
        master_id = None
        if fpl_player:
            master_id = fpl_player.master_player_id
        elif fantrax_player:
            master_id = fantrax_player.master_player_id
        
        # Set the master IDs in the output
        identity_fields['master_player_id'] = master_id
        identity_fields['master_manager_id'] = ''  # Will be populated when we have manager data
        identity_fields['master_team_id'] = ''     # Will be populated when we have team data
        
        # Get canonical data from Master ID system if available
        if master_id and self.master_id_resolver:
            try:
                player_record = self.master_id_resolver.get_player_record(master_id)
                if player_record:
                    identity_fields['player_name'] = player_record.canonical_name
                    identity_fields['position'] = self._map_position_to_schema(player_record.position)
                    identity_fields['real_team_name'] = player_record.real_team_code
                    return identity_fields
            except Exception as e:
                logger.warning(f"Could not resolve Master ID {master_id}: {e}")
        
        # Fallback to direct resolution (prefer FPL as primary source)
        fpl_name = fpl_player.canonical_name if fpl_player else None
        fantrax_name = fantrax_player.canonical_name if fantrax_player else None
        identity_fields['player_name'] = fpl_name or fantrax_name
        
        # Position resolution - convert enum to string
        fpl_position = fpl_player.position.value if fpl_player and fpl_player.position else None
        fantrax_position = fantrax_player.position.value if fantrax_player and fantrax_player.position else None
        
        # Map position codes to schema format
        position_mapping = {"G": "GK", "D": "DEF", "M": "MID", "F": "FWD"}
        fpl_pos_mapped = position_mapping.get(fpl_position, fpl_position)
        fantrax_pos_mapped = position_mapping.get(fantrax_position, fantrax_position)
        
        identity_fields['position'] = fpl_pos_mapped or fantrax_pos_mapped
        
        # Team name resolution - use team codes (prefer FPL)
        fpl_team = fpl_player.real_team_code if fpl_player else None
        fantrax_team = fantrax_player.real_team_code if fantrax_player else None
        team_code = fpl_team or fantrax_team
        identity_fields['real_team_name'] = team_code
        
        # Set master team ID based on team code
        if team_code and self.master_id_resolver:
            try:
                team_record = self.master_id_resolver.get_team_by_code(team_code)
                if team_record:
                    identity_fields['master_team_id'] = team_record.master_team_id
            except Exception as e:
                logger.warning(f"Could not resolve team code {team_code}: {e}")
        
        return identity_fields
    
    def _map_position_to_schema(self, position: str) -> str:
        """Map position codes to flat file schema format."""
        position_mapping = {
            "G": "GK", "GK": "GK", "Goalkeeper": "GK",
            "D": "DEF", "DEF": "DEF", "Defender": "DEF", 
            "M": "MID", "MID": "MID", "Midfielder": "MID",
            "F": "FWD", "FWD": "FWD", "Forward": "FWD"
        }
        return position_mapping.get(position, "MID")  # Default to midfielder
    
    def _extract_fpl_fields(self, fpl_player: StandardizedPlayer) -> Dict[str, Any]:
        """Extract all FPL-specific fields from standardized player object."""
        fpl_fields = {}
        
        # Direct mapping of standardized fields to FPL schema fields
        # Get FPL ID from raw data
        fpl_id = fpl_player.fpl_data.get('id') if fpl_player.fpl_data else None
        
        field_mappings = {
            'fpl_player_id': fpl_id,
            'fpl_first_name': fpl_player.fpl_data.get('first_name') if fpl_player.fpl_data else None,
            'fpl_second_name': fpl_player.fpl_data.get('second_name') if fpl_player.fpl_data else None,
            'fpl_web_name': fpl_player.fpl_data.get('web_name') if fpl_player.fpl_data else None,
            'fpl_element_type': fpl_player.fpl_data.get('element_type') if fpl_player.fpl_data else None,
            'fpl_team_id': fpl_player.fpl_data.get('team') if fpl_player.fpl_data else None,
            'fpl_team_code': fpl_player.fpl_data.get('team_code') if fpl_player.fpl_data else None,
            'fpl_total_points': fpl_player.total_points or 0,
            'fpl_event_points': fpl_player.fpl_data.get('event_points', 0) if fpl_player.fpl_data else 0,
            'fpl_form': fpl_player.form or 0.0,
            'fpl_points_per_game': fpl_player.points_per_game or 0.0,
            'fpl_selected_by_percent': fpl_player.selected_by_percent or 0.0,
            'fpl_now_cost': fpl_player.fpl_data.get('now_cost', 0) if fpl_player.fpl_data else 0,
            'fpl_cost_change_event': fpl_player.cost_change_event or 0,
            'fpl_cost_change_start': fpl_player.cost_change_start or 0,
            'fpl_cost_change_event_fall': fpl_player.cost_change_event_fall or 0,
            'fpl_cost_change_start_fall': fpl_player.cost_change_start_fall or 0,
            'fpl_goals_scored': fpl_player.goals_scored or 0,
            'fpl_assists': fpl_player.assists or 0,
            'fpl_clean_sheets': fpl_player.clean_sheets or 0,
            'fpl_goals_conceded': fpl_player.goals_conceded or 0,
            'fpl_own_goals': fpl_player.own_goals or 0,
            'fpl_penalties_saved': fpl_player.penalties_saved or 0,
            'fpl_penalties_missed': fpl_player.penalties_missed or 0,
            'fpl_saves': fpl_player.saves or 0,
            'fpl_yellow_cards': fpl_player.yellow_cards or 0,
            'fpl_red_cards': fpl_player.red_cards or 0,
            'fpl_bonus': fpl_player.bonus or 0,
            'fpl_bps': fpl_player.bps or 0,
            'fpl_minutes': fpl_player.minutes or 0,
            'fpl_starts': fpl_player.starts or 0,
            'fpl_expected_goals': fpl_player.expected_goals or 0.0,
            'fpl_expected_assists': fpl_player.expected_assists or 0.0,
            'fpl_expected_goals_conceded': fpl_player.expected_goals_conceded or 0.0,
            'fpl_expected_goal_involvements': fpl_player.expected_goal_involvements or 0.0,
            'fpl_expected_goals_per_90': fpl_player.expected_goals_per_90 or 0.0,
            'fpl_expected_assists_per_90': fpl_player.expected_assists_per_90 or 0.0,
            'fpl_expected_goal_involvements_per_90': fpl_player.fpl_data.get('expected_goal_involvements_per_90', 0.0) if fpl_player.fpl_data else 0.0,
            'fpl_expected_goals_conceded_per_90': fpl_player.expected_goals_conceded_per_90 or 0.0,
            'fpl_assists_per_90': fpl_player.fpl_data.get('assists_per_90', 0.0) if fpl_player.fpl_data else 0.0,
            'fpl_clean_sheets_per_90': fpl_player.clean_sheets_per_90 or 0.0,
            'fpl_goals_conceded_per_90': fpl_player.goals_conceded_per_90 or 0.0,
            'fpl_saves_per_90': fpl_player.saves_per_90 or 0.0,
            'fpl_starts_per_90': fpl_player.fpl_data.get('starts_per_90', 0.0) if fpl_player.fpl_data else 0.0,
            'fpl_ict_index': fpl_player.ict_index or 0.0,
            'fpl_influence': fpl_player.influence or 0.0,
            'fpl_creativity': fpl_player.creativity or 0.0,
            'fpl_threat': fpl_player.threat or 0.0,
            'fpl_transfers_in': fpl_player.transfers_in or 0,
            'fpl_transfers_out': fpl_player.transfers_out or 0,
            'fpl_transfers_in_event': fpl_player.transfers_in_event or 0,
            'fpl_transfers_out_event': fpl_player.transfers_out_event or 0,
            'fpl_value_form': fpl_player.value_form or 0.0,
            'fpl_value_season': fpl_player.value_season or 0.0,
            'fpl_form_rank': fpl_player.form_rank or 0,
            'fpl_form_rank_type': fpl_player.form_rank_type or 0,
            'fpl_points_per_game_rank': fpl_player.points_per_game_rank or 0,
            'fpl_points_per_game_rank_type': fpl_player.fpl_data.get('points_per_game_rank_type', 0) if fpl_player.fpl_data else 0,
            'fpl_selected_rank': fpl_player.selected_rank or 0,
            'fpl_selected_rank_type': fpl_player.fpl_data.get('selected_rank_type', 0) if fpl_player.fpl_data else 0,
            'fpl_now_cost_rank': fpl_player.fpl_data.get('now_cost_rank', 0) if fpl_player.fpl_data else 0,
            'fpl_now_cost_rank_type': fpl_player.fpl_data.get('now_cost_rank_type', 0) if fpl_player.fpl_data else 0,
            'fpl_ict_index_rank': fpl_player.ict_index_rank or 0,
            'fpl_ict_index_rank_type': fpl_player.ict_index_rank_type or 0,
            'fpl_influence_rank': fpl_player.influence_rank or 0,
            'fpl_influence_rank_type': fpl_player.fpl_data.get('influence_rank_type', 0) if fpl_player.fpl_data else 0,
            'fpl_creativity_rank': fpl_player.creativity_rank or 0,
            'fpl_creativity_rank_type': fpl_player.fpl_data.get('creativity_rank_type', 0) if fpl_player.fpl_data else 0,
            'fpl_threat_rank': fpl_player.threat_rank or 0,
            'fpl_threat_rank_type': fpl_player.fpl_data.get('threat_rank_type', 0) if fpl_player.fpl_data else 0,
            'fpl_dreamteam_count': fpl_player.dreamteam_count or 0,
            'fpl_in_dreamteam': fpl_player.in_dreamteam or False,
            'fpl_recoveries': fpl_player.recoveries or 0,
            'fpl_tackles': fpl_player.tackles or 0,
            'fpl_clearances_blocks_interceptions': fpl_player.clearances_blocks_interceptions or 0,
        }
        
        # Add fields that have values
        for field_name, value in field_mappings.items():
            if value is not None:
                fpl_fields[field_name] = value
        
        # Extract additional fields from raw FPL data if available
        if fpl_player.fpl_data and isinstance(fpl_player.fpl_data, dict):
            raw_data = fpl_player.fpl_data
            
            # ✨ COMPREHENSIVE FPL EXTRACTION - ALL 101 FIELDS ✨
            comprehensive_mappings = {
                # Basic info (already covered above)
                'fpl_element_type': raw_data.get('element_type'),
                'fpl_team_id': raw_data.get('team'),
                'fpl_team_code': raw_data.get('team_code'),
                'fpl_cost_change_event': raw_data.get('cost_change_event'),
                'fpl_cost_change_start': raw_data.get('cost_change_start'),
                
                # 🔥 EXPECTED POINTS (Critical for fantasy management!)
                'fpl_ep_this': raw_data.get('ep_this'),
                'fpl_ep_next': raw_data.get('ep_next'),
                
                # Player availability and status  
                'fpl_status': raw_data.get('status'),
                'fpl_chance_of_playing_this_round': raw_data.get('chance_of_playing_this_round'),
                'fpl_chance_of_playing_next_round': raw_data.get('chance_of_playing_next_round'),
                'fpl_can_select': raw_data.get('can_select'),
                'fpl_can_transact': raw_data.get('can_transact'),
                'fpl_news': raw_data.get('news'),
                'fpl_news_added': raw_data.get('news_added'),
                
                # 🏆 SET PIECE TAKERS (Valuable fantasy intel!)
                'fpl_corners_and_indirect_freekicks_order': raw_data.get('corners_and_indirect_freekicks_order'),
                'fpl_corners_and_indirect_freekicks_text': raw_data.get('corners_and_indirect_freekicks_text'),
                'fpl_direct_freekicks_order': raw_data.get('direct_freekicks_order'),
                'fpl_direct_freekicks_text': raw_data.get('direct_freekicks_text'),
                'fpl_penalties_order': raw_data.get('penalties_order'),
                'fpl_penalties_text': raw_data.get('penalties_text'),
                
                # Player metadata
                'fpl_photo': raw_data.get('photo'),
                'fpl_removed': raw_data.get('removed'),
                'fpl_special': raw_data.get('special'),
                'fpl_squad_number': raw_data.get('squad_number'),
                'fpl_region': raw_data.get('region'),
                'fpl_team_join_date': raw_data.get('team_join_date'),
                'fpl_birth_date': raw_data.get('birth_date'),
                'fpl_has_temporary_code': raw_data.get('has_temporary_code'),
                'fpl_opta_code': raw_data.get('opta_code'),
                'fpl_games_back': raw_data.get('games_back'),
                'fpl_waiver_wire_order': raw_data.get('waiver_wire_order'),
                
                # Additional per-90 stats (from player object if available)
                'fpl_assists_per_90': getattr(fpl_player, 'assists_per_90', raw_data.get('assists_per_90', 0)),
                'fpl_clean_sheets_per_90': getattr(fpl_player, 'clean_sheets_per_90', raw_data.get('clean_sheets_per_90', 0)), 
                'fpl_goals_conceded_per_90': getattr(fpl_player, 'goals_conceded_per_90', raw_data.get('goals_conceded_per_90', 0)),
                'fpl_saves_per_90': getattr(fpl_player, 'saves_per_90', raw_data.get('saves_per_90', 0)),
                'fpl_starts_per_90': getattr(fpl_player, 'starts_per_90', raw_data.get('starts_per_90', 0)),
                'fpl_expected_goals_per_90': getattr(fpl_player, 'expected_goals_per_90', raw_data.get('expected_goals_per_90', 0)),
                'fpl_expected_assists_per_90': getattr(fpl_player, 'expected_assists_per_90', raw_data.get('expected_assists_per_90', 0)),
                'fpl_expected_goal_involvements_per_90': getattr(fpl_player, 'expected_goal_involvements_per_90', raw_data.get('expected_goal_involvements_per_90', 0)),
                'fpl_expected_goals_conceded_per_90': getattr(fpl_player, 'expected_goals_conceded_per_90', raw_data.get('expected_goals_conceded_per_90', 0)),
                
                # Additional ranking fields (from player object if available)
                'fpl_now_cost_rank': getattr(fpl_player, 'now_cost_rank', raw_data.get('now_cost_rank', 0)),
                'fpl_now_cost_rank_type': getattr(fpl_player, 'now_cost_rank_type', raw_data.get('now_cost_rank_type', 0)),
                'fpl_points_per_game_rank_type': getattr(fpl_player, 'points_per_game_rank_type', raw_data.get('points_per_game_rank_type', 0)),
                'fpl_selected_rank_type': getattr(fpl_player, 'selected_rank_type', raw_data.get('selected_rank_type', 0)),
                'fpl_influence_rank_type': getattr(fpl_player, 'influence_rank_type', raw_data.get('influence_rank_type', 0)),
                'fpl_creativity_rank_type': getattr(fpl_player, 'creativity_rank_type', raw_data.get('creativity_rank_type', 0)),
                'fpl_threat_rank_type': getattr(fpl_player, 'threat_rank_type', raw_data.get('threat_rank_type', 0)),
            }
            
            for field_name, value in comprehensive_mappings.items():
                if value is not None:
                    fpl_fields[field_name] = value
        
        return fpl_fields
    
    def _extract_fantrax_fields(self, fantrax_player: StandardizedPlayer) -> Dict[str, Any]:
        """Extract all Fantrax-specific fields from standardized player object."""
        fantrax_fields = {}
        
        # Extract from fantrax_data if available
        if fantrax_player.fantrax_data and isinstance(fantrax_player.fantrax_data, dict):
            raw_data = fantrax_player.fantrax_data
            
            field_mappings = {
                'fantrax_player_id': raw_data.get('fantrax_id'),
                'fantrax_name': raw_data.get('name'),
                'fantrax_short_name': raw_data.get('short_name'),
                'fantrax_fppg': raw_data.get('fppg'),
                'fantrax_game_time': raw_data.get('game_time'),
                'fantrax_opponent': raw_data.get('opponent'),
                'fantrax_roster_position': raw_data.get('roster_position'),
                'fantrax_injured': raw_data.get('injured'),
                'fantrax_suspended': raw_data.get('suspended'),
                'fantrax_status': raw_data.get('status'),
                'fantrax_position': raw_data.get('position'),
                'fantrax_all_positions': raw_data.get('all_positions'),
                'fantrax_team_name': raw_data.get('team_name'),
                'fantrax_team_short_name': raw_data.get('team_short_name'),
            }
            
            # Add fields that have values
            for field_name, value in field_mappings.items():
                if value is not None:
                    fantrax_fields[field_name] = value
        
        return fantrax_fields
    
    def _merge_historical_data(
        self,
        master_id: str,
        historical_data: pd.DataFrame
    ) -> Dict[str, Any]:
        """Merge historical/time-series data for a player."""
        historical_fields = {}
        
        if master_id in historical_data.index:
            player_history = historical_data.loc[master_id]
            
            # Add historical metrics (example implementation)
            # This would be expanded based on specific historical data structure
            if 'total_points_last_5' in player_history:
                historical_fields['fpl_form_last_5'] = player_history['total_points_last_5']
            
            if 'transfer_trend' in player_history:
                historical_fields['transfer_trend'] = player_history['transfer_trend']
        
        return historical_fields
    
    def _generate_metadata_fields(
        self,
        fpl_player: Optional[StandardizedPlayer],
        fantrax_player: Optional[StandardizedPlayer]
    ) -> Dict[str, Any]:
        """Generate metadata fields for the merged record."""
        metadata = {}
        
        # Data availability flags
        metadata['fpl_data_available'] = fpl_player is not None
        metadata['fantrax_data_available'] = fantrax_player is not None
        
        # Master ID confidence (simplified calculation)
        if fpl_player and fantrax_player:
            metadata['master_id_confidence'] = 0.95  # High confidence for matched players
        else:
            metadata['master_id_confidence'] = 0.85  # Lower confidence for single-platform players
        
        # Data quality score (simplified calculation)
        quality_score = 1.0
        if fpl_player and not fpl_player.canonical_name:
            quality_score -= 0.1
        if fantrax_player and not fantrax_player.canonical_name:
            quality_score -= 0.1
        
        metadata['data_quality_score'] = max(0.0, quality_score)
        
        # Timestamps and versioning
        metadata['data_last_updated'] = datetime.now()
        metadata['schema_version'] = self.schema.version
        
        return metadata
    
    def _apply_data_quality_checks(self, df: pd.DataFrame) -> pd.DataFrame:
        """Apply final data quality checks and corrections."""
        # Validate required fields
        required_fields = ['master_player_id', 'player_name', 'position']
        for field in required_fields:
            if field in df.columns:
                # Remove rows with missing required data
                df = df.dropna(subset=[field])
        
        # Standardize position values
        if 'position' in df.columns:
            valid_positions = ['GK', 'DEF', 'MID', 'FWD']
            df['position'] = df['position'].apply(
                lambda x: x if x in valid_positions else 'MID'  # Default to MID for invalid positions
            )
        
        # Ensure numeric fields are properly typed
        numeric_fields = [name for name, field_def in self.schema.fields.items() 
                         if field_def.data_type in [DataType.INTEGER, DataType.FLOAT]]
        
        for field in numeric_fields:
            if field in df.columns:
                df[field] = pd.to_numeric(df[field], errors='coerce').fillna(0)
        
        return df
    
    def _update_merge_statistics(
        self,
        result_df: pd.DataFrame,
        master_players: Dict[str, Dict[str, StandardizedPlayer]]
    ) -> None:
        """Update merge statistics based on results."""
        self.statistics.total_players = len(result_df)
        self.statistics.conflicts_detected = len(self.conflicts)
        self.statistics.conflicts_resolved = len([c for c in self.conflicts if c.resolution != "unresolved"])
        
        # Count player distribution
        for master_id, player_data in master_players.items():
            has_fpl = 'fpl' in player_data
            has_fantrax = 'fantrax' in player_data
            
            if has_fpl and has_fantrax:
                self.statistics.merged_players += 1
            elif has_fpl:
                self.statistics.fpl_only_players += 1
            elif has_fantrax:
                self.statistics.fantrax_only_players += 1
        
        # Calculate overall data quality score
        if result_df['data_quality_score'].notna().any():
            self.statistics.data_quality_score = result_df['data_quality_score'].mean()
    
    def get_merge_report(self) -> Dict[str, Any]:
        """Generate a comprehensive merge report."""
        return {
            'statistics': {
                'total_players': self.statistics.total_players,
                'fpl_only_players': self.statistics.fpl_only_players,
                'fantrax_only_players': self.statistics.fantrax_only_players,
                'merged_players': self.statistics.merged_players,
                'conflicts_detected': self.statistics.conflicts_detected,
                'conflicts_resolved': self.statistics.conflicts_resolved,
                'data_quality_score': self.statistics.data_quality_score,
                'merge_timestamp': self.statistics.merge_timestamp.isoformat()
            },
            'conflicts': [
                {
                    'field': c.field_name,
                    'master_id': c.master_id,
                    'fpl_value': str(c.fpl_value),
                    'fantrax_value': str(c.fantrax_value),
                    'resolution': c.resolution,
                    'confidence': c.confidence
                }
                for c in self.conflicts
            ],
            'schema_info': {
                'version': self.schema.version,
                'total_fields': len(self.schema.fields),
                'fpl_fields': len(self.schema.get_fields_by_source(SourcePlatform.FPL)),
                'fantrax_fields': len(self.schema.get_fields_by_source(SourcePlatform.FANTRAX)),
                'derived_fields': len(self.schema.get_fields_by_source(SourcePlatform.DERIVED)),
                'metadata_fields': len(self.schema.get_fields_by_source(SourcePlatform.METADATA))
            }
        }
    
    def export_conflicts_report(self, output_path: Path) -> None:
        """Export detailed conflicts report to CSV."""
        if not self.conflicts:
            logger.info("No conflicts to export")
            return
        
        conflicts_df = pd.DataFrame([
            {
                'field_name': c.field_name,
                'master_id': c.master_id,
                'fpl_value': c.fpl_value,
                'fantrax_value': c.fantrax_value,
                'resolution': c.resolution,
                'confidence': c.confidence
            }
            for c in self.conflicts
        ])
        
        conflicts_df.to_csv(output_path, index=False)
        logger.info(f"Conflicts report exported to {output_path}")


if __name__ == "__main__":
    # Example usage
    merger = DataMerger()
    
    # This would be called with actual player data
    # result_df = merger.merge_player_data(fpl_players, fantrax_players)
    # report = merger.get_merge_report()
    
    print(f"DataMerger initialized with schema version {merger.schema.version}")
    print(f"Schema contains {len(merger.schema.fields)} fields")