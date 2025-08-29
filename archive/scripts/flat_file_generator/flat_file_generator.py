"""
Flat File Generation Pipeline

This module implements the FlatFileGenerator class that orchestrates the complete
pipeline from API data ingestion to unified flat file generation.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Union, Tuple
from datetime import datetime, timedelta
from pathlib import Path
import pandas as pd
import numpy as np
import logging
import json
import csv
from enum import Enum

from ..data_merger import DataMerger, MergeStatistics
from ..data_objects.flat_file_schema import create_complete_flat_file_schema, FlatFileSchema
from ..data_objects.fantasy_team_schema import create_fantasy_team_flat_file_schema
from ..data_objects.core_entities import StandardizedPlayer, StandardizedManager, StandardizedTeam
# Optional imports - these will be available when the modules are implemented
try:
    from ..api_clients import FPLAPIClient, FantraxAPIClient
except ImportError:
    FPLAPIClient = None
    FantraxAPIClient = None

try:
    from ..master_id_system import MasterIDResolver
except ImportError:
    MasterIDResolver = None


logger = logging.getLogger(__name__)


class RefreshMode(Enum):
    """Refresh modes for flat file generation."""
    FULL = "full"           # Complete refresh from all sources
    INCREMENTAL = "incremental"  # Update only changed data
    VALIDATION_ONLY = "validation_only"  # Validate existing data without refresh


@dataclass
class GenerationConfig:
    """Configuration for flat file generation."""
    output_directory: Path = Path("data/processed")
    output_filename: str = "fantasy_football_flat_file.csv"
    fantasy_team_filename: str = "fantasy_team_ownership_flat_file.csv"
    backup_directory: Path = Path("data/backups")
    
    # Data source configuration
    include_fpl: bool = True
    include_fantrax: bool = True
    include_historical: bool = True
    
    # League IDs for API calls
    fpl_league_id: Optional[str] = None
    fantrax_league_id: Optional[str] = None
    
    # Quality thresholds
    min_data_quality_score: float = 0.7
    max_conflicts_allowed: int = 50
    
    # File management
    create_backups: bool = True
    max_backup_files: int = 10
    compress_backups: bool = True
    
    # Validation settings
    validate_before_save: bool = True
    export_quality_report: bool = True
    export_conflicts_report: bool = True


@dataclass
class GenerationResult:
    """Result of flat file generation process."""
    success: bool = False
    output_file: Optional[Path] = None
    fantasy_team_file: Optional[Path] = None
    records_generated: int = 0
    data_quality_score: float = 0.0
    conflicts_detected: int = 0
    conflicts_resolved: int = 0
    generation_time: datetime = field(default_factory=datetime.now)
    processing_duration: Optional[timedelta] = None
    error_message: Optional[str] = None
    warnings: List[str] = field(default_factory=list)
    
    # Detailed statistics
    fpl_players_processed: int = 0
    fantrax_players_processed: int = 0
    merged_players: int = 0
    fpl_only_players: int = 0
    fantrax_only_players: int = 0


class FlatFileGenerator:
    """
    Orchestrates the complete flat file generation pipeline.
    
    Coordinates data ingestion from multiple sources, applies Master ID resolution,
    merges data using the DataMerger, and generates the final flat file with
    comprehensive validation and quality reporting.
    """
    
    def __init__(
        self,
        config: Optional[GenerationConfig] = None,
        schema: Optional[FlatFileSchema] = None,
        fpl_client: Optional[Any] = None,  # FPLAPIClient when available
        fantrax_client: Optional[Any] = None,  # FantraxAPIClient when available
        master_id_resolver: Optional[Any] = None  # MasterIDResolver when available
    ):
        """Initialize the FlatFileGenerator with configuration and dependencies."""
        self.config = config or GenerationConfig()
        self.schema = schema or create_complete_flat_file_schema()
        
        # API clients (will be injected or created as needed)
        self.fpl_client = fpl_client
        self.fantrax_client = fantrax_client
        self.master_id_resolver = master_id_resolver
        
        # Core components
        self.data_merger = DataMerger(self.schema, master_id_resolver)
        
        # State tracking
        self.last_generation_time: Optional[datetime] = None
        self.last_result: Optional[GenerationResult] = None
        
        # Ensure output directories exist
        self.config.output_directory.mkdir(parents=True, exist_ok=True)
        if self.config.create_backups:
            self.config.backup_directory.mkdir(parents=True, exist_ok=True)
    
    def generate_flat_file(
        self,
        refresh_mode: RefreshMode = RefreshMode.FULL,
        force_refresh: bool = False
    ) -> GenerationResult:
        """
        Generate the comprehensive flat file from all configured data sources.
        
        Args:
            refresh_mode: How to refresh the data (full, incremental, validation_only)
            force_refresh: Force refresh even if recent data exists
            
        Returns:
            GenerationResult with success status and detailed metrics
        """
        start_time = datetime.now()
        result = GenerationResult()
        
        try:
            logger.info(f"Starting flat file generation in {refresh_mode.value} mode")
            
            # Check if refresh is needed
            if not force_refresh and not self._should_refresh(refresh_mode):
                logger.info("Skipping refresh - recent data available")
                result.success = True
                result.output_file = self._get_output_path()
                return result
            
            # Step 1: Data Ingestion (Unified Approach)
            logger.info("Step 1: Ingesting data from all sources into unified objects")
            unified_players = self._ingest_all_data(refresh_mode)
            
            # Count players by source for reporting
            fpl_count = sum(1 for p in unified_players.values() if p.fpl_data)
            fantrax_count = sum(1 for p in unified_players.values() if p.fantrax_data)
            
            result.fpl_players_processed = fpl_count
            result.fantrax_players_processed = fantrax_count
            
            # Step 2: Generate Flat File Records
            logger.info("Step 2: Generating flat file records from unified data")
            merged_df = self._generate_flat_file_records(unified_players)
            
            result.records_generated = len(merged_df)
            result.merged_players = self.data_merger.statistics.merged_players
            result.fpl_only_players = self.data_merger.statistics.fpl_only_players
            result.fantrax_only_players = self.data_merger.statistics.fantrax_only_players
            result.conflicts_detected = self.data_merger.statistics.conflicts_detected
            result.conflicts_resolved = self.data_merger.statistics.conflicts_resolved
            result.data_quality_score = self.data_merger.statistics.data_quality_score
            
            # Step 3: Data Quality Validation
            logger.info("Step 3: Validating data quality")
            validation_result = self._validate_data_quality(merged_df)
            
            if not validation_result.passed:
                result.success = False
                result.error_message = f"Data quality validation failed: {validation_result.message}"
                result.warnings.extend(validation_result.warnings)
                return result
            
            result.warnings.extend(validation_result.warnings)
            
            # Step 4: File Generation
            logger.info("Step 4: Generating player flat file")
            output_path = self._generate_file(merged_df)
            
            # Step 4b: Generate Fantasy Team Flat File
            logger.info("Step 4b: Generating fantasy team ownership flat file")
            fantasy_team_path = self.generate_fantasy_team_flat_file(merged_df)
            
            # Step 4c: Generate Temporal Historical Files 🕒
            logger.info("Step 4c: Generating temporal historical files")
            temporal_paths = self._generate_temporal_files(merged_df, fantasy_team_path)
            
            result.output_file = output_path
            result.fantasy_team_file = fantasy_team_path
            result.temporal_files = temporal_paths  # Add temporal file paths to result
            result.success = True
            
            # Step 5: Post-processing
            logger.info("Step 5: Post-processing and reporting")
            self._post_process(merged_df, result)
            
            # Update state
            self.last_generation_time = start_time
            self.last_result = result
            
            logger.info(f"Flat file generation completed successfully: {output_path}")
            
        except Exception as e:
            logger.error(f"Flat file generation failed: {str(e)}", exc_info=True)
            result.success = False
            result.error_message = str(e)
        
        finally:
            result.processing_duration = datetime.now() - start_time
        
        return result
    
    def generate_fantasy_team_flat_file(
        self,
        merged_players_df: pd.DataFrame,
        gameweek: int = None
    ) -> str:
        """
        Generate fantasy team ownership and captaincy flat file for analytics.
        
        Args:
            merged_players_df: The main player flat file data
            gameweek: Current gameweek (auto-detected if None)
            
        Returns:
            Path to generated fantasy team flat file
        """
        logger.info("Generating fantasy team ownership flat file")
        
        # Create fantasy team schema
        fantasy_schema = create_fantasy_team_flat_file_schema()
        
        # Auto-detect gameweek if not provided
        if gameweek is None:
            gameweek = self._get_current_gameweek()
        
        # Cache FPL manager teams once at the beginning for efficiency
        logger.info("Loading FPL manager teams for ownership tracking...")
        try:
            self._cached_fpl_teams = self._get_all_fpl_manager_teams(gameweek)
            self._cached_fpl_managers = self._get_fpl_league_managers()
            logger.info(f"Cached {len(self._cached_fpl_teams)} FPL teams for ownership analysis")
        except Exception as e:
            logger.error(f"Failed to load FPL teams: {e}")
            self._cached_fpl_teams = {}
            self._cached_fpl_managers = []
        
        # Generate fantasy team records
        fantasy_records = []
        
        # Process each player's ownership data
        for _, player_row in merged_players_df.iterrows():
            master_player_id = player_row.get('master_player_id')
            player_name = player_row.get('player_name')
            
            if not master_player_id:
                continue
            
            # Extract FPL ownership data
            fpl_ownership_data = self._extract_fpl_ownership_data(player_row)
            
            # Extract Fantrax ownership data  
            fantrax_ownership_data = self._extract_fantrax_ownership_data(player_row)
            
            # Create records for each manager who owns this player
            manager_records = self._create_manager_ownership_records(
                player_row, gameweek
            )
            
            fantasy_records.extend(manager_records)
        
        # Convert to DataFrame
        fantasy_df = pd.DataFrame(fantasy_records)
        
        # Apply schema validation and formatting
        fantasy_df = self._apply_fantasy_team_schema(fantasy_df, fantasy_schema)
        
        # Generate output file
        output_path = self.config.output_directory / self.config.fantasy_team_filename
        fantasy_df.to_csv(output_path, index=False)
        
        logger.info(f"Fantasy team flat file generated: {output_path} ({len(fantasy_df)} records)")
        
        # Clean up cached data to free memory
        if hasattr(self, '_cached_fpl_teams'):
            delattr(self, '_cached_fpl_teams')
        if hasattr(self, '_cached_fpl_managers'):
            delattr(self, '_cached_fpl_managers')
        
        return str(output_path)
    
    def _extract_fpl_ownership_data(self, player_row: pd.Series) -> Dict[str, Any]:
        """Extract FPL ownership data from player row."""
        return {
            'ownership_percentage': player_row.get('fpl_selected_by_percent', 0.0),
            'captaincy_percentage': player_row.get('fpl_captaincy_percentage', 0.0),
            'vice_captaincy_percentage': player_row.get('fpl_vice_captaincy_percentage', 0.0),
            'current_price': player_row.get('fpl_now_cost', 0.0) / 10.0,  # Convert from tenths
            'price_change': player_row.get('fpl_cost_change_event', 0.0) / 10.0
        }
    
    def _extract_fantrax_ownership_data(self, player_row: pd.Series) -> Dict[str, Any]:
        """Extract Fantrax ownership data from player row."""
        return {
            'ownership_percentage': player_row.get('fantrax_ownership_percentage', 0.0),
            'roster_percentage': player_row.get('fantrax_roster_percentage', 0.0),
            'trade_value': player_row.get('fantrax_trade_value', 0.0)
        }
    
    def _create_manager_ownership_records(
        self,
        player_row: pd.Series,
        gameweek: int
    ) -> List[Dict[str, Any]]:
        """Create ownership records for managers who own this player."""
        records = []
        
        master_player_id = player_row.get('master_player_id')
        player_name = player_row.get('player_name')
        
        if not master_player_id:
            return records
        
        # 1. FANTRAX OWNERSHIP (Draft League - One Owner Per Player)
        if player_row.get('fantrax_data_available', False):
            fantrax_manager_name = player_row.get('fantrax_manager_name') 
            master_manager_id = player_row.get('master_manager_id')
            
            if fantrax_manager_name and master_manager_id != 'manager_aggregate_fpl':
                record = self._create_fantrax_ownership_record(player_row, gameweek)
                records.append(record)
        
        # 2. FPL OWNERSHIP (Multiple Owners Possible)
        if player_row.get('fpl_data_available', False):
            fpl_player_id = player_row.get('fpl_player_id')
            
            if fpl_player_id:
                # Use cached FPL teams if available (passed from parent method)
                if hasattr(self, '_cached_fpl_teams') and hasattr(self, '_cached_fpl_managers'):
                    # Create lookup for FPL managers
                    fpl_manager_lookup = {m['fpl_entry_id']: m for m in self._cached_fpl_managers}
                    
                    for entry_id, team_picks in self._cached_fpl_teams.items():
                        manager_info = fpl_manager_lookup.get(entry_id)
                        if not manager_info:
                            continue
                        
                        # Check if this manager owns this player
                        player_pick = None
                        for pick in team_picks:
                            if pick.get('element') == fpl_player_id:
                                player_pick = pick
                                break
                        
                        if player_pick:
                            record = self._create_fpl_ownership_record(
                                player_row, manager_info, player_pick, gameweek
                            )
            records.append(record)
        
        return records
    
    def _calculate_ownership_difference(self, fpl_pct: float, fantrax_pct: float) -> str:
        """Calculate ownership difference category."""
        fpl_owned = fpl_pct > 0
        fantrax_owned = fantrax_pct > 0
        
        if fpl_owned and fantrax_owned:
            return 'both'
        elif fpl_owned and not fantrax_owned:
            return 'fpl_only'
        elif not fpl_owned and fantrax_owned:
            return 'fantrax_only'
        else:
            return 'neither'
    
    def _apply_fantasy_team_schema(self, df: pd.DataFrame, schema: FlatFileSchema) -> pd.DataFrame:
        """Apply fantasy team schema validation and formatting."""
        # Ensure all schema fields exist
        for field_name, field_def in schema.fields.items():
            if field_name not in df.columns:
                if field_def.default_value is not None:
                    df[field_name] = field_def.default_value
                else:
                    df[field_name] = None
        
        # Reorder columns to match schema
        schema_columns = list(schema.fields.keys())
        existing_columns = [col for col in schema_columns if col in df.columns]
        df = df[existing_columns]
        
        return df
    
    def _get_current_gameweek(self) -> int:
        """Get current gameweek from FPL API or estimate."""
        try:
            if self.fpl_client:
                # Get from FPL API
                bootstrap_data = self.fpl_client._get_bootstrap_data()
                current_event = next((event for event in bootstrap_data.get('events', []) 
                                    if event.get('is_current')), None)
                if current_event:
                    return current_event['id']
        except Exception as e:
            logger.warning(f"Could not get current gameweek from API: {e}")
        
        # Fallback: estimate based on date
        # Premier League typically starts in August, 38 gameweeks
        from datetime import datetime
        now = datetime.now()
        if now.month >= 8:  # New season
            weeks_since_august = (now - datetime(now.year, 8, 1)).days // 7
            return min(max(1, weeks_since_august), 38)
        else:  # Previous season
            weeks_since_august = (now - datetime(now.year - 1, 8, 1)).days // 7
            return min(max(1, weeks_since_august), 38)
    
    def _should_refresh(self, refresh_mode: RefreshMode) -> bool:
        """Determine if data refresh is needed based on mode and last update time."""
        if refresh_mode == RefreshMode.VALIDATION_ONLY:
            return False
        
        if refresh_mode == RefreshMode.FULL:
            return True
        
        # For incremental mode, check if we have recent data
        if self.last_generation_time is None:
            return True
        
        # Refresh if data is older than 1 hour (configurable)
        time_threshold = datetime.now() - timedelta(hours=1)
        return self.last_generation_time < time_threshold
    
    def _ingest_all_data(
        self,
        refresh_mode: RefreshMode
    ) -> Dict[str, StandardizedPlayer]:
        """
        Ingest data from all configured sources and create unified StandardizedPlayer objects.
        
        Returns:
            Dict mapping master_player_id to StandardizedPlayer with all source data populated
        """
        unified_players = {}  # master_player_id -> StandardizedPlayer
        
        # Ingest FPL data
        if self.config.include_fpl and self.fpl_client:
            try:
                logger.info("Ingesting FPL data")
                fpl_count = self._ingest_fpl_data_into_unified(unified_players)
                logger.info(f"Populated FPL data for {fpl_count} players")
            except Exception as e:
                logger.error(f"FPL data ingestion failed: {str(e)}")
                # Continue with other sources
        
        # Ingest Fantrax data
        if self.config.include_fantrax and self.fantrax_client:
            try:
                logger.info("Ingesting Fantrax data")
                fantrax_count = self._ingest_fantrax_data_into_unified(unified_players)
                logger.info(f"Populated Fantrax data for {fantrax_count} players")
            except Exception as e:
                logger.error(f"Fantrax data ingestion failed: {str(e)}")
                # Continue with other sources
        
        # Ingest historical data
        if self.config.include_historical:
            try:
                logger.info("Loading historical data")
                historical_count = self._ingest_historical_data_into_unified(unified_players)
                if historical_count > 0:
                    logger.info(f"Populated historical data for {historical_count} players")
            except Exception as e:
                logger.error(f"Historical data loading failed: {str(e)}")
                # Continue without historical data
        
        logger.info(f"Created {len(unified_players)} unified StandardizedPlayer objects")
        return unified_players
    
    def _ingest_fpl_data_into_unified(self, unified_players: Dict[str, StandardizedPlayer]) -> int:
        """
        Ingest FPL data and populate into unified StandardizedPlayer objects.
        
        Args:
            unified_players: Dict to populate with StandardizedPlayer objects
            
        Returns:
            Number of players processed
        """
        if not self.fpl_client:
            raise ValueError("FPL client not configured")
        
        logger.info("Fetching FPL data from API...")
        try:
            import asyncio
            
            # Get FPL players with Master IDs resolved
            fpl_players_with_ids = asyncio.run(self.fpl_client.get_players_with_master_ids())
            
            processed_count = 0
            for fpl_player_data in fpl_players_with_ids:
                try:
                    master_id = fpl_player_data.master_player_id
                    if not master_id:
                        # Generate temporary master ID for unmapped players
                        master_id = f"player_master_fpl_{fpl_player_data.fpl_id}"
                    
                    # Get or create StandardizedPlayer for this master ID
                    if master_id not in unified_players:
                        unified_players[master_id] = self._create_empty_standardized_player(master_id)
                    
                    # Populate FPL data into the StandardizedPlayer
                    self._populate_fpl_data(unified_players[master_id], fpl_player_data)
                    processed_count += 1
                    
                except Exception as e:
                    logger.warning(f"Error processing FPL player {fpl_player_data.web_name}: {e}")
                    continue
            
            logger.info(f"Successfully processed {processed_count} FPL players")
            return processed_count
            
        except Exception as e:
            logger.error(f"Error fetching FPL data: {e}")
            return 0
    
    def _create_empty_standardized_player(self, master_id: str) -> StandardizedPlayer:
        """Create an empty StandardizedPlayer with just the master ID."""
        from ..data_objects.core_entities import StandardizedPlayer, Position
        
        return StandardizedPlayer(
            master_player_id=master_id,
            canonical_name="",  # Will be populated by first source
            position=Position.MIDFIELDER,  # Default, will be updated
            real_team_code="UNK"  # Default, will be updated
        )
    
    def _populate_fpl_data(self, player: StandardizedPlayer, fpl_data: 'FPLPlayerData') -> None:
        """Populate FPL data into a StandardizedPlayer object."""
        from ..data_objects.core_entities import Position
        
        # Set basic info if not already set (first source wins for canonical data)
        if not player.canonical_name:
            player.canonical_name = fpl_data.full_name
        
        # Map FPL position to enum
        position_map = {
            'GKP': Position.GOALKEEPER,
            'DEF': Position.DEFENDER, 
            'MID': Position.MIDFIELDER,
            'FWD': Position.FORWARD
        }
        if fpl_data.position in position_map:
            player.position = position_map[fpl_data.position]
        
        # Set team code (use factory helper)
        from ..data_objects.factories import DataObjectFactory
        player.real_team_code = DataObjectFactory._get_team_code_from_name(fpl_data.team_name)
        
        # Populate FPL-specific fields
        player.current_price = fpl_data.price
        player.total_points = fpl_data.total_points
        player.selected_by_percent = fpl_data.selected_by_percent
        
        # Store raw FPL data for detailed field extraction
        player.fpl_data = fpl_data.raw_fpl_data or {}
        
        # Extract ALL 101 FPL fields from raw data (comprehensive extraction)
        if fpl_data.raw_fpl_data:
            raw_data = fpl_data.raw_fpl_data
            
            # Store ALL raw FPL data as a comprehensive dictionary for later field extraction
            # This ensures we capture ALL 101+ fields from the FPL API
            player.fpl_raw_data_comprehensive = raw_data
            
            # Basic performance stats (original fields)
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
            
            # Transfer data
            player.transfers_in = raw_data.get('transfers_in', 0)
            player.transfers_out = raw_data.get('transfers_out', 0)
            player.transfers_in_event = raw_data.get('transfers_in_event', 0)
            player.transfers_out_event = raw_data.get('transfers_out_event', 0)
            
            # ✨ COMPREHENSIVE FPL FIELD EXTRACTION ✨
            # Extract ALL remaining FPL API fields that we were missing
            
            # Per-90 stats
            player.assists_per_90 = DataObjectFactory._safe_float(raw_data.get('assists_per_90', 0))
            player.clean_sheets_per_90 = DataObjectFactory._safe_float(raw_data.get('clean_sheets_per_90', 0))
            player.goals_conceded_per_90 = DataObjectFactory._safe_float(raw_data.get('goals_conceded_per_90', 0))
            player.saves_per_90 = DataObjectFactory._safe_float(raw_data.get('saves_per_90', 0))
            player.starts_per_90 = DataObjectFactory._safe_float(raw_data.get('starts_per_90', 0))
            player.expected_goals_per_90 = DataObjectFactory._safe_float(raw_data.get('expected_goals_per_90', 0))
            player.expected_assists_per_90 = DataObjectFactory._safe_float(raw_data.get('expected_assists_per_90', 0))
            player.expected_goal_involvements_per_90 = DataObjectFactory._safe_float(raw_data.get('expected_goal_involvements_per_90', 0))
            player.expected_goals_conceded_per_90 = DataObjectFactory._safe_float(raw_data.get('expected_goals_conceded_per_90', 0))
            
            # Financial/Value fields
            player.value_form = DataObjectFactory._safe_float(raw_data.get('value_form'))
            player.value_season = DataObjectFactory._safe_float(raw_data.get('value_season'))
            player.cost_change_event_fall = raw_data.get('cost_change_event_fall', 0)
            player.cost_change_start_fall = raw_data.get('cost_change_start_fall', 0)
            
            # Ranking fields (all the ranking data we were missing!)
            player.form_rank = raw_data.get('form_rank', 0)
            player.form_rank_type = raw_data.get('form_rank_type', 0)
            player.points_per_game_rank = raw_data.get('points_per_game_rank', 0)
            player.points_per_game_rank_type = raw_data.get('points_per_game_rank_type', 0)
            player.selected_rank = raw_data.get('selected_rank', 0)
            player.selected_rank_type = raw_data.get('selected_rank_type', 0)
            player.now_cost_rank = raw_data.get('now_cost_rank', 0)
            player.now_cost_rank_type = raw_data.get('now_cost_rank_type', 0)
            player.ict_index_rank = raw_data.get('ict_index_rank', 0)
            player.ict_index_rank_type = raw_data.get('ict_index_rank_type', 0)
            player.influence_rank = raw_data.get('influence_rank', 0)
            player.influence_rank_type = raw_data.get('influence_rank_type', 0)
            player.creativity_rank = raw_data.get('creativity_rank', 0)
            player.creativity_rank_type = raw_data.get('creativity_rank_type', 0)
            player.threat_rank = raw_data.get('threat_rank', 0)
            player.threat_rank_type = raw_data.get('threat_rank_type', 0)
            
            # Dream team fields
            player.dreamteam_count = raw_data.get('dreamteam_count', 0)
            player.in_dreamteam = raw_data.get('in_dreamteam', False)
            
            # Additional defensive stats
            player.recoveries = raw_data.get('recoveries', 0)
            player.tackles = raw_data.get('tackles', 0)
            player.clearances_blocks_interceptions = raw_data.get('clearances_blocks_interceptions', 0)
            
            # Additional player info
            player.own_goals = raw_data.get('own_goals', 0)
            player.penalties_saved = raw_data.get('penalties_saved', 0)
            player.penalties_missed = raw_data.get('penalties_missed', 0)
            
            # Player availability and status
            player.can_select = raw_data.get('can_select', True)
            player.can_transact = raw_data.get('can_transact', True)
            player.chance_of_playing_next_round = raw_data.get('chance_of_playing_next_round')
            player.chance_of_playing_this_round = raw_data.get('chance_of_playing_this_round')
            player.status = raw_data.get('status', 'a')
            player.news = raw_data.get('news', '')
            player.news_added = raw_data.get('news_added')
            
            # Expected points (HUGE for team selection!)
            player.ep_next = DataObjectFactory._safe_float(raw_data.get('ep_next', 0))
            player.ep_this = DataObjectFactory._safe_float(raw_data.get('ep_this', 0))
            
            # Set piece taking orders (valuable fantasy intel!)
            player.corners_and_indirect_freekicks_order = raw_data.get('corners_and_indirect_freekicks_order')
            player.corners_and_indirect_freekicks_text = raw_data.get('corners_and_indirect_freekicks_text', '')
            player.direct_freekicks_order = raw_data.get('direct_freekicks_order')
            player.direct_freekicks_text = raw_data.get('direct_freekicks_text', '')
            player.penalties_order = raw_data.get('penalties_order')
            player.penalties_text = raw_data.get('penalties_text', '')
            
            # Player metadata
            player.photo = raw_data.get('photo', '')
            player.removed = raw_data.get('removed', False)
            player.special = raw_data.get('special', False)
            player.squad_number = raw_data.get('squad_number')
            player.region = raw_data.get('region', 0)
            player.team_join_date = raw_data.get('team_join_date')
            player.birth_date = raw_data.get('birth_date')
            player.has_temporary_code = raw_data.get('has_temporary_code', False)
            player.opta_code = raw_data.get('opta_code', '')
            player.games_back = raw_data.get('games_back')
            player.waiver_wire_order = raw_data.get('waiver_wire_order')
            
            logger.debug(f"Extracted comprehensive FPL data for {fpl_data.full_name}: {len([k for k in dir(player) if not k.startswith('_')])} player attributes")
    
    def _populate_fantrax_data(self, player: StandardizedPlayer, fantrax_data: 'FantraxPlayerData') -> None:
        """Populate Fantrax data into a StandardizedPlayer object."""
        from ..data_objects.core_entities import Position
        
        # Set basic info if not already set (first source wins for canonical data)
        if not player.canonical_name:
            player.canonical_name = fantrax_data.name
        
        # Map Fantrax position to enum (if available)
        if hasattr(fantrax_data, 'position') and fantrax_data.position:
            position_map = {
                'GK': Position.GOALKEEPER,
                'DEF': Position.DEFENDER, 
                'MID': Position.MIDFIELDER,
                'FWD': Position.FORWARD,
                'D': Position.DEFENDER,
                'M': Position.MIDFIELDER,
                'F': Position.FORWARD,
                'G': Position.GOALKEEPER
            }
            if fantrax_data.position in position_map:
                player.position = position_map[fantrax_data.position]
        
        # Set team code (use factory helper)
        from ..data_objects.factories import DataObjectFactory
        if hasattr(fantrax_data, 'team_name') and fantrax_data.team_name:
            player.real_team_code = DataObjectFactory._get_team_code_from_name(fantrax_data.team_name)
        
        # Store raw Fantrax data for detailed field extraction
        player.fantrax_data = fantrax_data.raw_fantrax_data or {}
        
        # Extract basic Fantrax stats if available
        if hasattr(fantrax_data, 'fppg'):
            player.fantrax_fppg = fantrax_data.fppg
    
    def _ingest_fantrax_data_into_unified(self, unified_players: Dict[str, StandardizedPlayer]) -> int:
        """
        Ingest Fantrax data and populate into unified StandardizedPlayer objects.
        
        Args:
            unified_players: Dict to populate with StandardizedPlayer objects
            
        Returns:
            Number of players processed
        """
        if not self.fantrax_client:
            logger.warning("Fantrax client not configured - skipping Fantrax data")
            return 0
        
        logger.info("Fetching Fantrax data from API...")
        try:
            # Get all players with Master IDs
            fantrax_players_with_ids = self.fantrax_client.get_all_players_with_master_ids()
            
            processed_count = 0
            for fantrax_player_data in fantrax_players_with_ids:
                try:
                    # Generate master ID if none exists
                    if not fantrax_player_data.master_player_id:
                        master_id = f"player_master_fx_{fantrax_player_data.fantrax_id}"
                    else:
                        master_id = fantrax_player_data.master_player_id
                    
                    # Get or create StandardizedPlayer for this master ID
                    if master_id not in unified_players:
                        unified_players[master_id] = self._create_empty_standardized_player(master_id)
                    
                    # Populate Fantrax data into the StandardizedPlayer
                    self._populate_fantrax_data(unified_players[master_id], fantrax_player_data)
                    processed_count += 1
                    
                except Exception as e:
                    logger.warning(f"Error processing Fantrax player {fantrax_player_data.name}: {e}")
                    continue
            
            logger.info(f"Successfully processed {processed_count} Fantrax players")
            return processed_count
            
        except Exception as e:
            logger.error(f"Error fetching Fantrax data: {e}")
            return 0
    
    def _ingest_historical_data_into_unified(self, unified_players: Dict[str, StandardizedPlayer]) -> int:
        """
        Ingest historical data and populate into unified StandardizedPlayer objects.
        
        Args:
            unified_players: Dict to populate with StandardizedPlayer objects
            
        Returns:
            Number of players processed
        """
        # Historical data loading not yet implemented
        logger.info("Historical data loading not yet implemented")
        return 0
    
    def _generate_flat_file_records(self, unified_players: Dict[str, StandardizedPlayer]) -> pd.DataFrame:
        """
        Generate flat file records directly from unified StandardizedPlayer objects.
        
        Args:
            unified_players: Dict of master_player_id -> StandardizedPlayer
            
        Returns:
            DataFrame with flat file records
        """
        records = []
        
        for master_id, player in unified_players.items():
            try:
                record = self._extract_flat_file_record(player)
                records.append(record)
            except Exception as e:
                logger.warning(f"Error extracting record for player {master_id}: {e}")
                continue
        
        df = pd.DataFrame(records)
        logger.info(f"Generated {len(df)} flat file records from {len(unified_players)} unified players")
        
        return df
    
    def _extract_flat_file_record(self, player: StandardizedPlayer) -> Dict[str, Any]:
        """
        Extract a flat file record directly from a StandardizedPlayer object.
        
        Args:
            player: StandardizedPlayer with data from all sources
            
        Returns:
            Dict with all flat file fields populated
        """
        record = {}
        
        # Core identity fields
        record['master_player_id'] = player.master_player_id
        record['player_name'] = player.canonical_name
        record['position'] = player.position.value if player.position else 'MID'
        record['real_team_name'] = player.real_team_code
        
        # Master ID fields - populate based on platform
        record['master_manager_id'] = self._get_manager_id_for_player(player)
        record['master_team_id'] = self._get_team_id_for_player(player)
        
        # FPL fields - extract from StandardizedPlayer attributes and raw data
        if player.fpl_data:
            record.update(self._extract_fpl_fields_from_player(player))
            record['fpl_data_available'] = True
        else:
            record.update(self._get_empty_fpl_fields())
            record['fpl_data_available'] = False
        
        # Fantrax fields - extract from raw data
        if player.fantrax_data:
            record.update(self._extract_fantrax_fields_from_player(player))
            record['fantrax_data_available'] = True
        else:
            record.update(self._get_empty_fantrax_fields())
            record['fantrax_data_available'] = False
        
        # Metadata fields
        record['data_last_updated'] = datetime.now()
        record['master_id_confidence'] = 0.85  # Default confidence
        record['data_quality_score'] = 1.0
        record['schema_version'] = '1.0.0'
        
        return record
    
    def _extract_fpl_fields_from_player(self, player: StandardizedPlayer) -> Dict[str, Any]:
        """Extract FPL fields from StandardizedPlayer object."""
        fpl_fields = {}
        
        # Get FPL ID from raw data
        fpl_id = player.fpl_data.get('id', 0) if player.fpl_data else 0
        
        # Basic FPL fields from StandardizedPlayer attributes
        fpl_fields.update({
            'fpl_player_id': fpl_id,
            'fpl_total_points': player.total_points or 0,
            'fpl_form': player.form or 0.0,
            'fpl_points_per_game': player.points_per_game or 0.0,
            'fpl_selected_by_percent': player.selected_by_percent or 0.0,
            'fpl_goals_scored': player.goals_scored or 0,
            'fpl_assists': player.assists or 0,
            'fpl_clean_sheets': player.clean_sheets or 0,
            'fpl_goals_conceded': player.goals_conceded or 0,
            'fpl_saves': player.saves or 0,
            'fpl_yellow_cards': player.yellow_cards or 0,
            'fpl_red_cards': player.red_cards or 0,
            'fpl_bonus': player.bonus or 0,
            'fpl_bps': player.bps or 0,
            'fpl_minutes': player.minutes or 0,
            'fpl_starts': player.starts or 0,
            'fpl_expected_goals': player.expected_goals or 0.0,
            'fpl_expected_assists': player.expected_assists or 0.0,
            'fpl_expected_goals_conceded': player.expected_goals_conceded or 0.0,
            'fpl_expected_goal_involvements': player.expected_goal_involvements or 0.0,
            'fpl_ict_index': player.ict_index or 0.0,
            'fpl_influence': player.influence or 0.0,
            'fpl_creativity': player.creativity or 0.0,
            'fpl_threat': player.threat or 0.0,
            'fpl_transfers_in': player.transfers_in or 0,
            'fpl_transfers_out': player.transfers_out or 0,
            'fpl_transfers_in_event': player.transfers_in_event or 0,
            'fpl_transfers_out_event': player.transfers_out_event or 0,
        })
        
        # 🔥 COMPREHENSIVE FPL FIELD EXTRACTION - ALL 101+ FIELDS!
        if player.fpl_data:
            raw_data = player.fpl_data
            
            # Basic additional fields 
            fpl_fields.update({
                'fpl_first_name': raw_data.get('first_name', ''),
                'fpl_second_name': raw_data.get('second_name', ''),
                'fpl_web_name': raw_data.get('web_name', ''),
                'fpl_element_type': raw_data.get('element_type', 0),
                'fpl_team_id': raw_data.get('team', 0),
                'fpl_team_code': raw_data.get('team_code', 0),
                'fpl_now_cost': raw_data.get('now_cost', 0),
                'fpl_cost_change_event': raw_data.get('cost_change_event', 0),
                'fpl_cost_change_start': raw_data.get('cost_change_start', 0),
                'fpl_cost_change_event_fall': raw_data.get('cost_change_event_fall', 0),
                'fpl_cost_change_start_fall': raw_data.get('cost_change_start_fall', 0),
                'fpl_event_points': raw_data.get('event_points', 0),
                'fpl_value_form': raw_data.get('value_form', 0.0),
                'fpl_value_season': raw_data.get('value_season', 0.0),
                'fpl_dreamteam_count': raw_data.get('dreamteam_count', 0),
                'fpl_in_dreamteam': raw_data.get('in_dreamteam', False),
                'fpl_own_goals': raw_data.get('own_goals', 0),
                'fpl_penalties_saved': raw_data.get('penalties_saved', 0),
                'fpl_penalties_missed': raw_data.get('penalties_missed', 0),
            })
            
            # ✨ ALL THE COMPREHENSIVE FIELDS WE EXTRACTED ✨
            
            # Per-90 stats (from StandardizedPlayer attributes we populated)
            if hasattr(player, 'assists_per_90'):
                fpl_fields['fpl_assists_per_90'] = getattr(player, 'assists_per_90', 0.0)
            if hasattr(player, 'clean_sheets_per_90'):
                fpl_fields['fpl_clean_sheets_per_90'] = getattr(player, 'clean_sheets_per_90', 0.0)
            if hasattr(player, 'goals_conceded_per_90'):
                fpl_fields['fpl_goals_conceded_per_90'] = getattr(player, 'goals_conceded_per_90', 0.0)
            if hasattr(player, 'saves_per_90'):
                fpl_fields['fpl_saves_per_90'] = getattr(player, 'saves_per_90', 0.0)
            if hasattr(player, 'starts_per_90'):
                fpl_fields['fpl_starts_per_90'] = getattr(player, 'starts_per_90', 0.0)
            if hasattr(player, 'expected_goals_per_90'):
                fpl_fields['fpl_expected_goals_per_90'] = getattr(player, 'expected_goals_per_90', 0.0)
            if hasattr(player, 'expected_assists_per_90'):
                fpl_fields['fpl_expected_assists_per_90'] = getattr(player, 'expected_assists_per_90', 0.0)
            if hasattr(player, 'expected_goal_involvements_per_90'):
                fpl_fields['fpl_expected_goal_involvements_per_90'] = getattr(player, 'expected_goal_involvements_per_90', 0.0)
            if hasattr(player, 'expected_goals_conceded_per_90'):
                fpl_fields['fpl_expected_goals_conceded_per_90'] = getattr(player, 'expected_goals_conceded_per_90', 0.0)
                
            # 🏆 RANKING FIELDS (Critical missing data!)
            if hasattr(player, 'form_rank'):
                fpl_fields['fpl_form_rank'] = getattr(player, 'form_rank', 0)
            if hasattr(player, 'form_rank_type'):
                fpl_fields['fpl_form_rank_type'] = getattr(player, 'form_rank_type', 0)
            if hasattr(player, 'points_per_game_rank'):
                fpl_fields['fpl_points_per_game_rank'] = getattr(player, 'points_per_game_rank', 0)
            if hasattr(player, 'points_per_game_rank_type'):
                fpl_fields['fpl_points_per_game_rank_type'] = getattr(player, 'points_per_game_rank_type', 0)
            if hasattr(player, 'selected_rank'):
                fpl_fields['fpl_selected_rank'] = getattr(player, 'selected_rank', 0)
            if hasattr(player, 'selected_rank_type'):
                fpl_fields['fpl_selected_rank_type'] = getattr(player, 'selected_rank_type', 0)
            if hasattr(player, 'now_cost_rank'):
                fpl_fields['fpl_now_cost_rank'] = getattr(player, 'now_cost_rank', 0)
            if hasattr(player, 'now_cost_rank_type'):
                fpl_fields['fpl_now_cost_rank_type'] = getattr(player, 'now_cost_rank_type', 0)
            if hasattr(player, 'ict_index_rank'):
                fpl_fields['fpl_ict_index_rank'] = getattr(player, 'ict_index_rank', 0)
            if hasattr(player, 'ict_index_rank_type'):
                fpl_fields['fpl_ict_index_rank_type'] = getattr(player, 'ict_index_rank_type', 0)
            if hasattr(player, 'influence_rank'):
                fpl_fields['fpl_influence_rank'] = getattr(player, 'influence_rank', 0)
            if hasattr(player, 'influence_rank_type'):
                fpl_fields['fpl_influence_rank_type'] = getattr(player, 'influence_rank_type', 0)
            if hasattr(player, 'creativity_rank'):
                fpl_fields['fpl_creativity_rank'] = getattr(player, 'creativity_rank', 0)
            if hasattr(player, 'creativity_rank_type'):
                fpl_fields['fpl_creativity_rank_type'] = getattr(player, 'creativity_rank_type', 0)
            if hasattr(player, 'threat_rank'):
                fpl_fields['fpl_threat_rank'] = getattr(player, 'threat_rank', 0)
            if hasattr(player, 'threat_rank_type'):
                fpl_fields['fpl_threat_rank_type'] = getattr(player, 'threat_rank_type', 0)
                
            # 🔥 EXPECTED POINTS (HUGE for fantasy management!)
            if hasattr(player, 'ep_next'):
                fpl_fields['fpl_ep_next'] = getattr(player, 'ep_next', 0.0)
            if hasattr(player, 'ep_this'):
                fpl_fields['fpl_ep_this'] = getattr(player, 'ep_this', 0.0)
                
            # Player availability and status
            if hasattr(player, 'can_select'):
                fpl_fields['fpl_can_select'] = getattr(player, 'can_select', True)
            if hasattr(player, 'can_transact'):
                fpl_fields['fpl_can_transact'] = getattr(player, 'can_transact', True)
            if hasattr(player, 'chance_of_playing_next_round'):
                fpl_fields['fpl_chance_of_playing_next_round'] = getattr(player, 'chance_of_playing_next_round', None)
            if hasattr(player, 'chance_of_playing_this_round'):
                fpl_fields['fpl_chance_of_playing_this_round'] = getattr(player, 'chance_of_playing_this_round', None)
            if hasattr(player, 'status'):
                fpl_fields['fpl_status'] = getattr(player, 'status', 'a')
            if hasattr(player, 'news'):
                fpl_fields['fpl_news'] = getattr(player, 'news', '')
            if hasattr(player, 'news_added'):
                fpl_fields['fpl_news_added'] = getattr(player, 'news_added', None)
                
            # 🏆 SET PIECE TAKERS (Valuable fantasy intel!)
            if hasattr(player, 'corners_and_indirect_freekicks_order'):
                fpl_fields['fpl_corners_and_indirect_freekicks_order'] = getattr(player, 'corners_and_indirect_freekicks_order', None)
            if hasattr(player, 'corners_and_indirect_freekicks_text'):
                fpl_fields['fpl_corners_and_indirect_freekicks_text'] = getattr(player, 'corners_and_indirect_freekicks_text', '')
            if hasattr(player, 'direct_freekicks_order'):
                fpl_fields['fpl_direct_freekicks_order'] = getattr(player, 'direct_freekicks_order', None)
            if hasattr(player, 'direct_freekicks_text'):
                fpl_fields['fpl_direct_freekicks_text'] = getattr(player, 'direct_freekicks_text', '')
            if hasattr(player, 'penalties_order'):
                fpl_fields['fpl_penalties_order'] = getattr(player, 'penalties_order', None)
            if hasattr(player, 'penalties_text'):
                fpl_fields['fpl_penalties_text'] = getattr(player, 'penalties_text', '')
                
            # Additional defensive stats
            if hasattr(player, 'recoveries'):
                fpl_fields['fpl_recoveries'] = getattr(player, 'recoveries', 0)
            if hasattr(player, 'tackles'):
                fpl_fields['fpl_tackles'] = getattr(player, 'tackles', 0)
            if hasattr(player, 'clearances_blocks_interceptions'):
                fpl_fields['fpl_clearances_blocks_interceptions'] = getattr(player, 'clearances_blocks_interceptions', 0)
                
            # Player metadata
            if hasattr(player, 'photo'):
                fpl_fields['fpl_photo'] = getattr(player, 'photo', '')
            if hasattr(player, 'removed'):
                fpl_fields['fpl_removed'] = getattr(player, 'removed', False)
            if hasattr(player, 'special'):
                fpl_fields['fpl_special'] = getattr(player, 'special', False)
            if hasattr(player, 'squad_number'):
                fpl_fields['fpl_squad_number'] = getattr(player, 'squad_number', None)
            if hasattr(player, 'region'):
                fpl_fields['fpl_region'] = getattr(player, 'region', 0)
            if hasattr(player, 'team_join_date'):
                fpl_fields['fpl_team_join_date'] = getattr(player, 'team_join_date', None)
            if hasattr(player, 'birth_date'):
                fpl_fields['fpl_birth_date'] = getattr(player, 'birth_date', None)
            if hasattr(player, 'has_temporary_code'):
                fpl_fields['fpl_has_temporary_code'] = getattr(player, 'has_temporary_code', False)
            if hasattr(player, 'opta_code'):
                fpl_fields['fpl_opta_code'] = getattr(player, 'opta_code', '')
        
        return fpl_fields
    
    def _extract_fantrax_fields_from_player(self, player: StandardizedPlayer) -> Dict[str, Any]:
        """Extract Fantrax fields from StandardizedPlayer object."""
        fantrax_fields = {}
        
        if player.fantrax_data:
            raw_data = player.fantrax_data
            fantrax_fields.update({
                'fantrax_player_id': raw_data.get('fantrax_id', ''),
                'fantrax_name': raw_data.get('name', ''),
                'fantrax_short_name': raw_data.get('short_name', ''),
                'fantrax_fppg': raw_data.get('fppg', 0.0),
                'fantrax_game_time': raw_data.get('game_time', ''),
                'fantrax_opponent': raw_data.get('opponent', ''),
                'fantrax_roster_position': raw_data.get('roster_position', ''),
                'fantrax_injured': raw_data.get('injured', False),
                'fantrax_suspended': raw_data.get('suspended', False),
                'fantrax_status': raw_data.get('status', ''),
                'fantrax_position': raw_data.get('position', ''),
                'fantrax_all_positions': raw_data.get('all_positions', ''),
                'fantrax_team_name': raw_data.get('team_name', ''),
                'fantrax_team_short_name': raw_data.get('team_short_name', ''),
                # Manager and fantasy team fields
                'fantrax_manager_id': raw_data.get('fantasy_team_id', ''),
                'fantrax_manager_name': raw_data.get('manager_name', ''),
                'fantrax_fantasy_team_name': raw_data.get('fantasy_team_name', ''),
            })
        
        return fantrax_fields
    
    def _get_empty_fpl_fields(self) -> Dict[str, Any]:
        """Get empty FPL fields with default values."""
        return {
            'fpl_player_id': 0,
            'fpl_first_name': '',
            'fpl_second_name': '',
            'fpl_web_name': '',
            'fpl_element_type': 0,
            'fpl_team_id': 0,
            'fpl_team_code': 0,
            'fpl_total_points': 0,
            'fpl_event_points': 0,
            'fpl_form': 0.0,
            'fpl_points_per_game': 0.0,
            'fpl_selected_by_percent': 0.0,
            'fpl_now_cost': 0,
            'fpl_cost_change_event': 0,
            'fpl_cost_change_start': 0,
            'fpl_cost_change_event_fall': 0,
            'fpl_cost_change_start_fall': 0,
            'fpl_goals_scored': 0,
            'fpl_assists': 0,
            'fpl_clean_sheets': 0,
            'fpl_goals_conceded': 0,
            'fpl_own_goals': 0,
            'fpl_penalties_saved': 0,
            'fpl_penalties_missed': 0,
            'fpl_saves': 0,
            'fpl_yellow_cards': 0,
            'fpl_red_cards': 0,
            'fpl_bonus': 0,
            'fpl_bps': 0,
            'fpl_minutes': 0,
            'fpl_starts': 0,
            'fpl_expected_goals': 0.0,
            'fpl_expected_assists': 0.0,
            'fpl_expected_goals_conceded': 0.0,
            'fpl_expected_goal_involvements': 0.0,
            'fpl_ict_index': 0.0,
            'fpl_influence': 0.0,
            'fpl_creativity': 0.0,
            'fpl_threat': 0.0,
            'fpl_transfers_in': 0,
            'fpl_transfers_out': 0,
            'fpl_transfers_in_event': 0,
            'fpl_transfers_out_event': 0,
            'fpl_value_form': 0.0,
            'fpl_value_season': 0.0,
            'fpl_dreamteam_count': 0,
            'fpl_in_dreamteam': False,
        }
    
    def _get_empty_fantrax_fields(self) -> Dict[str, Any]:
        """Get empty Fantrax fields with default values."""
        return {
            'fantrax_player_id': '',
            'fantrax_name': '',
            'fantrax_short_name': '',
            'fantrax_fppg': 0.0,
            'fantrax_game_time': '',
            'fantrax_opponent': '',
            'fantrax_roster_position': '',
            'fantrax_injured': False,
            'fantrax_suspended': False,
            'fantrax_status': '',
            'fantrax_position': '',
            'fantrax_all_positions': '',
            'fantrax_team_name': '',
            'fantrax_team_short_name': '',
            # Manager and fantasy team fields
            'fantrax_manager_id': '',
            'fantrax_manager_name': '',
            'fantrax_fantasy_team_name': '',
        }
    
    def _get_manager_id_for_player(self, player: StandardizedPlayer) -> str:
        """
        Get manager ID for a player based on available data.
        
        For Fantrax: Returns actual manager who owns the player (1:1 relationship)
        For FPL: Returns aggregate placeholder (ownership tracked separately)
        
        Args:
            player: StandardizedPlayer object
            
        Returns:
            Master manager ID or placeholder
        """
        # Check if this player has Fantrax data with ownership info
        if player.fantrax_data and self.master_id_resolver:
            fantrax_manager_name = self._extract_fantrax_manager_name(player)
            if fantrax_manager_name:
                # Resolve Fantrax manager name to master ID
                master_manager_id = self.master_id_resolver.resolve_manager_id(fantrax_manager_name)
                if master_manager_id:
                    return master_manager_id
                else:
                    # Create temporary ID for unmapped Fantrax manager
                    return f"manager_fx_{fantrax_manager_name.replace(' ', '_').lower()}"
        
        # For FPL players or players without ownership data, use aggregate
        # FPL ownership will be tracked in separate fantasy team flat file
        return 'manager_aggregate_fpl'
    
    def _extract_fantrax_manager_name(self, player: StandardizedPlayer) -> Optional[str]:
        """
        Extract manager name from Fantrax player data.
        
        Args:
            player: StandardizedPlayer with Fantrax data
            
        Returns:
            Manager name if available, None otherwise
        """
        if not player.fantrax_data:
            return None
            
        # Check various possible fields for manager/team owner info
        raw_data = player.fantrax_data
        
        # Common Fantrax fields that might contain manager info
        manager_fields = [
            'manager_name', 'owner_name', 'team_manager', 
            'roster_manager', 'fantasy_manager'
        ]
        
        for field in manager_fields:
            if field in raw_data and raw_data[field]:
                return raw_data[field]
        
        return None
    
    def _get_team_id_for_player(self, player: StandardizedPlayer) -> str:
        """
        Get fantasy team ID for a player based on available data.
        
        For Fantrax: Returns actual fantasy team that owns the player
        For FPL: Returns aggregate placeholder (ownership tracked separately)
        
        Args:
            player: StandardizedPlayer object
            
        Returns:
            Master team ID or placeholder
        """
        # Check if this player has Fantrax data with team info
        if player.fantrax_data and self.master_id_resolver:
            fantrax_team_name = self._extract_fantrax_team_name(player)
            if fantrax_team_name:
                # Resolve Fantrax team name to master ID
                master_team_id = self.master_id_resolver.resolve_team_id(fantrax_team_name)
                if master_team_id:
                    return master_team_id
                else:
                    # Create temporary ID for unmapped Fantrax team
                    return f"team_fx_{fantrax_team_name.replace(' ', '_').lower()}"
        
        # For FPL players or players without team data, use aggregate
        return 'team_aggregate_fpl'
    
    def _extract_fantrax_team_name(self, player: StandardizedPlayer) -> Optional[str]:
        """
        Extract fantasy team name from Fantrax player data.
        
        Args:
            player: StandardizedPlayer with Fantrax data
            
        Returns:
            Fantasy team name if available, None otherwise
        """
        if not player.fantrax_data:
            return None
            
        # Check various possible fields for fantasy team info
        raw_data = player.fantrax_data
        
        # Common Fantrax fields that might contain fantasy team info
        team_fields = [
            'fantasy_team_name', 'roster_team_name', 'owner_team', 
            'team_name', 'fantasy_team'
        ]
        
        for field in team_fields:
            if field in raw_data and raw_data[field]:
                return raw_data[field]
        
        return None
    
    def _resolve_manager_ownership(self, player_master_id: str) -> List[str]:
        """
        Resolve which managers own this player by querying league data.
        
        Args:
            player_master_id: Master ID of the player
            
        Returns:
            List of master manager IDs who own this player
        """
        manager_ids = []
        
        try:
            # Get FPL player ID from master ID (reverse lookup)
            fpl_player_id = self._get_fpl_id_from_master_id(player_master_id)
            if not fpl_player_id:
                return manager_ids
            
            # Get league standings to get all managers
            if self.fpl_client:
                import asyncio
                import os
                
                fpl_league_id = os.getenv('FPL_LEAGUE_ID')
                if fpl_league_id:
                    # Use the existing FPL integration to get league data
                    from ..integrations.fpl import FPLIntegration
                    fpl_integration = FPLIntegration()
                    
                    # Get league standings
                    standings = asyncio.run(fpl_integration.pull_league_standings())
                    
                    # Check each manager's team for this player
                    for _, team in standings.iterrows():
                        entry_id = team['entry']
                        manager_name = team['player_name']
                        
                        # Get team picks
                        entry_data = asyncio.run(fpl_integration.pull_team_entry(entry_id))
                        picks = entry_data['picks']['picks']
                        
                        # Check if this player is in the picks
                        player_owned = any(pick['element'] == fpl_player_id for pick in picks)
                        
                        if player_owned and self.master_id_resolver:
                            # Resolve manager name to master ID
                            master_manager_id = self.master_id_resolver.resolve_manager_id(manager_name)
                            if master_manager_id:
                                manager_ids.append(master_manager_id)
                            else:
                                # Create a temporary master ID for unmapped managers
                                temp_manager_id = f"manager_fpl_{entry_id}"
                                manager_ids.append(temp_manager_id)
                                
        except Exception as e:
            logger.warning(f"Error resolving manager ownership for player {player_master_id}: {e}")
        
        return manager_ids
    
    def _get_fpl_id_from_master_id(self, master_player_id: str) -> Optional[int]:
        """
        Get FPL player ID from master player ID.
        
        Args:
            master_player_id: Master ID of the player
            
        Returns:
            FPL player ID if found, None otherwise
        """
        if not self.master_id_resolver:
            return None
            
        # Get player record from master ID resolver
        player_record = self.master_id_resolver.get_player_record(master_player_id)
        if player_record and hasattr(player_record, 'fpl_id'):
            return player_record.fpl_id
            
        return None
    
    def _load_historical_data(self) -> Optional[pd.DataFrame]:
        """Load historical data from CSV files or database."""
        # This would load historical data from various sources
        # For now, return None as placeholder
        logger.warning("Historical data loading not yet implemented")
        return None
    
    def _merge_data(
        self,
        fpl_players: List[StandardizedPlayer],
        fantrax_players: List[StandardizedPlayer],
        historical_data: Optional[pd.DataFrame]
    ) -> pd.DataFrame:
        """Merge data from all sources using the DataMerger."""
        return self.data_merger.merge_player_data(fpl_players, fantrax_players, historical_data)
    
    def _validate_data_quality(self, df: pd.DataFrame) -> 'ValidationResult':
        """Validate data quality before file generation."""
        validation_result = ValidationResult()
        
        # Check minimum record count
        if len(df) == 0:
            validation_result.passed = False
            validation_result.message = "No records generated"
            return validation_result
        
        # Check data quality score
        avg_quality_score = df['data_quality_score'].mean() if 'data_quality_score' in df.columns else 0.0
        if avg_quality_score < self.config.min_data_quality_score:
            validation_result.passed = False
            validation_result.message = f"Data quality score {avg_quality_score:.2f} below threshold {self.config.min_data_quality_score}"
            return validation_result
        
        # Check conflict count
        if self.data_merger.statistics.conflicts_detected > self.config.max_conflicts_allowed:
            validation_result.passed = False
            validation_result.message = f"Too many conflicts detected: {self.data_merger.statistics.conflicts_detected}"
            return validation_result
        
        # Schema validation
        schema_issues = self.schema.validate_data(df)
        if schema_issues:
            validation_result.warnings.extend(schema_issues)
            # Don't fail on schema warnings, just log them
        
        # Check for required fields
        required_fields = ['master_player_id', 'player_name', 'position']
        missing_required = [field for field in required_fields if field not in df.columns or df[field].isnull().all()]
        if missing_required:
            validation_result.passed = False
            validation_result.message = f"Missing required fields: {missing_required}"
            return validation_result
        
        validation_result.passed = True
        validation_result.message = f"Data quality validation passed ({len(df)} records, quality score: {avg_quality_score:.2f})"
        return validation_result
    
    def _generate_file(self, df: pd.DataFrame) -> Path:
        """Generate the flat file from merged DataFrame."""
        output_path = self._get_output_path()
        
        # Create backup if requested
        if self.config.create_backups and output_path.exists():
            self._create_backup(output_path)
        
        # Write the flat file
        df.to_csv(output_path, index=False, encoding='utf-8')
        
        logger.info(f"Flat file written to {output_path} ({len(df)} records)")
        return output_path
    
    def _post_process(self, df: pd.DataFrame, result: GenerationResult) -> None:
        """Perform post-processing tasks after file generation."""
        
        # Export quality report
        if self.config.export_quality_report:
            self._export_quality_report(df, result)
        
        # Export conflicts report
        if self.config.export_conflicts_report and self.data_merger.conflicts:
            conflicts_path = self.config.output_directory / "conflicts_report.csv"
            self.data_merger.export_conflicts_report(conflicts_path)
        
        # Export merge statistics
        self._export_merge_statistics(result)
        
        # Cleanup old backups
        if self.config.create_backups:
            self._cleanup_old_backups()
    
    def _get_output_path(self) -> Path:
        """Get the output file path."""
        return self.config.output_directory / self.config.output_filename
    
    def _create_backup(self, original_path: Path) -> None:
        """Create a backup of the existing file."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_name = f"{original_path.stem}_{timestamp}{original_path.suffix}"
        backup_path = self.config.backup_directory / backup_name
        
        # Copy the file
        import shutil
        shutil.copy2(original_path, backup_path)
        
        # Compress if requested
        if self.config.compress_backups:
            import gzip
            with open(backup_path, 'rb') as f_in:
                with gzip.open(f"{backup_path}.gz", 'wb') as f_out:
                    shutil.copyfileobj(f_in, f_out)
            backup_path.unlink()  # Remove uncompressed version
        
        logger.info(f"Backup created: {backup_path}")
    
    def _cleanup_old_backups(self) -> None:
        """Remove old backup files beyond the configured limit."""
        if not self.config.backup_directory.exists():
            return
        
        # Get all backup files
        pattern = f"{Path(self.config.output_filename).stem}_*"
        backup_files = list(self.config.backup_directory.glob(pattern))
        
        # Sort by modification time (newest first)
        backup_files.sort(key=lambda x: x.stat().st_mtime, reverse=True)
        
        # Remove excess files
        for old_file in backup_files[self.config.max_backup_files:]:
            old_file.unlink()
            logger.info(f"Removed old backup: {old_file}")
    
    def _export_quality_report(self, df: pd.DataFrame, result: GenerationResult) -> None:
        """Export detailed data quality report."""
        report_path = self.config.output_directory / "quality_report.json"
        
        # Calculate quality metrics
        quality_metrics = {
            'generation_timestamp': result.generation_time.isoformat(),
            'total_records': len(df),
            'data_quality_score': result.data_quality_score,
            'completeness_by_field': {},
            'conflicts_summary': {
                'total_conflicts': result.conflicts_detected,
                'resolved_conflicts': result.conflicts_resolved,
                'conflict_rate': result.conflicts_detected / max(result.records_generated, 1)
            },
            'platform_distribution': {
                'fpl_only': result.fpl_only_players,
                'fantrax_only': result.fantrax_only_players,
                'merged': result.merged_players
            }
        }
        
        # Calculate field completeness
        for col in df.columns:
            non_null_count = df[col].notna().sum()
            quality_metrics['completeness_by_field'][col] = {
                'non_null_count': int(non_null_count),
                'completeness_rate': float(non_null_count / len(df))
            }
        
        # Write report
        with open(report_path, 'w') as f:
            json.dump(quality_metrics, f, indent=2, default=str)
        
        logger.info(f"Quality report exported to {report_path}")
    
    def _export_merge_statistics(self, result: GenerationResult) -> None:
        """Export detailed merge statistics."""
        stats_path = self.config.output_directory / "merge_statistics.json"
        
        merge_report = self.data_merger.get_merge_report()
        merge_report['generation_result'] = {
            'success': result.success,
            'processing_duration_seconds': result.processing_duration.total_seconds() if result.processing_duration else None,
            'output_file': str(result.output_file) if result.output_file else None,
            'warnings': result.warnings
        }
        
        with open(stats_path, 'w') as f:
            json.dump(merge_report, f, indent=2, default=str)
        
        logger.info(f"Merge statistics exported to {stats_path}")
    
    def get_merge_report(self) -> Dict[str, Any]:
        """Get detailed merge report from the data merger."""
        if not hasattr(self.data_merger, 'statistics') or not self.data_merger.statistics:
            return {
                'merge_statistics': 'No merge statistics available',
                'conflicts': [],
                'quality_metrics': {}
            }
        
        stats = self.data_merger.statistics
        return {
            'merge_statistics': {
                'total_players': stats.total_players,
                'merged_players': stats.merged_players,
                'fpl_only_players': stats.fpl_only_players,
                'fantrax_only_players': stats.fantrax_only_players,
                'conflicts_detected': stats.conflicts_detected,
                'conflicts_resolved': stats.conflicts_resolved,
                'data_quality_score': stats.data_quality_score
            },
            'conflicts': getattr(stats, 'conflicts', []),
            'quality_metrics': getattr(stats, 'quality_metrics', {})
        }
    
    def get_generation_status(self) -> Dict[str, Any]:
        """Get current generation status and statistics."""
        return {
            'last_generation_time': self.last_generation_time.isoformat() if self.last_generation_time else None,
            'last_result': {
                'success': self.last_result.success if self.last_result else None,
                'records_generated': self.last_result.records_generated if self.last_result else 0,
                'data_quality_score': self.last_result.data_quality_score if self.last_result else 0.0,
                'processing_duration': str(self.last_result.processing_duration) if self.last_result and self.last_result.processing_duration else None
            } if self.last_result else None,
            'output_file_exists': self._get_output_path().exists(),
            'output_file_size': self._get_output_path().stat().st_size if self._get_output_path().exists() else 0,
            'schema_version': self.schema.version,
            'config': {
                'include_fpl': self.config.include_fpl,
                'include_fantrax': self.config.include_fantrax,
                'include_historical': self.config.include_historical,
                'output_directory': str(self.config.output_directory),
                'output_filename': self.config.output_filename
            }
        }
    
    def _get_fpl_managers_from_mapping(self) -> List[Dict[str, Any]]:
        """Load FPL managers from master manager mapping."""
        import pandas as pd
        
        try:
            mapping_df = pd.read_csv('data/aliases/master_manager_mapping.csv')
            fpl_managers = []
            
            for _, row in mapping_df.iterrows():
                if pd.notna(row.get('league_code')) and 'FPL_ENTRY:' in str(row['league_code']):
                    # Extract FPL entry ID from league_code like "FPL_TEAM:Shash;FPL_ENTRY:7549633"
                    league_code = str(row['league_code'])
                    if 'FPL_ENTRY:' in league_code:
                        try:
                            fpl_entry_id = league_code.split('FPL_ENTRY:')[1].split(';')[0].strip()
                            fpl_team_name = league_code.split('FPL_TEAM:')[1].split(';')[0].strip() if 'FPL_TEAM:' in league_code else ''
                            
                            fpl_managers.append({
                                'master_manager_id': row['master_manager_id'],
                                'canonical_name': row['canonical_name'],
                                'fpl_entry_id': int(fpl_entry_id),
                                'fpl_team_name': fpl_team_name
                            })
                        except (ValueError, IndexError) as e:
                            logger.warning(f"Could not parse FPL entry from league_code '{league_code}': {e}")
                            continue
            
            logger.info(f"Loaded {len(fpl_managers)} FPL managers from mapping")
            return fpl_managers
        except Exception as e:
            logger.error(f"Could not load FPL managers: {e}")
            return []

    def _get_all_fpl_manager_teams(self, gameweek: int = None) -> Dict[int, List[Dict]]:
        """Get FPL manager teams for your specific mini league only."""
        try:
            if gameweek is None:
                gameweek = self._get_current_gameweek()
            
            # Only get managers from your specific FPL mini league
            league_managers = self._get_fpl_league_managers()
            all_teams = {}
            
            if not league_managers:
                logger.warning("No FPL league managers found - using mapping fallback")
                league_managers = self._get_fpl_managers_from_mapping()
            
            logger.info(f"Loading FPL teams for {len(league_managers)} managers from mini league (GW {gameweek})")
            
            for manager in league_managers:
                entry_id = manager['fpl_entry_id']
                try:
                    # Use our FPL client to get manager team
                    team = self.fpl_client.get_manager_team_picks(entry_id, gameweek)
                    all_teams[entry_id] = team.get('picks', [])
                    logger.debug(f"Loaded team for {manager.get('canonical_name', 'Unknown')}: {len(all_teams[entry_id])} players")
                except Exception as e:
                    logger.warning(f"Could not get team for FPL entry {entry_id}: {e}")
                    all_teams[entry_id] = []
            
            return all_teams
        except Exception as e:
            logger.error(f"Error getting FPL manager teams: {e}")
            return {}

    def _get_fpl_league_managers(self) -> List[Dict[str, Any]]:
        """Get managers from your specific FPL mini league."""
        try:
            fpl_league_id = getattr(self.config, 'fpl_league_id', None)
            if not fpl_league_id:
                logger.warning("No FPL league ID configured")
                return []
            
            logger.info(f"Getting managers from FPL league {fpl_league_id}")
            
            # Get league standings to get all manager entry IDs
            league_data = self.fpl_client.get_league_standings(fpl_league_id)
            standings = league_data.get('standings', {}).get('results', [])
            
            if not standings:
                logger.warning(f"No standings found for FPL league {fpl_league_id}")
                return []
            
            # Get manager mapping to link entry IDs to our master IDs
            fpl_managers_mapping = self._get_fpl_managers_from_mapping()
            mapping_lookup = {m['fpl_entry_id']: m for m in fpl_managers_mapping}
            
            league_managers = []
            for standing in standings:
                entry_id = standing.get('entry')
                if entry_id and entry_id in mapping_lookup:
                    # This manager is in our league AND in our mapping
                    manager_info = mapping_lookup[entry_id].copy()
                    manager_info['league_rank'] = standing.get('rank')
                    manager_info['total_points'] = standing.get('total')
                    league_managers.append(manager_info)
                elif entry_id:
                    # This manager is in the league but not in our mapping
                    manager_name = f"{standing.get('player_name', 'Unknown')} {standing.get('entry_name', '')}"
                    logger.info(f"Found league manager not in mapping: {manager_name} (entry: {entry_id})")
                    
                    # Create basic info for unmapped manager
                    league_managers.append({
                        'fpl_entry_id': entry_id,
                        'canonical_name': manager_name.strip(),
                        'master_manager_id': f'unmapped_fpl_{entry_id}',
                        'fpl_team_name': standing.get('entry_name', ''),
                        'league_rank': standing.get('rank'),
                        'total_points': standing.get('total')
                    })
            
            logger.info(f"Found {len(league_managers)} managers in FPL league {fpl_league_id}")
            return league_managers
            
        except Exception as e:
            logger.error(f"Error getting FPL league managers: {e}")
            return []

    def _create_fantrax_ownership_record(self, player_row: pd.Series, gameweek: int) -> Dict[str, Any]:
        """Create a Fantrax ownership record for a player."""
        master_player_id = player_row.get('master_player_id')
        player_name = player_row.get('player_name')
        master_manager_id = player_row.get('master_manager_id')
        fantrax_manager_name = player_row.get('fantrax_manager_name')
        fantrax_manager_id = player_row.get('fantrax_manager_id')
        fantrax_team_name = player_row.get('fantrax_fantasy_team_name')
        
        return {
            'record_id': f"{master_manager_id}_{master_player_id}_gw{gameweek}",
            'gameweek': gameweek,
            'master_manager_id': master_manager_id,
            'manager_name': fantrax_manager_name,
            'master_player_id': master_player_id,
            'player_name': player_name,
            
            # FPL data (not applicable for Fantrax draft)
            'fpl_manager_id': None,
            'fpl_team_name': None,
            'fpl_owns_player': False,
            'fpl_is_captain': False,
            'fpl_is_vice_captain': False,
            'fpl_roster_position': None,
            'fpl_multiplier': 1,
            'fpl_purchase_price': None,
            'fpl_current_selling_price': None,
            
            # Fantrax data (actual ownership in draft league)
            'fantrax_manager_id': fantrax_manager_id,
            'fantrax_team_name': fantrax_team_name,
            'fantrax_owns_player': True,  # Player is owned in draft league
            'fantrax_roster_position': player_row.get('fantrax_roster_position', ''),
            'fantrax_draft_position': None,  # Would need draft data
            'fantrax_draft_round': None,    # Would need draft data
            'fantrax_acquisition_type': 'Draft',  # Default
            'fantrax_acquisition_date': None,  # Would need transaction data
            
            # Platform comparison - this manager only owns on Fantrax  
            'owned_on_both_platforms': False,  # This Fantrax manager doesn't own on FPL
            'platform_ownership_difference': 'fantrax_only',  # This is a Fantrax-only ownership record
            
            # League info
            'fpl_league_id': getattr(self.config, 'fpl_league_id', None),
            'fantrax_league_id': getattr(self.config, 'fantrax_league_id', None),
            
            # Points (would need gameweek-specific data)
            'player_gameweek_points_fpl': None,
            'player_gameweek_points_fantrax': None,
            'manager_gameweek_points_fpl': None,
            'manager_gameweek_points_fantrax': None,
            
            # Metadata
            'data_last_updated': pd.Timestamp.now(),
            'fpl_data_available': player_row.get('fpl_data_available', False),
            'fantrax_data_available': True,
            'schema_version': '1.0.0'
        }

    def _create_fpl_ownership_record(
        self, 
        player_row: pd.Series, 
        manager_info: Dict[str, Any], 
        player_pick: Dict[str, Any], 
        gameweek: int
    ) -> Dict[str, Any]:
        """Create an FPL ownership record for a manager-player combination."""
        master_player_id = player_row.get('master_player_id')
        player_name = player_row.get('player_name')
        
        return {
            'record_id': f"{manager_info['master_manager_id']}_{master_player_id}_gw{gameweek}",
            'gameweek': gameweek,
            'master_manager_id': manager_info['master_manager_id'],
            'manager_name': manager_info['canonical_name'],
            'master_player_id': master_player_id,
            'player_name': player_name,
            
            # FPL data (actual ownership)
            'fpl_manager_id': manager_info['fpl_entry_id'],
            'fpl_team_name': manager_info['fpl_team_name'],
            'fpl_owns_player': True,
            'fpl_is_captain': player_pick.get('is_captain', False),
            'fpl_is_vice_captain': player_pick.get('is_vice_captain', False),
            'fpl_roster_position': player_pick.get('position', None),
            'fpl_multiplier': player_pick.get('multiplier', 1),
            'fpl_purchase_price': player_pick.get('purchase_price', None),
            'fpl_current_selling_price': player_pick.get('selling_price', None),
            
            # Fantrax data (FPL managers don't own Fantrax players - separate leagues)
            'fantrax_manager_id': None,  # FPL manager doesn't have a Fantrax team
            'fantrax_team_name': None,   # FPL manager doesn't have a Fantrax team  
            'fantrax_owns_player': False,  # FPL managers don't own players on Fantrax
            'fantrax_roster_position': None,
            'fantrax_draft_position': None,
            'fantrax_draft_round': None,
            'fantrax_acquisition_type': None,
            'fantrax_acquisition_date': None,
            
            # Platform comparison - this manager only owns on FPL
            'owned_on_both_platforms': False,  # This FPL manager doesn't own on Fantrax
            'platform_ownership_difference': 'fpl_only',  # This is an FPL-only ownership record
            
            # League info
            'fpl_league_id': getattr(self.config, 'fpl_league_id', None),
            'fantrax_league_id': getattr(self.config, 'fantrax_league_id', None),
            
            # Points (would need gameweek-specific data)
            'player_gameweek_points_fpl': None,
            'player_gameweek_points_fantrax': None,
            'manager_gameweek_points_fpl': None,
            'manager_gameweek_points_fantrax': None,
            
            # Metadata
            'data_last_updated': pd.Timestamp.now(),
            'fpl_data_available': True,
            'fantrax_data_available': player_row.get('fantrax_data_available', False),
            'schema_version': '1.0.0'
        }


    def _generate_temporal_files(self, player_df: pd.DataFrame, ownership_file_path: str) -> Dict[str, str]:
        """
        Generate temporal historical files with gameweek tracking.
        Integrates the temporal tracking directly into the pipeline.
        
        Args:
            player_df: DataFrame with all player data from main pipeline
            ownership_file_path: Path to the ownership flat file
            
        Returns:
            Dict with paths to generated temporal files
        """
        import requests
        import pandas as pd
        from datetime import datetime
        from pathlib import Path
        
        logger.info("🕒 TEMPORAL TRACKING INTEGRATION")
        
        # 1. Get current gameweek from API
        try:
            response = requests.get('https://fantasy.premierleague.com/api/bootstrap-static/')
            response.raise_for_status()
            data = response.json()
            
            current_events = [e for e in data.get('events', []) if e.get('is_current')]
            if current_events:
                gameweek = current_events[0]['id']
                logger.info(f"📅 Current gameweek: {gameweek}")
            else:
                # Fallback to next gameweek if no current
                all_events = data.get('events', [])
                if all_events:
                    gameweek = next((e['id'] for e in all_events if not e.get('finished', False)), 1)
                else:
                    gameweek = 1
                logger.info(f"📅 Using fallback gameweek: {gameweek}")
        except Exception as e:
            logger.warning(f"Could not get gameweek from API: {e}")
            gameweek = 1
            
        # 2. Setup temporal directory
        temporal_dir = Path("data/temporal")
        temporal_dir.mkdir(parents=True, exist_ok=True)
        
        # 3. PLAYER DATA STREAM - Add temporal columns to player data
        logger.info("📊 Processing player data stream...")
        player_temporal = player_df.copy()
        
        # Add temporal columns
        player_temporal['gameweek'] = gameweek
        player_temporal['season_year'] = 2024
        player_temporal['data_snapshot_date'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        # Upsert into player history file
        player_history_path = temporal_dir / "player_data_history.csv"
        
        if player_history_path.exists():
            existing_player_df = pd.read_csv(player_history_path)
            # Remove existing records for this gameweek (upsert logic)
            existing_player_df = existing_player_df[existing_player_df['gameweek'] != gameweek]
            # Append new data
            combined_player_df = pd.concat([existing_player_df, player_temporal], ignore_index=True)
        else:
            combined_player_df = player_temporal
            
        combined_player_df.to_csv(player_history_path, index=False)
        logger.info(f"📊 Updated player_data_history.csv: {len(player_temporal)} records for GW {gameweek}")
        
        # 4. OWNERSHIP DATA STREAM - Process ownership file
        logger.info("👥 Processing ownership data stream...")
        try:
            ownership_df = pd.read_csv(ownership_file_path)
            
            # Add temporal columns 
            ownership_df['gameweek'] = gameweek
            ownership_df['season_year'] = 2024
            ownership_df['data_snapshot_date'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            
            # Upsert into ownership history file
            ownership_history_path = temporal_dir / "ownership_history.csv"
            
            if ownership_history_path.exists():
                existing_ownership_df = pd.read_csv(ownership_history_path)
                # Remove existing records for this gameweek
                existing_ownership_df = existing_ownership_df[existing_ownership_df['gameweek'] != gameweek]
                # Append new data
                combined_ownership_df = pd.concat([existing_ownership_df, ownership_df], ignore_index=True)
            else:
                combined_ownership_df = ownership_df
                
            combined_ownership_df.to_csv(ownership_history_path, index=False)
            logger.info(f"👥 Updated ownership_history.csv: {len(ownership_df)} records for GW {gameweek}")
            
        except Exception as e:
            logger.error(f"Could not process ownership data: {e}")
            ownership_history_path = None
        
        # 5. STANDINGS DATA STREAM - Get fresh standings from APIs
        logger.info("🏆 Processing standings data stream...")
        standings_data = []
        
        # 5a. FPL Standings
        try:
            if hasattr(self.config, 'fpl_league_id') and self.config.fpl_league_id:
                fpl_standings = self.fpl_client.get_league_standings(self.config.fpl_league_id)
                
                for standing in fpl_standings:
                    standings_data.append({
                        'platform': 'fpl',
                        'league_id': self.config.fpl_league_id,
                        'manager_name': standing['player_name'],
                        'team_name': standing['entry_name'],
                        'entry_id': f"fpl_{standing['entry']}",
                        'rank': standing['rank'],
                        'total_points': standing['total'],
                        'gameweek_points': standing.get('event_total', 0),
                        'gameweek': gameweek,
                        'season_year': 2024,
                        'data_snapshot_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    })
                    
                logger.info(f"🏆 FPL standings: {len(fpl_standings)} managers")
            else:
                logger.warning("No FPL league ID configured for standings")
        except Exception as e:
            logger.error(f"Error fetching FPL standings: {e}")
        
        # 5b. Fantrax Standings
        try:
            if hasattr(self.config, 'fantrax_league_id') and self.config.fantrax_league_id:
                # Use direct fantraxapi to get real standings
                from fantraxapi import FantraxAPI
                import pickle
                
                raw_api = FantraxAPI(league_id=self.config.fantrax_league_id)
                
                # Load cookies
                cookie_file = Path("data/fantrax_cookies.pkl")
                if cookie_file.exists():
                    with open(cookie_file, "rb") as f:
                        cookies = pickle.load(f)
                    
                    if cookies:
                        for cookie in cookies:
                            raw_api._session.cookies.set(
                                name=cookie["name"],
                                value=cookie["value"],
                                domain=cookie.get("domain"),
                                path=cookie.get("path", "/")
                            )
                
                real_standings = raw_api.standings()
                
                if hasattr(real_standings, 'ranks') and real_standings.ranks:
                    # Load manager mapping  
                    manager_mapping = {}
                    try:
                        mapping_df = pd.read_csv("data/aliases/master_manager_mapping.csv")
                        for _, row in mapping_df.iterrows():
                            if pd.notna(row['fantrax_team_name']) and row['fantrax_team_name']:
                                manager_mapping[row['fantrax_team_name']] = row['canonical_name']
                    except Exception as e:
                        logger.warning(f"Could not load manager mapping: {e}")

                    for rank, record in real_standings.ranks.items():
                        team_name = record.team.name if hasattr(record, 'team') else ''
                        team_id = record.team.team_id if hasattr(record, 'team') else ''
                        manager_name = manager_mapping.get(team_name, '')
                        
                        standings_data.append({
                            'platform': 'fantrax',
                            'league_id': self.config.fantrax_league_id,
                            'manager_name': manager_name,
                            'team_name': team_name,
                            'entry_id': f"fantrax_{team_id}",
                            'rank': rank,
                            'total_points': getattr(record, 'points', 0),
                            'wins': getattr(record, 'win', 0),
                            'losses': getattr(record, 'loss', 0), 
                            'ties': getattr(record, 'tie', 0) if getattr(record, 'tie', None) is not None else 0,
                            'points_for': getattr(record, 'points_for', 0),
                            'points_against': getattr(record, 'points_against', 0),
                            'points_differential': getattr(record, 'points_for', 0) - getattr(record, 'points_against', 0),
                            'games_played': getattr(record, 'win', 0) + getattr(record, 'loss', 0) + (getattr(record, 'tie', 0) if getattr(record, 'tie', None) is not None else 0),
                            'gameweek': gameweek,
                            'season_year': 2024,
                            'data_snapshot_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                        })
                        
                    logger.info(f"🏆 Fantrax standings: {len(real_standings.ranks)} teams")
                else:
                    logger.warning("No Fantrax standings data found")
            else:
                logger.warning("No Fantrax league ID configured for standings")
        except Exception as e:
            logger.error(f"Error fetching Fantrax standings: {e}")
        
        # Save standings data
        if standings_data:
            standings_df = pd.DataFrame(standings_data)
            standings_history_path = temporal_dir / "standings_history.csv"
            
            if standings_history_path.exists():
                existing_standings_df = pd.read_csv(standings_history_path)
                # Remove existing records for this gameweek
                existing_standings_df = existing_standings_df[existing_standings_df['gameweek'] != gameweek]
                # Append new data
                combined_standings_df = pd.concat([existing_standings_df, standings_df], ignore_index=True)
            else:
                combined_standings_df = standings_df
                
            combined_standings_df.to_csv(standings_history_path, index=False)
            logger.info(f"🏆 Updated standings_history.csv: {len(standings_df)} records for GW {gameweek}")
        else:
            standings_history_path = None
        
        # Return paths to generated files
        temporal_files = {
            'player_data_history': str(player_history_path),
            'ownership_history': str(ownership_history_path) if ownership_history_path else None,
            'standings_history': str(standings_history_path) if standings_history_path else None
        }
        
        logger.info(f"🎉 TEMPORAL INTEGRATION SUCCESS: {len([p for p in temporal_files.values() if p])} files updated for GW {gameweek}")
        
        return temporal_files


@dataclass
class ValidationResult:
    """Result of data quality validation."""
    passed: bool = False
    message: str = ""
    warnings: List[str] = field(default_factory=list)


if __name__ == "__main__":
    # Example usage
    config = GenerationConfig(
        output_directory=Path("data/processed"),
        include_fpl=True,
        include_fantrax=True,
        create_backups=True
    )
    
    generator = FlatFileGenerator(config)
    result = generator.generate_flat_file(RefreshMode.FULL)
    
    if result.success:
        print(f"Flat file generated successfully: {result.output_file}")
        print(f"Records: {result.records_generated}, Quality: {result.data_quality_score:.2f}")
    else:
        print(f"Generation failed: {result.error_message}")