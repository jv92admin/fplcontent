"""
Comprehensive Flat File Schema Definition

This module defines the complete schema for the unified flat file that combines
all variables from FPL and Fantrax APIs. The schema includes field mappings,
data types, validation rules, and column naming conventions.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Union
from enum import Enum
import pandas as pd
from datetime import datetime


class DataType(Enum):
    """Supported data types for flat file columns."""
    STRING = "string"
    INTEGER = "int64"
    FLOAT = "float64"
    BOOLEAN = "bool"
    DATETIME = "datetime64[ns]"
    CATEGORY = "category"


class SourcePlatform(Enum):
    """Data source platforms."""
    FPL = "fpl"
    FANTRAX = "fantrax"
    DERIVED = "derived"  # Calculated fields
    METADATA = "metadata"  # System fields


@dataclass
class FieldDefinition:
    """Definition of a single field in the flat file schema."""
    name: str
    data_type: DataType
    source_platform: SourcePlatform
    source_field: Optional[str] = None  # Original field name in source API
    description: str = ""
    nullable: bool = True
    default_value: Optional[Any] = None
    validation_rules: List[str] = field(default_factory=list)
    category_values: Optional[List[str]] = None  # For categorical fields


@dataclass
class FlatFileSchema:
    """Complete schema definition for the comprehensive flat file."""
    version: str = "1.0.0"
    fields: Dict[str, FieldDefinition] = field(default_factory=dict)
    
    def add_field(self, field_def: FieldDefinition) -> None:
        """Add a field definition to the schema."""
        self.fields[field_def.name] = field_def
    
    def get_pandas_dtypes(self) -> Dict[str, str]:
        """Get pandas dtype mapping for DataFrame creation."""
        return {name: field_def.data_type.value for name, field_def in self.fields.items()}
    
    def get_fields_by_source(self, source: SourcePlatform) -> Dict[str, FieldDefinition]:
        """Get all fields from a specific source platform."""
        return {name: field_def for name, field_def in self.fields.items() 
                if field_def.source_platform == source}
    
    def validate_data(self, data: pd.DataFrame) -> List[str]:
        """Validate data against the schema and return list of issues."""
        issues = []
        
        for col_name, field_def in self.fields.items():
            if col_name not in data.columns:
                if not field_def.nullable and field_def.default_value is None:
                    issues.append(f"Required field '{col_name}' is missing")
                continue
            
            # Check data type compatibility
            col_data = data[col_name]
            if field_def.data_type == DataType.INTEGER:
                if not pd.api.types.is_integer_dtype(col_data):
                    issues.append(f"Field '{col_name}' should be integer type")
            elif field_def.data_type == DataType.FLOAT:
                if not pd.api.types.is_numeric_dtype(col_data):
                    issues.append(f"Field '{col_name}' should be numeric type")
            elif field_def.data_type == DataType.BOOLEAN:
                if not pd.api.types.is_bool_dtype(col_data):
                    issues.append(f"Field '{col_name}' should be boolean type")
            
            # Check nullable constraint
            if not field_def.nullable and col_data.isnull().any():
                issues.append(f"Field '{col_name}' contains null values but is marked as non-nullable")
            
            # Check category values
            if field_def.category_values:
                invalid_values = set(col_data.dropna().unique()) - set(field_def.category_values)
                if invalid_values:
                    issues.append(f"Field '{col_name}' contains invalid values: {invalid_values}")
        
        return issues


def create_comprehensive_schema() -> FlatFileSchema:
    """Create the complete flat file schema with all discovered fields."""
    schema = FlatFileSchema()
    
    # Core Identity Fields
    schema.add_field(FieldDefinition(
        name="master_player_id",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.DERIVED,
        description="Unique master identifier for player across all platforms",
        nullable=False
    ))
    
    schema.add_field(FieldDefinition(
        name="master_manager_id", 
        data_type=DataType.STRING,
        source_platform=SourcePlatform.DERIVED,
        description="Unique master identifier for manager across all platforms",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="master_team_id",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.DERIVED,
        description="Unique master identifier for team across all platforms",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_player_id",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.FPL,
        source_field="id",
        description="FPL platform-specific player ID",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fantrax_player_id",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FANTRAX,
        source_field="fantrax_id",
        description="Fantrax platform-specific player ID",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_manager_id",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.FPL,
        source_field="manager_id",
        description="FPL manager/entry ID",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fantrax_manager_id",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FANTRAX,
        source_field="fantasy_team_id",
        description="Fantrax manager/team ID",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fantrax_manager_name",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FANTRAX,
        source_field="manager_name",
        description="Fantrax manager name",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fantrax_fantasy_team_name",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FANTRAX,
        source_field="fantasy_team_name",
        description="Fantrax fantasy team name",
        nullable=True
    ))
    
    # Player Name Fields
    schema.add_field(FieldDefinition(
        name="player_name",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.DERIVED,
        description="Primary player name (resolved from master mapping)",
        nullable=False
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_first_name",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FPL,
        source_field="first_name",
        description="Player first name from FPL",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_second_name",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FPL,
        source_field="second_name",
        description="Player second name from FPL",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_web_name",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FPL,
        source_field="web_name",
        description="Player web display name from FPL",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fantrax_name",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FANTRAX,
        source_field="name",
        description="Player name from Fantrax",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fantrax_short_name",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FANTRAX,
        source_field="short_name",
        description="Player short name from Fantrax",
        nullable=True
    ))
    
    # Position Fields
    schema.add_field(FieldDefinition(
        name="position",
        data_type=DataType.CATEGORY,
        source_platform=SourcePlatform.DERIVED,
        description="Standardized position (GK, DEF, MID, FWD)",
        nullable=False,
        category_values=["GK", "DEF", "MID", "FWD"]
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_element_type",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.FPL,
        source_field="element_type",
        description="FPL position type ID (1=GK, 2=DEF, 3=MID, 4=FWD)",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fantrax_position",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FANTRAX,
        source_field="position",
        description="Fantrax position designation",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fantrax_all_positions",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FANTRAX,
        source_field="all_positions",
        description="All eligible positions in Fantrax (JSON array as string)",
        nullable=True
    ))
    
    # Team Fields
    schema.add_field(FieldDefinition(
        name="real_team_name",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.DERIVED,
        description="Standardized real-world team name",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_team_id",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.FPL,
        source_field="team",
        description="FPL team ID",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_team_code",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.FPL,
        source_field="team_code",
        description="FPL team code",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fantrax_team_name",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FANTRAX,
        source_field="team_name",
        description="Team name from Fantrax",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fantrax_team_short_name",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FANTRAX,
        source_field="team_short_name",
        description="Team short name from Fantrax",
        nullable=True
    ))
    
    return schema


def add_fpl_performance_fields(schema: FlatFileSchema) -> None:
    """Add all FPL performance and statistical fields to the schema."""
    
    # Basic Performance
    fpl_performance_fields = [
        ("fpl_total_points", "total_points", "Total FPL points scored"),
        ("fpl_event_points", "event_points", "Points scored in current gameweek"),
        ("fpl_points_per_game", "points_per_game", "Average points per game"),
        ("fpl_form", "form", "Form rating (average points over last games)"),
        ("fpl_minutes", "minutes", "Total minutes played"),
        ("fpl_starts", "starts", "Number of starts"),
        ("fpl_goals_scored", "goals_scored", "Goals scored"),
        ("fpl_assists", "assists", "Assists provided"),
        ("fpl_clean_sheets", "clean_sheets", "Clean sheets achieved"),
        ("fpl_goals_conceded", "goals_conceded", "Goals conceded"),
        ("fpl_own_goals", "own_goals", "Own goals scored"),
        ("fpl_penalties_saved", "penalties_saved", "Penalties saved"),
        ("fpl_penalties_missed", "penalties_missed", "Penalties missed"),
        ("fpl_yellow_cards", "yellow_cards", "Yellow cards received"),
        ("fpl_red_cards", "red_cards", "Red cards received"),
        ("fpl_saves", "saves", "Saves made"),
        ("fpl_bonus", "bonus", "Bonus points earned"),
        ("fpl_bps", "bps", "Bonus points system score"),
    ]
    
    for field_name, source_field, description in fpl_performance_fields:
        data_type = DataType.FLOAT if "per_game" in field_name or field_name == "fpl_form" else DataType.INTEGER
        schema.add_field(FieldDefinition(
            name=field_name,
            data_type=data_type,
            source_platform=SourcePlatform.FPL,
            source_field=source_field,
            description=description,
            nullable=True,
            default_value=0
        ))
    
    # Per-90 Statistics
    fpl_per90_fields = [
        ("fpl_assists_per_90", "assists_per_90", "Assists per 90 minutes"),
        ("fpl_clean_sheets_per_90", "clean_sheets_per_90", "Clean sheets per 90 minutes"),
        ("fpl_goals_conceded_per_90", "goals_conceded_per_90", "Goals conceded per 90 minutes"),
        ("fpl_saves_per_90", "saves_per_90", "Saves per 90 minutes"),
        ("fpl_starts_per_90", "starts_per_90", "Starts per 90 minutes"),
    ]
    
    for field_name, source_field, description in fpl_per90_fields:
        schema.add_field(FieldDefinition(
            name=field_name,
            data_type=DataType.FLOAT,
            source_platform=SourcePlatform.FPL,
            source_field=source_field,
            description=description,
            nullable=True,
            default_value=0.0
        ))
    
    # Expected Statistics
    fpl_expected_fields = [
        ("fpl_expected_goals", "expected_goals", "Expected goals (xG)"),
        ("fpl_expected_assists", "expected_assists", "Expected assists (xA)"),
        ("fpl_expected_goal_involvements", "expected_goal_involvements", "Expected goal involvements (xGI)"),
        ("fpl_expected_goals_conceded", "expected_goals_conceded", "Expected goals conceded (xGC)"),
        ("fpl_expected_goals_per_90", "expected_goals_per_90", "Expected goals per 90 minutes"),
        ("fpl_expected_assists_per_90", "expected_assists_per_90", "Expected assists per 90 minutes"),
        ("fpl_expected_goal_involvements_per_90", "expected_goal_involvements_per_90", "Expected goal involvements per 90 minutes"),
        ("fpl_expected_goals_conceded_per_90", "expected_goals_conceded_per_90", "Expected goals conceded per 90 minutes"),
    ]
    
    for field_name, source_field, description in fpl_expected_fields:
        schema.add_field(FieldDefinition(
            name=field_name,
            data_type=DataType.FLOAT,
            source_platform=SourcePlatform.FPL,
            source_field=source_field,
            description=description,
            nullable=True,
            default_value=0.0
        ))


def add_fpl_financial_fields(schema: FlatFileSchema) -> None:
    """Add FPL financial and ownership fields to the schema."""
    
    fpl_financial_fields = [
        ("fpl_now_cost", "now_cost", DataType.INTEGER, "Current player cost in FPL"),
        ("fpl_cost_change_event", "cost_change_event", DataType.INTEGER, "Cost change in current gameweek"),
        ("fpl_cost_change_start", "cost_change_start", DataType.INTEGER, "Cost change since season start"),
        ("fpl_cost_change_event_fall", "cost_change_event_fall", DataType.INTEGER, "Cost fall in current gameweek"),
        ("fpl_cost_change_start_fall", "cost_change_start_fall", DataType.INTEGER, "Cost fall since season start"),
        ("fpl_selected_by_percent", "selected_by_percent", DataType.FLOAT, "Percentage of teams that own this player"),
        ("fpl_transfers_in", "transfers_in", DataType.INTEGER, "Total transfers in"),
        ("fpl_transfers_out", "transfers_out", DataType.INTEGER, "Total transfers out"),
        ("fpl_transfers_in_event", "transfers_in_event", DataType.INTEGER, "Transfers in during current gameweek"),
        ("fpl_transfers_out_event", "transfers_out_event", DataType.INTEGER, "Transfers out during current gameweek"),
        ("fpl_value_form", "value_form", DataType.FLOAT, "Value based on recent form"),
        ("fpl_value_season", "value_season", DataType.FLOAT, "Value based on season performance"),
    ]
    
    for field_name, source_field, data_type, description in fpl_financial_fields:
        schema.add_field(FieldDefinition(
            name=field_name,
            data_type=data_type,
            source_platform=SourcePlatform.FPL,
            source_field=source_field,
            description=description,
            nullable=True,
            default_value=0 if data_type == DataType.INTEGER else 0.0
        ))


def add_fpl_advanced_fields(schema: FlatFileSchema) -> None:
    """Add FPL advanced analytics and ranking fields to the schema."""
    
    # ICT Index Components
    ict_fields = [
        ("fpl_ict_index", "ict_index", "ICT Index (Influence, Creativity, Threat combined)"),
        ("fpl_influence", "influence", "Influence component of ICT"),
        ("fpl_creativity", "creativity", "Creativity component of ICT"),
        ("fpl_threat", "threat", "Threat component of ICT"),
    ]
    
    for field_name, source_field, description in ict_fields:
        schema.add_field(FieldDefinition(
            name=field_name,
            data_type=DataType.FLOAT,
            source_platform=SourcePlatform.FPL,
            source_field=source_field,
            description=description,
            nullable=True,
            default_value=0.0
        ))
    
    # Ranking Fields
    ranking_fields = [
        ("fpl_form_rank", "form_rank", "Form ranking among all players"),
        ("fpl_form_rank_type", "form_rank_type", "Form ranking within position"),
        ("fpl_points_per_game_rank", "points_per_game_rank", "Points per game ranking"),
        ("fpl_points_per_game_rank_type", "points_per_game_rank_type", "Points per game ranking within position"),
        ("fpl_selected_rank", "selected_rank", "Selection percentage ranking"),
        ("fpl_selected_rank_type", "selected_rank_type", "Selection percentage ranking within position"),
        ("fpl_now_cost_rank", "now_cost_rank", "Cost ranking"),
        ("fpl_now_cost_rank_type", "now_cost_rank_type", "Cost ranking within position"),
        ("fpl_ict_index_rank", "ict_index_rank", "ICT Index ranking"),
        ("fpl_ict_index_rank_type", "ict_index_rank_type", "ICT Index ranking within position"),
        ("fpl_influence_rank", "influence_rank", "Influence ranking"),
        ("fpl_influence_rank_type", "influence_rank_type", "Influence ranking within position"),
        ("fpl_creativity_rank", "creativity_rank", "Creativity ranking"),
        ("fpl_creativity_rank_type", "creativity_rank_type", "Creativity ranking within position"),
        ("fpl_threat_rank", "threat_rank", "Threat ranking"),
        ("fpl_threat_rank_type", "threat_rank_type", "Threat ranking within position"),
    ]
    
    for field_name, source_field, description in ranking_fields:
        schema.add_field(FieldDefinition(
            name=field_name,
            data_type=DataType.INTEGER,
            source_platform=SourcePlatform.FPL,
            source_field=source_field,
            description=description,
            nullable=True,
            default_value=0
        ))
    
    # Additional Performance Metrics
    additional_fields = [
        ("fpl_dreamteam_count", "dreamteam_count", DataType.INTEGER, "Number of times in dream team"),
        ("fpl_in_dreamteam", "in_dreamteam", DataType.BOOLEAN, "Currently in dream team"),
        ("fpl_recoveries", "recoveries", DataType.INTEGER, "Ball recoveries made"),
        ("fpl_tackles", "tackles", DataType.INTEGER, "Tackles made"),
        ("fpl_clearances_blocks_interceptions", "clearances_blocks_interceptions", DataType.INTEGER, "Defensive actions"),
    ]
    
    for field_name, source_field, data_type, description in additional_fields:
        default_val = 0 if data_type == DataType.INTEGER else False if data_type == DataType.BOOLEAN else None
        schema.add_field(FieldDefinition(
            name=field_name,
            data_type=data_type,
            source_platform=SourcePlatform.FPL,
            source_field=source_field,
            description=description,
            nullable=True,
            default_value=default_val
        ))


def add_fantrax_fields(schema: FlatFileSchema) -> None:
    """🚀 COMPREHENSIVE REBUILD: Add comprehensive Fantrax fields to the schema (50+ fields)."""
    
    # 🚀 COMPREHENSIVE PLAYER STATS (from getPlayerStats)
    fantrax_player_fields = [
        ("fantrax_rank_overall", "rankOv", DataType.INTEGER, "Overall rank among all players"),
        ("fantrax_status", "status", DataType.STRING, "Player status (team, injury status)"),
        ("fantrax_opponent", "opponent", DataType.STRING, "Next opponent with game time"),
        ("fantrax_fantasy_points", "fpts", DataType.FLOAT, "Total fantasy points"),
        ("fantrax_fppg", "fptsPerGame", DataType.FLOAT, "Fantasy points per game"),
        ("fantrax_roster_percentage", "Ros", DataType.STRING, "Percentage rostered across leagues"),
        ("fantrax_roster_change", "plus_per_minus", DataType.STRING, "Change in roster percentage"),
        
        # Legacy fields (maintain backwards compatibility)
        ("fantrax_game_time", "game_time", DataType.STRING, "Game time information"),
        ("fantrax_roster_position", "roster_position", DataType.STRING, "Current roster position"),
        ("fantrax_injured", "injured", DataType.BOOLEAN, "Injury status"),
        ("fantrax_suspended", "suspended", DataType.BOOLEAN, "Suspension status"),
    ]
    
    # 🚀 COMPREHENSIVE STANDINGS FIELDS (from getStandings)
    fantrax_standings_fields = [
        ("fantrax_team_wins", "win", DataType.INTEGER, "Team wins this season"),
        ("fantrax_team_losses", "loss", DataType.INTEGER, "Team losses this season"),
        ("fantrax_team_draws", "draw", DataType.INTEGER, "Team draws this season"),
        ("fantrax_team_points", "points", DataType.INTEGER, "League points (3 for win, 1 for draw)"),
        ("fantrax_win_percentage", "winpc", DataType.FLOAT, "Win percentage (0.0-1.0)"),
        ("fantrax_points_for", "pointsFor", DataType.FLOAT, "Total fantasy points scored"),
        ("fantrax_points_against", "pointsAgainst", DataType.FLOAT, "Total fantasy points allowed"),
        ("fantrax_current_streak", "streak", DataType.STRING, "Current win/loss streak"),
    ]
    
    # 🚀 COMPREHENSIVE ROSTER FIELDS (from getTeamRosterInfo)
    fantrax_roster_fields = [
        ("fantrax_roster_team_id", "team_id", DataType.STRING, "Fantrax team ID"),
        ("fantrax_roster_cut_type", "cut", DataType.STRING, "Data cut type (YTD/GW)"),
        ("fantrax_roster_period", "period", DataType.INTEGER, "Gameweek/period number"),
    ]
    
    # 🚀 COMPREHENSIVE TRANSACTION FIELDS (from getTransactionDetailsHistory)  
    fantrax_transaction_fields = [
        ("fantrax_last_transaction_team", "team", DataType.STRING, "Team involved in last transaction"),
        ("fantrax_last_transaction_bid", "bid", DataType.STRING, "Bid details of last transaction"),
        ("fantrax_last_transaction_date", "date", DataType.STRING, "Date of last transaction"),
        ("fantrax_last_transaction_week", "week", DataType.STRING, "Week of last transaction"),
    ]
    
    # 🚀 COMPREHENSIVE SCHEDULE FIELDS (from getSchedule)
    fantrax_schedule_fields = [
        ("fantrax_schedule_home_team", "home", DataType.STRING, "Home team in upcoming matchup"),
        ("fantrax_schedule_away_team", "away", DataType.STRING, "Away team in upcoming matchup"),
        ("fantrax_schedule_home_fpts", "home_fpts", DataType.FLOAT, "Home team fantasy points"),
        ("fantrax_schedule_away_fpts", "away_fpts", DataType.FLOAT, "Away team fantasy points"),
    ]
    
    # 🚀 COMPREHENSIVE LIVE SCORING FIELDS (from getLiveScoringStats)
    fantrax_live_fields = [
        ("fantrax_live_all_events_finished", "allEventsFinished", DataType.BOOLEAN, "Whether all games finished"),
        ("fantrax_live_display_period", "displayPeriod", DataType.STRING, "Current display period"),
        ("fantrax_live_matchup_status", "matchup_status", DataType.STRING, "Current matchup status"),
    ]
    
    # 🚀 COMPREHENSIVE DRAFT FIELDS (from getDraftResults - flattened)
    fantrax_draft_fields = [
        ("fantrax_draft_type", "draftType", DataType.STRING, "Type of draft conducted"),
        ("fantrax_draft_direction", "draftDirection", DataType.STRING, "Draft order direction"),
        ("fantrax_total_draft_picks", "totalPicks", DataType.INTEGER, "Total picks in draft"),
        ("fantrax_total_draft_teams", "totalTeams", DataType.INTEGER, "Total teams in draft"),
    ]
    
    # Combine all comprehensive field lists
    all_fantrax_fields = (
        fantrax_player_fields + 
        fantrax_standings_fields + 
        fantrax_roster_fields + 
        fantrax_transaction_fields + 
        fantrax_schedule_fields + 
        fantrax_live_fields + 
        fantrax_draft_fields
    )
    
    print(f"🚀 COMPREHENSIVE: Adding {len(all_fantrax_fields)} Fantrax fields to schema")
    
    # Add all comprehensive fields to schema
    for field_name, source_field, data_type, description in all_fantrax_fields:
        default_val = (
            0.0 if data_type == DataType.FLOAT else 
            0 if data_type == DataType.INTEGER else
            False if data_type == DataType.BOOLEAN else 
            None
        )
        
        schema.add_field(FieldDefinition(
            name=field_name,
            data_type=data_type,
            source_platform=SourcePlatform.FANTRAX,
            source_field=source_field,
            description=f"🚀 COMPREHENSIVE: {description}",
            nullable=True,
            default_value=default_val
        ))


def add_fantasy_team_fields(schema: FlatFileSchema) -> None:
    """Add fantasy team/manager ownership fields to the schema."""
    
    # FPL Fantasy Team Fields (multiple managers can own same player)
    fpl_fantasy_fields = [
        ("fpl_owned_by_manager_ids", DataType.STRING, "JSON array of master manager IDs who own this player in FPL"),
        ("fpl_ownership_percentage", DataType.FLOAT, "Percentage of FPL managers who own this player"),
        ("fpl_captain_percentage", DataType.FLOAT, "Percentage of FPL managers who captain this player"),
        ("fpl_vice_captain_percentage", DataType.FLOAT, "Percentage of FPL managers who vice-captain this player"),
        ("fpl_gameweek_points", DataType.INTEGER, "Points scored this gameweek in FPL"),
        ("fpl_transfers_in_gw", DataType.INTEGER, "Transfers in this gameweek"),
        ("fpl_transfers_out_gw", DataType.INTEGER, "Transfers out this gameweek"),
    ]
    
    for field_name, data_type, description in fpl_fantasy_fields:
        default_val = False if data_type == DataType.BOOLEAN else 0 if data_type == DataType.INTEGER else 0.0 if data_type == DataType.FLOAT else None
        schema.add_field(FieldDefinition(
            name=field_name,
            data_type=data_type,
            source_platform=SourcePlatform.FPL,
            description=description,
            nullable=True,
            default_value=default_val
        ))
    
    # Fantrax Fantasy Team Fields (draft league - one owner per player)
    fantrax_fantasy_fields = [
        ("fantrax_owned_by_manager_id", DataType.STRING, "Master manager ID who owns this player in Fantrax (draft league)"),
        ("fantrax_owned_by_team_name", DataType.STRING, "Fantrax fantasy team name that owns this player"),
        ("fantrax_roster_status", DataType.STRING, "Roster status (Starter, Bench, Reserve, IR, Waiver)"),
        ("fantrax_lineup_position", DataType.STRING, "Specific lineup position (GK, DEF1, MID2, FWD1, etc.)"),
        ("fantrax_week_points", DataType.FLOAT, "Points scored for Fantrax manager this week"),
        ("fantrax_season_points", DataType.FLOAT, "Total points scored for this Fantrax manager this season"),
        ("fantrax_draft_round", DataType.INTEGER, "Round this player was drafted"),
        ("fantrax_draft_pick", DataType.INTEGER, "Overall pick number in draft"),
        ("fantrax_acquisition_date", DataType.DATETIME, "When this player was acquired by current manager"),
        ("fantrax_acquisition_method", DataType.STRING, "How player was acquired (Draft, Waiver, Trade, etc.)"),
    ]
    
    for field_name, data_type, description in fantrax_fantasy_fields:
        default_val = False if data_type == DataType.BOOLEAN else 0 if data_type == DataType.INTEGER else 0.0 if data_type == DataType.FLOAT else None
        schema.add_field(FieldDefinition(
            name=field_name,
            data_type=data_type,
            source_platform=SourcePlatform.FANTRAX,
            description=description,
            nullable=True,
            default_value=default_val
        ))


def add_metadata_fields(schema: FlatFileSchema) -> None:
    """Add metadata and system fields to the schema."""
    
    metadata_fields = [
        ("data_last_updated", DataType.DATETIME, "Timestamp when data was last updated"),
        ("fpl_data_available", DataType.BOOLEAN, "Whether FPL data is available for this player"),
        ("fantrax_data_available", DataType.BOOLEAN, "Whether Fantrax data is available for this player"),
        ("master_id_confidence", DataType.FLOAT, "Confidence score for master ID resolution (0.0-1.0)"),
        ("data_quality_score", DataType.FLOAT, "Overall data quality score (0.0-1.0)"),
        ("schema_version", DataType.STRING, "Schema version used for this record"),
    ]
    
    for field_name, data_type, description in metadata_fields:
        default_val = datetime.now() if data_type == DataType.DATETIME else False if data_type == DataType.BOOLEAN else 1.0 if "confidence" in field_name or "quality" in field_name else "1.0.0" if field_name == "schema_version" else None
        schema.add_field(FieldDefinition(
            name=field_name,
            data_type=data_type,
            source_platform=SourcePlatform.METADATA,
            description=description,
            nullable=True,
            default_value=default_val
        ))


def add_metadata_fields(schema: FlatFileSchema) -> None:
    """Add metadata and system fields to the schema."""
    
    metadata_fields = [
        ("data_last_updated", DataType.DATETIME, "Timestamp when data was last updated"),
        ("fpl_data_available", DataType.BOOLEAN, "Whether FPL data is available for this player"),
        ("fantrax_data_available", DataType.BOOLEAN, "Whether Fantrax data is available for this player"),
        ("master_id_confidence", DataType.FLOAT, "Confidence score for master ID resolution (0.0-1.0)"),
        ("data_quality_score", DataType.FLOAT, "Overall data quality score (0.0-1.0)"),
        ("schema_version", DataType.STRING, "Schema version used for this record"),
    ]
    
    for field_name, data_type, description in metadata_fields:
        default_val = datetime.now() if data_type == DataType.DATETIME else False if data_type == DataType.BOOLEAN else 1.0 if "confidence" in field_name or "quality" in field_name else "1.0.0" if field_name == "schema_version" else None
        schema.add_field(FieldDefinition(
            name=field_name,
            data_type=data_type,
            source_platform=SourcePlatform.METADATA,
            description=description,
            nullable=True,
            default_value=default_val
        ))


def create_complete_flat_file_schema() -> FlatFileSchema:
    """Create the complete flat file schema with all fields from all sources."""
    schema = create_comprehensive_schema()
    
    # Add all field categories
    add_fpl_performance_fields(schema)
    add_fpl_financial_fields(schema)
    add_fpl_advanced_fields(schema)
    add_fantrax_fields(schema)
    add_metadata_fields(schema)
    
    return schema


# Column naming conventions
COLUMN_NAMING_CONVENTIONS = {
    "prefix_by_source": {
        "fpl": "fpl_",
        "fantrax": "fantrax_",
        "derived": "",  # No prefix for derived/master fields
        "metadata": ""  # No prefix for metadata fields
    },
    "naming_rules": [
        "Use snake_case for all column names",
        "Prefix platform-specific fields with source platform",
        "Use descriptive names that indicate the metric",
        "Avoid abbreviations except for well-known terms (fpl, id, etc.)",
        "Use consistent suffixes (_per_90, _rank, _type, etc.)",
        "Master ID fields have no prefix to indicate they are primary"
    ],
    "reserved_names": [
        "master_player_id",
        "master_manager_id", 
        "master_team_id",
        "player_name",
        "position",
        "real_team_name"
    ]
}


if __name__ == "__main__":
    # Example usage and validation
    schema = create_complete_flat_file_schema()
    print(f"Schema version: {schema.version}")
    print(f"Total fields: {len(schema.fields)}")
    
    # Print field summary by source
    for source in SourcePlatform:
        fields = schema.get_fields_by_source(source)
        print(f"{source.value.upper()}: {len(fields)} fields")
    
    # Print pandas dtypes
    dtypes = schema.get_pandas_dtypes()
    print(f"\nPandas dtypes defined for {len(dtypes)} columns")