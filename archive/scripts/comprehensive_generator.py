"""
Comprehensive Master File Generator

Generates the two comprehensive master files:
1. player_manager_gameweek.csv - All player data across platforms
2. manager_gameweek_standings.csv - Manager performance and matchups

Integrates data from all documented sources:
- 6 Fantrax endpoints (getPlayerStats, getStandings, getTeamRosterInfo, 
  getDraftResults, getTransactionDetailsHistory, getLiveScoringStats)
- FPL API endpoints (player data, manager rosters, league standings)
- Master ID resolution for unified entities
"""

import pandas as pd
import numpy as np
from datetime import datetime, date
from typing import Dict, List, Optional, Set, Tuple, Any
import logging
import json

from fantrax_pipeline.data_objects.comprehensive_schema import (
    PlayerManagerGameweekSchema, 
    ManagerGameweekStandingsSchema,
    get_player_manager_gameweek_columns,
    get_manager_gameweek_standings_columns
)
from fantrax_pipeline.integrations.fantrax import FantraxIntegration
from fantrax_pipeline.integrations.fpl import FPLIntegration
from fantrax_pipeline.master_id.resolver import MasterIDResolver

logger = logging.getLogger(__name__)


class ComprehensiveFileGenerator:
    """
    Generates comprehensive master files by integrating all data sources
    """
    
    def __init__(self, config):
        self.config = config
        self.fantrax = FantraxIntegration(config)
        self.fpl = FPLIntegration(config)
        self.id_resolver = MasterIDResolver()
        
        # Cache for processed data
        self._fantrax_cache = {}
        self._fpl_cache = {}
        
    def generate_comprehensive_files(self, gameweek: int, output_dir: str = "data/comprehensive") -> Dict[str, str]:
        """
        Generate both comprehensive master files for a specific gameweek
        
        Args:
            gameweek: Current gameweek to process
            output_dir: Directory to save files
            
        Returns:
            Dictionary with file paths of generated files
        """
        logger.info(f"🚀 Starting comprehensive file generation for GW{gameweek}")
        
        # Step 1: Pull all raw data from sources
        raw_data = self._pull_all_raw_data(gameweek)
        
        # Step 2: Generate master player-manager-gameweek file  
        master_file_path = self._generate_player_manager_gameweek_file(
            raw_data, gameweek, output_dir
        )
        
        # Step 3: Generate manager standings file
        standings_file_path = self._generate_manager_standings_file(
            raw_data, gameweek, output_dir
        )
        
        logger.info(f"✅ Comprehensive file generation complete!")
        
        return {
            "player_manager_gameweek": master_file_path,
            "manager_gameweek_standings": standings_file_path
        }
    
    def _pull_all_raw_data(self, gameweek: int) -> Dict[str, Any]:
        """Pull data from all documented sources"""
        
        logger.info(f"📥 Pulling raw data from all sources...")
        
        raw_data = {
            "gameweek": gameweek,
            "date_processed": datetime.now(),
            "fantrax": {},
            "fpl": {}
        }
        
        # === FANTRAX DATA (6 endpoints) ===
        try:
            logger.info("📊 Pulling Fantrax data from 6 comprehensive endpoints...")
            
            # 1. Player performance (YTD + GW cuts)
            raw_data["fantrax"]["players_ytd"] = self.fantrax.pull_comprehensive_players(cut="YTD")
            raw_data["fantrax"]["players_gw"] = self.fantrax.pull_comprehensive_players(
                cut="GW", period=gameweek, point_in_time=True
            )
            
            # 2. Team standings
            raw_data["fantrax"]["standings"] = self.fantrax.pull_comprehensive_standings()
            
            # 3. Team rosters
            raw_data["fantrax"]["rosters"] = self.fantrax.pull_comprehensive_rosters()
            
            # 4. Draft history (one-time)
            raw_data["fantrax"]["draft"] = self.fantrax.pull_comprehensive_draft_results()
            
            # 5. Transaction history
            raw_data["fantrax"]["transactions"] = self.fantrax.pull_comprehensive_transactions()
            
            # 6. Matchups & live scoring (with mobileMatchupView=true)
            raw_data["fantrax"]["matchups"] = self.fantrax.pull_comprehensive_live_scoring(
                period=gameweek, include_matchups=True
            )
            
            logger.info("✅ Fantrax data collection complete")
            
        except Exception as e:
            logger.error(f"❌ Error pulling Fantrax data: {str(e)}")
            raise
        
        # === FPL DATA ===
        try:
            logger.info("📊 Pulling FPL data...")
            
            # Player performance data
            raw_data["fpl"]["players"] = self.fpl.pull_player_data()
            
            # Manager rosters and performance  
            raw_data["fpl"]["manager_rosters"] = self.fpl.pull_manager_rosters(gameweek)
            raw_data["fpl"]["league_standings"] = self.fpl.pull_league_standings()
            
            # Historical rosters for transfer derivation
            if gameweek > 1:
                raw_data["fpl"]["previous_rosters"] = self.fpl.pull_manager_rosters(gameweek - 1)
            else:
                raw_data["fpl"]["previous_rosters"] = None
                
            logger.info("✅ FPL data collection complete")
            
        except Exception as e:
            logger.error(f"❌ Error pulling FPL data: {str(e)}")
            raise
        
        return raw_data
    
    def _generate_player_manager_gameweek_file(self, raw_data: Dict, gameweek: int, output_dir: str) -> str:
        """Generate the comprehensive player-manager-gameweek master file"""
        
        logger.info(f"🔨 Building player_manager_gameweek.csv for GW{gameweek}...")
        
        # Get all unique players and managers
        all_players = self._get_universal_player_set(raw_data)
        all_managers = self._get_universal_manager_set(raw_data)
        
        logger.info(f"📊 Processing {len(all_players)} players × {len(all_managers)} managers = {len(all_players) * len(all_managers)} rows")
        
        # Create base rows (every player × every manager × this gameweek)
        master_rows = []
        
        for player_id in all_players:
            for manager_id in all_managers:
                base_row = self._create_base_player_manager_row(
                    player_id, manager_id, gameweek, raw_data
                )
                master_rows.append(base_row)
        
        # Convert to DataFrame  
        df = pd.DataFrame(master_rows, columns=get_player_manager_gameweek_columns())
        
        # Save to file
        import os
        os.makedirs(output_dir, exist_ok=True)
        file_path = os.path.join(output_dir, f"player_manager_gameweek_gw{gameweek}.csv")
        df.to_csv(file_path, index=False)
        
        logger.info(f"✅ Generated {file_path} with {len(df)} rows and {len(df.columns)} columns")
        
        return file_path
    
    def _generate_manager_standings_file(self, raw_data: Dict, gameweek: int, output_dir: str) -> str:
        """Generate the manager performance and standings file"""
        
        logger.info(f"🔨 Building manager_gameweek_standings.csv for GW{gameweek}...")
        
        all_managers = self._get_universal_manager_set(raw_data)
        
        # Create manager performance rows
        manager_rows = []
        
        for manager_id in all_managers:
            manager_row = self._create_manager_performance_row(
                manager_id, gameweek, raw_data
            )
            manager_rows.append(manager_row)
        
        # Convert to DataFrame
        df = pd.DataFrame(manager_rows, columns=get_manager_gameweek_standings_columns())
        
        # Save to file
        import os
        os.makedirs(output_dir, exist_ok=True)
        file_path = os.path.join(output_dir, f"manager_gameweek_standings_gw{gameweek}.csv")
        df.to_csv(file_path, index=False)
        
        logger.info(f"✅ Generated {file_path} with {len(df)} rows and {len(df.columns)} columns")
        
        return file_path
    
    def _get_universal_player_set(self, raw_data: Dict) -> Set[str]:
        """Get all unique players across both platforms"""
        
        players = set()
        
        # From Fantrax players endpoint
        if "players_ytd" in raw_data["fantrax"]:
            fx_players_df = raw_data["fantrax"]["players_ytd"]
            if "master_player_id" in fx_players_df.columns:
                players.update(fx_players_df["master_player_id"].dropna().unique())
        
        # From FPL players
        if "players" in raw_data["fpl"]:
            fpl_players_df = raw_data["fpl"]["players"]
            if "master_player_id" in fpl_players_df.columns:
                players.update(fpl_players_df["master_player_id"].dropna().unique())
        
        # TODO: Add master ID resolution for any missing player mappings
        
        logger.info(f"📊 Universal player set: {len(players)} unique players")
        return players
    
    def _get_universal_manager_set(self, raw_data: Dict) -> Set[str]:
        """Get all unique managers across both platforms"""
        
        managers = set()
        
        # From Fantrax standings
        if "standings" in raw_data["fantrax"]:
            fx_standings_df = raw_data["fantrax"]["standings"]
            if "master_manager_id" in fx_standings_df.columns:
                managers.update(fx_standings_df["master_manager_id"].dropna().unique())
        
        # From FPL league standings
        if "league_standings" in raw_data["fpl"]:
            fpl_standings_df = raw_data["fpl"]["league_standings"]
            if "master_manager_id" in fpl_standings_df.columns:
                managers.update(fpl_standings_df["master_manager_id"].dropna().unique())
        
        # TODO: Add master ID resolution for manager mappings
        
        logger.info(f"📊 Universal manager set: {len(managers)} unique managers")
        return managers
    
    def _create_base_player_manager_row(self, player_id: str, manager_id: str, 
                                       gameweek: int, raw_data: Dict) -> Dict[str, Any]:
        """Create a base row for a specific player-manager-gameweek combination"""
        
        # Initialize row with all null values
        row = {col: None for col in get_player_manager_gameweek_columns()}
        
        # === CORE IDENTIFIERS ===
        row.update({
            "master_player_id": player_id,
            "master_manager_id": manager_id,
            "gameweek": gameweek,
            "date_processed": raw_data["date_processed"]
        })
        
        # === DRAFT CONTEXT ===
        draft_info = self._get_draft_info(player_id, raw_data)
        row.update(draft_info)
        
        # === PLATFORM OWNERSHIP ===
        ownership_info = self._get_ownership_info(player_id, manager_id, raw_data)
        row.update(ownership_info)
        
        # === TRANSACTION FLAGS ===
        transaction_info = self._get_transaction_info(player_id, manager_id, gameweek, raw_data)
        row.update(transaction_info)
        
        # === PERFORMANCE DATA ===
        performance_info = self._get_performance_info(player_id, gameweek, raw_data)
        row.update(performance_info)
        
        # === META DATA ===
        meta_info = self._get_player_manager_meta(player_id, manager_id, raw_data)
        row.update(meta_info)
        
        return row
    
    def _create_manager_performance_row(self, manager_id: str, gameweek: int, 
                                       raw_data: Dict) -> Dict[str, Any]:
        """Create a manager performance row"""
        
        # Initialize row with all null values
        row = {col: None for col in get_manager_gameweek_standings_columns()}
        
        # === CORE IDENTIFIERS ===
        row.update({
            "master_manager_id": manager_id,
            "gameweek": gameweek,
            "date_processed": raw_data["date_processed"]
        })
        
        # === FPL MANAGER PERFORMANCE ===
        fpl_performance = self._get_fpl_manager_performance(manager_id, gameweek, raw_data)
        row.update(fpl_performance)
        
        # === FANTRAX MANAGER PERFORMANCE ===  
        fx_performance = self._get_fx_manager_performance(manager_id, gameweek, raw_data)
        row.update(fx_performance)
        
        # === MATCHUP DATA ===
        matchup_info = self._get_manager_matchup_info(manager_id, gameweek, raw_data)
        row.update(matchup_info)
        
        # === TRANSACTION ACTIVITY ===
        transaction_activity = self._get_manager_transaction_activity(manager_id, gameweek, raw_data)
        row.update(transaction_activity)
        
        # === META DATA ===
        manager_meta = self._get_manager_meta_info(manager_id, raw_data)
        row.update(manager_meta)
        
        return row
    
    # ========================================
    # Helper methods for data extraction
    # ========================================
    
    def _get_draft_info(self, player_id: str, raw_data: Dict) -> Dict[str, Any]:
        """Extract draft information for a player"""
        
        draft_info = {
            "draft_round": None,
            "draft_position": None, 
            "drafted_by_manager_id": None,
            "draft_timestamp": None
        }
        
        # TODO: Extract from raw_data["fantrax"]["draft"]
        # Look for player_id in draft data and extract round, position, manager, timestamp
        
        return draft_info
    
    def _get_ownership_info(self, player_id: str, manager_id: str, raw_data: Dict) -> Dict[str, Any]:
        """Extract ownership status across platforms"""
        
        ownership = {
            "fpl_owned_status": "not_owned",
            "fpl_roster_position": None,
            "fpl_is_captain": False,
            "fpl_is_vice_captain": False,
            "fx_owned_status": "not_owned", 
            "fx_roster_position": None,
            "fx_fantrax_team_name": None
        }
        
        # TODO: Extract from FPL manager rosters and Fantrax rosters
        # Check if this player is owned by this manager on each platform
        
        return ownership
    
    def _get_transaction_info(self, player_id: str, manager_id: str, gameweek: int, raw_data: Dict) -> Dict[str, Any]:
        """Extract transaction flags and details"""
        
        transactions = {
            "fpl_transferred_in_flag": False,
            "fpl_transferred_out_flag": False,
            "fx_picked_up_flag": False,
            "fx_dropped_flag": False,
            "fx_transaction_subtype": None,
            "fx_currency_used": None,
            "fx_bid_amount": None,
            "fx_transaction_timestamp": None
        }
        
        # TODO: 
        # 1. Derive FPL transfers by comparing current vs previous rosters
        # 2. Extract direct Fantrax transaction data for this player/manager/gameweek
        
        return transactions
    
    def _get_performance_info(self, player_id: str, gameweek: int, raw_data: Dict) -> Dict[str, Any]:
        """Extract all performance data (FPL + Fantrax, YTD + GW)"""
        
        performance = {}
        
        # Initialize all performance fields to None
        schema = PlayerManagerGameweekSchema.get_schema()
        for field in schema:
            if field.name.startswith(("fpl_", "fx_")) and "performance" not in field.name:
                if any(perf_indicator in field.name for perf_indicator in 
                       ["points", "goals", "assists", "shots", "passes", "tackles", "saves"]):
                    performance[field.name] = None
        
        # TODO: Extract actual performance data from raw_data
        # 1. FPL player performance (YTD + GW where available)
        # 2. Fantrax player performance (YTD + GW cuts)
        
        return performance
    
    def _get_player_manager_meta(self, player_id: str, manager_id: str, raw_data: Dict) -> Dict[str, Any]:
        """Extract player and manager metadata"""
        
        meta = {
            "canonical_player_name": None,
            "real_team_code": None,
            "position": None,
            "position_eligibility": None,
            "platform_availability": None,
            "injury_status": None,
            "news": None,
            "canonical_manager_name": None,
            "fpl_team_name": None,
            "fx_team_name": None
        }
        
        # TODO: Use master ID resolver to get canonical names
        # TODO: Extract player metadata from raw data
        
        return meta
    
    def _get_fpl_manager_performance(self, manager_id: str, gameweek: int, raw_data: Dict) -> Dict[str, Any]:
        """Extract FPL manager performance for the standings file"""
        
        performance = {
            "fpl_team_name": None,
            "fpl_overall_rank": None,
            "fpl_league_rank": None,
            "fpl_gameweek_points": None,
            "fpl_total_points": None,
            "fpl_gameweek_rank": None,
            "fpl_team_value": None,
            "fpl_bank": None,
            "fpl_transfers_made": None,
            "fpl_transfers_cost": None,
            "fpl_chips_used": None,
            "fpl_captain_points": None,
            "fpl_vice_captain_points": None,
            "fpl_bench_points": None,
            "fpl_lineup_efficiency": None
        }
        
        # TODO: Extract from FPL league standings and manager roster data
        
        return performance
    
    def _get_fx_manager_performance(self, manager_id: str, gameweek: int, raw_data: Dict) -> Dict[str, Any]:
        """Extract Fantrax manager performance"""
        
        performance = {
            "fx_team_name": None,
            "fx_canonical_team_name": None,
            "fx_wins": None,
            "fx_losses": None,
            "fx_ties": None,
            "fx_win_percentage": None,
            "fx_rank": None,
            "fx_points_for": None,
            "fx_points_against": None,
            "fx_points_difference": None,
            "fx_games_back": None,
            "fx_streak": None,
            "fx_gameweek_points": None,
            "fx_gameweek_rank": None
        }
        
        # TODO: Extract from Fantrax standings data
        
        return performance
    
    def _get_manager_matchup_info(self, manager_id: str, gameweek: int, raw_data: Dict) -> Dict[str, Any]:
        """Extract matchup information from live scoring data"""
        
        matchup = {
            "fx_opponent_manager_id": None,
            "fx_opponent_team_name": None,
            "fx_matchup_string": None,
            "fx_matchup_result": None,
            "fx_matchup_score_for": None,
            "fx_matchup_score_against": None,
            "fx_matchup_margin": None
        }
        
        # TODO: Parse matchup data from getLiveScoringStats with mobileMatchupView=true
        
        return matchup
    
    def _get_manager_transaction_activity(self, manager_id: str, gameweek: int, raw_data: Dict) -> Dict[str, Any]:
        """Extract transaction activity summary for manager"""
        
        activity = {
            "fpl_transfers_in_count": None,
            "fpl_transfers_out_count": None,
            "fx_pickups_count": None,
            "fx_drops_count": None,
            "fx_waiver_bids_count": None,
            "fx_waiver_spend_total": None,
            "fx_free_agent_pickups": None,
            "fpl_roster_changes": None,
            "fx_roster_changes": None,
            "fpl_lineup_changes": None,
            "fx_lineup_changes": None
        }
        
        # TODO: Aggregate transaction counts from detailed transaction data
        
        return activity
    
    def _get_manager_meta_info(self, manager_id: str, raw_data: Dict) -> Dict[str, Any]:
        """Extract manager metadata"""
        
        meta = {
            "canonical_manager_name": None,
            "platform_participation": None,
            "manager_active_flag": True
        }
        
        # TODO: Use master ID resolver and determine platform participation
        
        return meta


# Helper function for external usage
def generate_comprehensive_files_for_gameweek(gameweek: int, config, output_dir: str = "data/comprehensive") -> Dict[str, str]:
    """
    Convenience function to generate comprehensive files for a specific gameweek
    
    Args:
        gameweek: Gameweek to process
        config: Pipeline configuration  
        output_dir: Output directory
        
    Returns:
        Dictionary with paths of generated files
    """
    generator = ComprehensiveFileGenerator(config)
    return generator.generate_comprehensive_files(gameweek, output_dir)
