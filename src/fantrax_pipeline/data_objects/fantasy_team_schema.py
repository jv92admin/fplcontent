"""
Fantasy Team/Manager Flat File Schema

Handles fantasy team ownership, captaincy, and roster data for analytics.
This captures the relationship between fantasy managers and players across platforms.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from enum import Enum
import pandas as pd
from datetime import datetime

from .flat_file_schema import DataType, SourcePlatform, FieldDefinition, FlatFileSchema


def create_fantasy_team_flat_file_schema() -> FlatFileSchema:
    """Create comprehensive fantasy team/manager flat file schema for ownership and captaincy data."""
    schema = FlatFileSchema(version="1.0.0")
    
    # Core Identity
    schema.add_field(FieldDefinition(
        name="record_id",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.DERIVED,
        description="Unique record identifier (manager_id + player_id + gameweek)",
        nullable=False
    ))
    
    schema.add_field(FieldDefinition(
        name="gameweek",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.DERIVED,
        description="Current gameweek/round",
        nullable=False
    ))
    
    # Manager Identity
    schema.add_field(FieldDefinition(
        name="master_manager_id",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.DERIVED,
        description="Master manager identifier linking FPL and Fantrax accounts",
        nullable=False
    ))
    
    schema.add_field(FieldDefinition(
        name="manager_name",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.DERIVED,
        description="Manager display name",
        nullable=True
    ))
    
    # Player Identity
    schema.add_field(FieldDefinition(
        name="master_player_id",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.DERIVED,
        description="Master player identifier",
        nullable=False
    ))
    
    schema.add_field(FieldDefinition(
        name="player_name",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.DERIVED,
        description="Player display name",
        nullable=True
    ))
    
    # FPL Fantasy Team Data
    schema.add_field(FieldDefinition(
        name="fpl_manager_id",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.FPL,
        description="FPL manager/team ID",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_team_name",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FPL,
        description="FPL fantasy team name",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_owns_player",
        data_type=DataType.BOOLEAN,
        source_platform=SourcePlatform.FPL,
        description="Whether FPL manager owns this player",
        nullable=True,
        default_value=False
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_is_captain",
        data_type=DataType.BOOLEAN,
        source_platform=SourcePlatform.FPL,
        description="Whether player is FPL captain for this manager",
        nullable=True,
        default_value=False
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_is_vice_captain",
        data_type=DataType.BOOLEAN,
        source_platform=SourcePlatform.FPL,
        description="Whether player is FPL vice captain for this manager",
        nullable=True,
        default_value=False
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_roster_position",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FPL,
        description="FPL roster position (starting_xi, bench_1, bench_2, bench_3)",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_multiplier",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.FPL,
        description="FPL points multiplier (1=normal, 2=captain, 3=triple_captain)",
        nullable=True,
        default_value=1
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_purchase_price",
        data_type=DataType.FLOAT,
        source_platform=SourcePlatform.FPL,
        description="Price paid when acquiring player in FPL",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_current_selling_price",
        data_type=DataType.FLOAT,
        source_platform=SourcePlatform.FPL,
        description="Current selling price in FPL",
        nullable=True
    ))
    
    # Fantrax Fantasy Team Data (Draft League)
    schema.add_field(FieldDefinition(
        name="fantrax_manager_id",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FANTRAX,
        description="Fantrax manager/team ID",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fantrax_team_name",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FANTRAX,
        description="Fantrax fantasy team name",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fantrax_owns_player",
        data_type=DataType.BOOLEAN,
        source_platform=SourcePlatform.FANTRAX,
        description="Whether Fantrax manager owns this player (draft league - unique ownership)",
        nullable=True,
        default_value=False
    ))
    
    schema.add_field(FieldDefinition(
        name="fantrax_roster_position",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FANTRAX,
        description="Fantrax roster position (starting, bench, ir, na)",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fantrax_draft_position",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.FANTRAX,
        description="Draft position when player was selected",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fantrax_draft_round",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.FANTRAX,
        description="Draft round when player was selected",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fantrax_acquisition_type",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FANTRAX,
        description="How player was acquired (draft, waiver, trade, free_agent)",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fantrax_acquisition_date",
        data_type=DataType.DATETIME,
        source_platform=SourcePlatform.FANTRAX,
        description="Date player was acquired",
        nullable=True
    ))
    
    # Cross-Platform Analytics Fields
    schema.add_field(FieldDefinition(
        name="owned_on_both_platforms",
        data_type=DataType.BOOLEAN,
        source_platform=SourcePlatform.DERIVED,
        description="Whether manager owns player on both FPL and Fantrax",
        nullable=True,
        default_value=False
    ))
    
    schema.add_field(FieldDefinition(
        name="platform_ownership_difference",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.DERIVED,
        description="Ownership difference analysis (fpl_only, fantrax_only, both, neither)",
        nullable=True
    ))
    
    # League Context
    schema.add_field(FieldDefinition(
        name="fpl_league_id",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.FPL,
        description="FPL league identifier",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fantrax_league_id",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FANTRAX,
        description="Fantrax league identifier",
        nullable=True
    ))
    
    # Performance Context (for analytics joins)
    schema.add_field(FieldDefinition(
        name="player_gameweek_points_fpl",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.FPL,
        description="Player's FPL points this gameweek",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="player_gameweek_points_fantrax",
        data_type=DataType.FLOAT,
        source_platform=SourcePlatform.FANTRAX,
        description="Player's Fantrax points this gameweek",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="manager_gameweek_points_fpl",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.FPL,
        description="Manager's total FPL points this gameweek",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="manager_gameweek_points_fantrax",
        data_type=DataType.FLOAT,
        source_platform=SourcePlatform.FANTRAX,
        description="Manager's total Fantrax points this gameweek",
        nullable=True
    ))
    
    # Metadata
    schema.add_field(FieldDefinition(
        name="data_last_updated",
        data_type=DataType.DATETIME,
        source_platform=SourcePlatform.METADATA,
        description="Last update timestamp",
        nullable=True,
        default_value=datetime.now()
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_data_available",
        data_type=DataType.BOOLEAN,
        source_platform=SourcePlatform.METADATA,
        description="FPL ownership data available",
        nullable=True,
        default_value=False
    ))
    
    schema.add_field(FieldDefinition(
        name="fantrax_data_available",
        data_type=DataType.BOOLEAN,
        source_platform=SourcePlatform.METADATA,
        description="Fantrax ownership data available",
        nullable=True,
        default_value=False
    ))
    
    schema.add_field(FieldDefinition(
        name="schema_version",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.METADATA,
        description="Schema version",
        nullable=True,
        default_value="1.0.0"
    ))
    
    return schema


if __name__ == "__main__":
    # Example usage
    schema = create_fantasy_team_flat_file_schema()
    print(f"Fantasy team schema version: {schema.version}")
    print(f"Total fantasy team fields: {len(schema.fields)}")
    
    # Print field summary by source
    for source in SourcePlatform:
        fields = schema.get_fields_by_source(source)
        if fields:
            print(f"{source.value.upper()}: {len(fields)} fields")
    
    # Show key ownership fields
    ownership_fields = [f for f in schema.fields.values() 
                       if 'owns' in f.name or 'captain' in f.name or 'roster' in f.name]
    print(f"\nKey ownership/roster fields: {len(ownership_fields)}")
    for field in ownership_fields:
        print(f"  - {field.name}: {field.description}")