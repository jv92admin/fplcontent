"""
Comprehensive Master File Schema Definitions

Defines the schema for our two comprehensive master files:
1. player_manager_gameweek.csv - Player performance + ownership + transactions
2. manager_gameweek_standings.csv - Manager performance + matchups
"""

from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from enum import Enum


class DataType(Enum):
    """Data types for schema fields"""
    STRING = "string"
    INTEGER = "integer"
    FLOAT = "float"
    BOOLEAN = "boolean"
    JSON = "json"
    DATE = "date"
    DATETIME = "datetime"


@dataclass
class SchemaField:
    """Represents a single field in our schema"""
    name: str
    data_type: DataType
    description: str
    nullable: bool = True
    default_value: Any = None


class PlayerManagerGameweekSchema:
    """
    Schema for player_manager_gameweek.csv - The master file containing all player data
    
    Granularity: Every player × Every manager × Every gameweek
    Estimated size: ~500 players × 20 managers × 38 gameweeks = ~380K rows
    """
    
    @staticmethod
    def get_schema() -> List[SchemaField]:
        """Returns the complete schema for the master player-manager-gameweek file"""
        
        fields = []
        
        # === CORE IDENTIFIERS ===
        fields.extend([
            SchemaField("master_player_id", DataType.STRING, "Unified player ID across platforms", False),
            SchemaField("master_manager_id", DataType.STRING, "Unified manager ID across platforms", False), 
            SchemaField("gameweek", DataType.INTEGER, "Gameweek number (1-38)", False),
            SchemaField("date_processed", DataType.DATETIME, "When this gameweek data was captured", False),
        ])
        
        # === DRAFT CONTEXT ===
        fields.extend([
            SchemaField("draft_round", DataType.INTEGER, "Draft round (1-16)"),
            SchemaField("draft_position", DataType.INTEGER, "Overall draft pick (1-224)"),
            SchemaField("drafted_by_manager_id", DataType.STRING, "Manager who drafted this player"),
            SchemaField("draft_timestamp", DataType.DATETIME, "When player was drafted"),
        ])
        
        # === PLATFORM OWNERSHIP (SEPARATE COLUMNS) ===
        fields.extend([
            # FPL Ownership
            SchemaField("fpl_owned_status", DataType.STRING, "FPL ownership: owned, bench, not_owned, unavailable"),
            SchemaField("fpl_roster_position", DataType.STRING, "FPL position: starter, bench, null"),
            SchemaField("fpl_is_captain", DataType.BOOLEAN, "FPL captain flag for this manager"),
            SchemaField("fpl_is_vice_captain", DataType.BOOLEAN, "FPL vice-captain flag for this manager"),
            
            # Fantrax Ownership  
            SchemaField("fx_owned_status", DataType.STRING, "FX ownership: owned, bench, not_owned, free_agent, waiver"),
            SchemaField("fx_roster_position", DataType.STRING, "FX position: starter, bench, position eligibility"),
            SchemaField("fx_fantrax_team_name", DataType.STRING, "Which fantasy team owns this player"),
        ])
        
        # === TRANSACTION FLAGS & DETAILS ===
        fields.extend([
            # FPL Transactions (derived)
            SchemaField("fpl_transferred_in_flag", DataType.BOOLEAN, "Player acquired by this manager this GW"),
            SchemaField("fpl_transferred_out_flag", DataType.BOOLEAN, "Player sold by this manager this GW"),
            
            # Fantrax Transactions (direct)
            SchemaField("fx_picked_up_flag", DataType.BOOLEAN, "Player claimed by this manager this GW"),
            SchemaField("fx_dropped_flag", DataType.BOOLEAN, "Player dropped by this manager this GW"),
            SchemaField("fx_transaction_subtype", DataType.STRING, "FA (Free Agent) or WW (Waiver Wire)"),
            SchemaField("fx_currency_used", DataType.STRING, "FAAB or other currency type"),
            SchemaField("fx_bid_amount", DataType.FLOAT, "Actual bid amount for waiver claims"),
            SchemaField("fx_transaction_timestamp", DataType.DATETIME, "Exact transaction date/time"),
        ])
        
        # === FPL PERFORMANCE (YTD + GW) ===
        # Add comprehensive FPL performance fields
        fpl_fields = PlayerManagerGameweekSchema._get_fpl_performance_fields()
        fields.extend(fpl_fields)
        
        # === FANTRAX PERFORMANCE (YTD + GW) ===  
        # Add comprehensive Fantrax performance fields
        fx_fields = PlayerManagerGameweekSchema._get_fantrax_performance_fields()
        fields.extend(fx_fields)
        
        # === PLAYER META DATA ===
        fields.extend([
            SchemaField("canonical_player_name", DataType.STRING, "Resolved master player name"),
            SchemaField("real_team_code", DataType.STRING, "EPL team code (ARS, MCI, etc.)"),
            SchemaField("position", DataType.STRING, "Primary position (GK, DEF, MID, FWD)"),
            SchemaField("position_eligibility", DataType.JSON, "All eligible positions as JSON array"),
            SchemaField("platform_availability", DataType.STRING, "FPL_only, FX_only, or both"),
            SchemaField("injury_status", DataType.STRING, "Current injury status"),
            SchemaField("news", DataType.STRING, "Latest player news"),
        ])

        # === UPCOMING FIXTURE (FPL) ===
        fields.extend([
            SchemaField("fpl_next_event", DataType.INTEGER, "Next gameweek for player's real team"),
            SchemaField("fpl_next_kickoff_time", DataType.DATETIME, "Kickoff time of next real-life fixture"),
            SchemaField("fpl_next_opponent_team_name", DataType.STRING, "Next opponent team name"),
            SchemaField("fpl_next_opponent_is_home", DataType.BOOLEAN, "Home flag for next fixture"),
            SchemaField("fpl_next_opponent_difficulty", DataType.INTEGER, "Fixture difficulty (FPL)"),
        ])
        
        # === MANAGER META DATA ===
        fields.extend([
            SchemaField("canonical_manager_name", DataType.STRING, "Resolved master manager name"),
            SchemaField("fpl_team_name", DataType.STRING, "FPL team name (if applicable)"),
            SchemaField("fx_team_name", DataType.STRING, "Fantrax team name (if applicable)"),
        ])
        
        return fields
    
    @staticmethod
    def _get_fpl_performance_fields() -> List[SchemaField]:
        """FPL performance fields - based on actual API validation"""
        
        fields = []
        
        # === BOOTSTRAP DATA FIELDS (YTD + Current) ===
        # Core performance stats from bootstrap-static/elements
        bootstrap_stats = [
            ("total_points", "Season total fantasy points"),
            ("event_points", "Last gameweek points"),
            ("goals_scored", "Season total goals"),
            ("assists", "Season total assists"),
            ("clean_sheets", "Season total clean sheets"),
            ("minutes", "Season total minutes played"),
            ("yellow_cards", "Season total yellow cards"),
            ("red_cards", "Season total red cards"),
            ("saves", "Season total saves (GK only)"),
            ("goals_conceded", "Season total goals conceded"),
            ("own_goals", "Season total own goals"),
            ("penalties_saved", "Season total penalty saves"),
            ("penalties_missed", "Season total penalty misses"),
            ("bonus", "Season total bonus points"),
            ("bps", "Season total BPS"),
        ]
        
        for field_name, desc in bootstrap_stats:
            fields.append(SchemaField(f"fpl_{field_name}", DataType.FLOAT, f"FPL {desc}"))
        
        # ICT Components (current values from bootstrap)
        ict_stats = [
            ("influence", "Current influence score"),
            ("creativity", "Current creativity score"),
            ("threat", "Current threat score"),
            ("ict_index", "Current ICT index"),
        ]
        
        for field_name, desc in ict_stats:
            fields.append(SchemaField(f"fpl_{field_name}", DataType.FLOAT, f"FPL {desc}"))
        
        # Market data (current values from bootstrap)
        market_stats = [
            ("now_cost", "Current player value (in tenths)"),
            ("selected_by_percent", "Current ownership percentage"),
            ("transfers_in", "Season total transfers in"),
            ("transfers_out", "Season total transfers out"),
            ("transfers_in_event", "Last GW transfers in"),
            ("transfers_out_event", "Last GW transfers out"),
        ]
        
        for field_name, desc in market_stats:
            fields.append(SchemaField(f"fpl_{field_name}", DataType.FLOAT, f"FPL {desc}"))
        
        # === PLAYER GW HISTORY FIELDS (Per Gameweek) ===
        # These come from /element-summary/{id}/history endpoint
        gw_history_stats = [
            ("total_points_gw", "Fantasy points this GW"),
            ("minutes_gw", "Minutes played this GW"),
            ("goals_scored_gw", "Goals scored this GW"),
            ("assists_gw", "Assists this GW"),
            ("clean_sheets_gw", "Clean sheet this GW (0 or 1)"),
            ("goals_conceded_gw", "Goals conceded this GW"),
            ("own_goals_gw", "Own goals this GW"),
            ("penalties_saved_gw", "Penalties saved this GW"),
            ("penalties_missed_gw", "Penalties missed this GW"),
            ("yellow_cards_gw", "Yellow cards this GW"),
            ("red_cards_gw", "Red cards this GW"),
            ("saves_gw", "Saves this GW"),
            ("bonus_gw", "Bonus points this GW"),
            ("bps_gw", "BPS this GW"),
            ("influence_gw", "Influence this GW"),
            ("creativity_gw", "Creativity this GW"),
            ("threat_gw", "Threat this GW"),
            ("ict_index_gw", "ICT index this GW"),
            ("expected_goals_gw", "Expected goals (xG) this GW"),
            ("expected_assists_gw", "Expected assists (xA) this GW"),
            ("expected_goal_involvements_gw", "Expected goal involvements (xGI) this GW"),
            ("expected_goals_conceded_gw", "Expected goals conceded (xGC) this GW"),
            ("starts_gw", "Started this GW (0 or 1)"),
            ("transfers_in_gw", "Transfers in this GW"),
            ("transfers_out_gw", "Transfers out this GW"),
        ]
        
        for field_name, desc in gw_history_stats:
            fields.append(SchemaField(f"fpl_{field_name}", DataType.FLOAT, f"FPL {desc}"))
        
        # === MANAGER TEAM FIELDS (From /entry/{id}/event/{gw}/picks/) ===
        manager_team_fields = [
            ("captain_flag", "Captain selection flag"),
            ("vice_captain_flag", "Vice-captain selection flag"),
            ("multiplier", "Captain/TC multiplier"),
            ("position", "Position in team (1-15)"),
            ("is_starter", "Is in starting XI"),
            ("is_bench", "Is on bench"),
        ]
        
        for field_name, desc in manager_team_fields:
            fields.append(SchemaField(f"fpl_{field_name}", DataType.BOOLEAN, f"FPL {desc}"))
        
        return fields
    
    @staticmethod 
    def _get_fantrax_performance_fields() -> List[SchemaField]:
        """Fantrax performance fields - both YTD and gameweek versions"""
        
        fields = []
        
        # Core performance stats (ONLY fields that exist in Fantrax API)
        # Based on actual stat codes from getTeamRosterInfo endpoint
        core_stats = [
            ("points", "Fantasy points"),
            ("fpts", "Fantasy points per game"),
            ("games_played", "Games played"),
            ("goals", "Goals scored"),
            ("assists", "Assists"),
            ("shots_on_target", "Shots on target"),
            ("key_passes", "Key passes"),
            ("fouls_suffered", "Fouls suffered"),
            ("accurate_crosses", "Accurate crosses"),
            ("dispossessed", "Times dispossessed"),
            ("successful_dribbles", "Successful dribbles"),
            ("clearances", "Clearances"),
            ("penalties_conceded", "Penalties conceded"),
            ("penalty_kicks_drawn", "Penalty kicks drawn"),
            ("interceptions", "Interceptions"),
            ("own_goals", "Own goals"),
            ("cards_yellow", "Yellow cards"),
            ("cards_red", "Red cards"),
            ("cards_second_yellow", "Second yellow cards"),
            ("big_chances_missed", "Big chances missed"),
            ("aerials_won", "Aerial duels won"),
            ("blocked_shots", "Shots blocked"),
            ("goals_against_outfield", "Goals conceded while on field"),
            ("clean_sheets_outfield", "Clean sheets for outfielders"),
            ("tackles_won", "Tackles won"),
            ("penalty_misses", "Penalty misses"),
            ("saves", "Goalkeeper saves (GK only)"),
            ("clean_sheets", "Clean sheets (GK only)"),
            ("goals_against", "Goals against (GK only)"),
            ("penalty_saves", "Penalty saves (GK only)"),
            ("assists_blocked_shots", "Assists from blocked shots"),
            ("assists_free_kicks", "Assists from free kicks"),
            ("assists_handballs", "Assists from handballs"),
            ("assists_own_goals", "Assists from own goals"),
            ("assists_deflections", "Assists from deflections"),
            ("assists_rebounds", "Assists from rebounds"),
            ("assists_post_rebounds", "Assists from post rebounds"),
            ("rank", "Player ranking"),
        ]
        
        for stat_name, desc in core_stats:
            fields.extend([
                SchemaField(f"fx_{stat_name}_ytd", DataType.FLOAT, f"FX {desc} (YTD)"),
                SchemaField(f"fx_{stat_name}_gw", DataType.FLOAT, f"FX {desc} (this GW)"),
            ])
        
        return fields


class ManagerGameweekStandingsSchema:
    """
    Schema for manager_gameweek_standings.csv - Manager performance and matchups
    
    Granularity: Every manager × Every gameweek  
    Estimated size: ~20 managers × 38 gameweeks = ~760 rows
    """
    
    @staticmethod
    def get_schema() -> List[SchemaField]:
        """Returns the complete schema for manager performance file"""
        
        fields = []
        
        # === CORE IDENTIFIERS ===
        fields.extend([
            SchemaField("master_manager_id", DataType.STRING, "Unified manager ID", False),
            SchemaField("gameweek", DataType.INTEGER, "Gameweek number (1-38)", False),
            SchemaField("date_processed", DataType.DATETIME, "When this data was captured", False),
        ])
        
        # === FPL MANAGER PERFORMANCE ===
        # Based on actual API validation from /entry/{id}/history/ and league standings
        fields.extend([
            SchemaField("fpl_team_name", DataType.STRING, "FPL team name (entry_name)"),
            SchemaField("fpl_manager_name", DataType.STRING, "FPL manager name (player_name)"),
            SchemaField("fpl_entry_id", DataType.INTEGER, "FPL entry ID"),
            SchemaField("fpl_overall_rank", DataType.INTEGER, "Global FPL ranking"),
            SchemaField("fpl_league_rank", DataType.INTEGER, "Rank within mini-league"),
            SchemaField("fpl_gameweek_points", DataType.FLOAT, "Points scored this GW"),
            SchemaField("fpl_total_points", DataType.FLOAT, "Season points total"),
            SchemaField("fpl_gameweek_rank", DataType.INTEGER, "GW rank in mini-league"),
            SchemaField("fpl_team_value", DataType.FLOAT, "Squad value (in tenths)"),
            SchemaField("fpl_bank", DataType.FLOAT, "Money in bank (in tenths)"),
            SchemaField("fpl_transfers_made", DataType.INTEGER, "Number of transfers this GW"),
            SchemaField("fpl_transfers_cost", DataType.INTEGER, "Points deducted for transfers"),
            SchemaField("fpl_bench_points", DataType.FLOAT, "Points left on bench"),
            SchemaField("fpl_percentile_rank", DataType.FLOAT, "Percentile rank this GW"),
        ])
        
        # === FANTRAX MANAGER PERFORMANCE ===
        fields.extend([
            SchemaField("fx_team_name", DataType.STRING, "Fantrax team name"),
            SchemaField("fx_canonical_team_name", DataType.STRING, "Resolved canonical name"),
            SchemaField("fx_wins", DataType.INTEGER, "Total wins this season"),
            SchemaField("fx_losses", DataType.INTEGER, "Total losses this season"),
            SchemaField("fx_ties", DataType.INTEGER, "Total ties this season"),
            SchemaField("fx_win_percentage", DataType.FLOAT, "Win rate"),
            SchemaField("fx_rank", DataType.INTEGER, "Current league standing"),
            SchemaField("fx_points_for", DataType.FLOAT, "Total points scored this season"),
            SchemaField("fx_points_against", DataType.FLOAT, "Total points allowed"),
            SchemaField("fx_points_difference", DataType.FLOAT, "Point differential"),
            SchemaField("fx_games_back", DataType.FLOAT, "Games behind leader"),
            SchemaField("fx_streak", DataType.STRING, "Current win/loss streak"),
            SchemaField("fx_gameweek_points", DataType.FLOAT, "Points scored this GW"),
            SchemaField("fx_gameweek_rank", DataType.INTEGER, "GW rank"),
        ])
        
        # === FANTRAX MATCHUP DATA ===
        fields.extend([
            SchemaField("fx_opponent_manager_id", DataType.STRING, "Opponent this GW"),
            SchemaField("fx_opponent_team_name", DataType.STRING, "Opponent team name"),
            SchemaField("fx_matchup_string", DataType.STRING, "Raw teamId1_teamId2 format"),
            SchemaField("fx_matchup_result", DataType.STRING, "win, loss, tie, pending"),
            SchemaField("fx_matchup_score_for", DataType.FLOAT, "Points in this matchup"),
            SchemaField("fx_matchup_score_against", DataType.FLOAT, "Opponent points"),
            SchemaField("fx_matchup_margin", DataType.FLOAT, "Point margin"),
        ])
        
        # === TRANSACTION ACTIVITY ===
        fields.extend([
            SchemaField("fpl_transfers_in_count", DataType.INTEGER, "FPL players brought in"),
            SchemaField("fpl_transfers_out_count", DataType.INTEGER, "FPL players sold"),
            SchemaField("fx_pickups_count", DataType.INTEGER, "FX claims/pickups"),
            SchemaField("fx_drops_count", DataType.INTEGER, "FX drops"),
            SchemaField("fx_waiver_bids_count", DataType.INTEGER, "FX waiver bids placed"),
            SchemaField("fx_waiver_spend_total", DataType.FLOAT, "Total FAAB spent this GW"),
            SchemaField("fx_free_agent_pickups", DataType.INTEGER, "Free agent claims"),
        ])
        
        # === ROSTER MANAGEMENT ===
        fields.extend([
            SchemaField("fpl_roster_changes", DataType.INTEGER, "FPL roster moves this GW"),
            SchemaField("fx_roster_changes", DataType.INTEGER, "FX roster moves this GW"),
            SchemaField("fpl_lineup_changes", DataType.INTEGER, "FPL starter/bench changes"),
            SchemaField("fx_lineup_changes", DataType.INTEGER, "FX starter/bench changes"),
        ])
        
        # === MANAGER META DATA ===
        fields.extend([
            SchemaField("canonical_manager_name", DataType.STRING, "Resolved master name"),
            SchemaField("platform_participation", DataType.STRING, "FPL_only, FX_only, both"),
            SchemaField("manager_active_flag", DataType.BOOLEAN, "Actively managing this GW"),
        ])
        
        return fields


# Helper functions for schema access
def get_player_manager_gameweek_columns() -> List[str]:
    """Get all column names for the master file"""
    return [field.name for field in PlayerManagerGameweekSchema.get_schema()]

def get_manager_gameweek_standings_columns() -> List[str]:
    """Get all column names for the manager standings file"""
    return [field.name for field in ManagerGameweekStandingsSchema.get_schema()]

def get_all_schemas() -> Dict[str, List[SchemaField]]:
    """Get all schemas as a dictionary"""
    return {
        "player_manager_gameweek": PlayerManagerGameweekSchema.get_schema(),
        "manager_gameweek_standings": ManagerGameweekStandingsSchema.get_schema(),
    }
