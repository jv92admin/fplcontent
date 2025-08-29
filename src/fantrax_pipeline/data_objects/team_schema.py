"""
Team-Level Flat File Schema

Handles team-level data including standings, fixtures, and team performance metrics.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from enum import Enum
import pandas as pd
from datetime import datetime

from .flat_file_schema import DataType, SourcePlatform, FieldDefinition, FlatFileSchema


def create_team_flat_file_schema() -> FlatFileSchema:
    """Create comprehensive team-level flat file schema."""
    schema = FlatFileSchema(version="1.0.0")
    
    # Core Team Identity
    schema.add_field(FieldDefinition(
        name="master_team_id",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.DERIVED,
        description="Master team identifier",
        nullable=False
    ))
    
    schema.add_field(FieldDefinition(
        name="team_name",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.DERIVED,
        description="Canonical team name",
        nullable=False
    ))
    
    schema.add_field(FieldDefinition(
        name="team_code",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.DERIVED,
        description="3-letter team code (ARS, LIV, etc.)",
        nullable=False
    ))
    
    # FPL Team Data
    schema.add_field(FieldDefinition(
        name="fpl_team_id",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.FPL,
        description="FPL team ID",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_team_name",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FPL,
        description="Team name in FPL",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_short_name",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.FPL,
        description="FPL short name",
        nullable=True
    ))
    
    # FPL Team Strength Ratings
    schema.add_field(FieldDefinition(
        name="fpl_strength_overall_home",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.FPL,
        description="Overall strength at home",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_strength_overall_away",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.FPL,
        description="Overall strength away",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_strength_attack_home",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.FPL,
        description="Attack strength at home",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_strength_attack_away",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.FPL,
        description="Attack strength away",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_strength_defence_home",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.FPL,
        description="Defence strength at home",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="fpl_strength_defence_away",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.FPL,
        description="Defence strength away",
        nullable=True
    ))
    
    # League Standings
    schema.add_field(FieldDefinition(
        name="league_position",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.DERIVED,
        description="Current league position",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="games_played",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.DERIVED,
        description="Games played this season",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="wins",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.DERIVED,
        description="Wins this season",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="draws",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.DERIVED,
        description="Draws this season",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="losses",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.DERIVED,
        description="Losses this season",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="goals_for",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.DERIVED,
        description="Goals scored this season",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="goals_against",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.DERIVED,
        description="Goals conceded this season",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="goal_difference",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.DERIVED,
        description="Goal difference",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="points",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.DERIVED,
        description="League points",
        nullable=True
    ))
    
    # Upcoming Fixtures (next 5 games)
    for i in range(1, 6):
        schema.add_field(FieldDefinition(
            name=f"next_fixture_{i}_opponent",
            data_type=DataType.STRING,
            source_platform=SourcePlatform.DERIVED,
            description=f"Next fixture {i} opponent",
            nullable=True
        ))
        
        schema.add_field(FieldDefinition(
            name=f"next_fixture_{i}_home_away",
            data_type=DataType.STRING,
            source_platform=SourcePlatform.DERIVED,
            description=f"Next fixture {i} home/away",
            nullable=True
        ))
        
        schema.add_field(FieldDefinition(
            name=f"next_fixture_{i}_difficulty",
            data_type=DataType.INTEGER,
            source_platform=SourcePlatform.FPL,
            description=f"Next fixture {i} FPL difficulty",
            nullable=True
        ))
        
        schema.add_field(FieldDefinition(
            name=f"next_fixture_{i}_date",
            data_type=DataType.DATETIME,
            source_platform=SourcePlatform.DERIVED,
            description=f"Next fixture {i} date",
            nullable=True
        ))
    
    # Form (last 5 games)
    schema.add_field(FieldDefinition(
        name="form_last_5",
        data_type=DataType.STRING,
        source_platform=SourcePlatform.DERIVED,
        description="Form over last 5 games (WWDLL format)",
        nullable=True
    ))
    
    schema.add_field(FieldDefinition(
        name="points_last_5",
        data_type=DataType.INTEGER,
        source_platform=SourcePlatform.DERIVED,
        description="Points from last 5 games",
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
        description="FPL team data available",
        nullable=True,
        default_value=False
    ))
    
    schema.add_field(FieldDefinition(
        name="standings_data_available",
        data_type=DataType.BOOLEAN,
        source_platform=SourcePlatform.METADATA,
        description="League standings data available",
        nullable=True,
        default_value=False
    ))
    
    schema.add_field(FieldDefinition(
        name="fixtures_data_available",
        data_type=DataType.BOOLEAN,
        source_platform=SourcePlatform.METADATA,
        description="Fixtures data available",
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
    schema = create_team_flat_file_schema()
    print(f"Team schema version: {schema.version}")
    print(f"Total team fields: {len(schema.fields)}")
    
    # Print field summary by source
    for source in SourcePlatform:
        fields = schema.get_fields_by_source(source)
        if fields:
            print(f"{source.value.upper()}: {len(fields)} fields")