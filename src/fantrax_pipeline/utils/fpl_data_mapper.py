"""
FPL Data Mapping Functions

Task 2.2: Create FPL Data Mapping Functions
Based on actual API validation from Phase 1

This module provides functions to map FPL API data to our comprehensive schema,
using only real API fields that we validated exist.
"""

from typing import Dict, Any, List, Optional


def map_fpl_player_bootstrap_data(bootstrap_player: dict) -> dict:
    """
    Map FPL bootstrap player data to YTD schema fields.
    
    Args:
        bootstrap_player: Raw player data from bootstrap-static/elements
        
    Returns:
        Dict with mapped FPL fields for schema
    """
    
    mapped_data = {}
    
    # Core performance stats (YTD from bootstrap)
    bootstrap_stats = [
        'total_points', 'event_points', 'goals_scored', 'assists', 'clean_sheets',
        'minutes', 'yellow_cards', 'red_cards', 'saves', 'goals_conceded',
        'own_goals', 'penalties_saved', 'penalties_missed', 'bonus', 'bps'
    ]
    
    for field in bootstrap_stats:
        value = bootstrap_player.get(field, 0)
        # Handle string values that should be numeric
        if isinstance(value, str):
            try:
                value = float(value)
            except (ValueError, TypeError):
                value = 0.0
        mapped_data[f'fpl_{field}'] = value
    
    # ICT components (current values from bootstrap)
    ict_stats = ['influence', 'creativity', 'threat', 'ict_index']
    for field in ict_stats:
        value = bootstrap_player.get(field, 0)
        if isinstance(value, str):
            try:
                value = float(value)
            except (ValueError, TypeError):
                value = 0.0
        mapped_data[f'fpl_{field}'] = value
    
    # Market data (current values from bootstrap)
    market_stats = [
        'now_cost', 'selected_by_percent', 'transfers_in', 'transfers_out',
        'transfers_in_event', 'transfers_out_event'
    ]
    
    for field in market_stats:
        value = bootstrap_player.get(field, 0)
        if isinstance(value, str):
            try:
                value = float(value)
            except (ValueError, TypeError):
                value = 0.0
        mapped_data[f'fpl_{field}'] = value
    
    return mapped_data


def map_fpl_player_gw_data(player_gw_history: dict) -> dict:
    """
    Map FPL player gameweek history to GW schema fields.
    
    Args:
        player_gw_history: Raw GW data from /element-summary/{id}/history
        
    Returns:
        Dict with mapped FPL GW fields for schema
    """
    
    mapped_data = {}
    
    # Gameweek performance stats
    gw_stats = [
        'total_points', 'minutes', 'goals_scored', 'assists', 'clean_sheets',
        'goals_conceded', 'own_goals', 'penalties_saved', 'penalties_missed',
        'yellow_cards', 'red_cards', 'saves', 'bonus', 'bps'
    ]
    
    for field in gw_stats:
        value = player_gw_history.get(field, 0)
        if isinstance(value, str):
            try:
                value = float(value)
            except (ValueError, TypeError):
                value = 0.0
        mapped_data[f'fpl_{field}_gw'] = value
    
    # ICT components (GW)
    ict_gw_stats = ['influence', 'creativity', 'threat', 'ict_index']
    for field in ict_gw_stats:
        value = player_gw_history.get(field, 0)
        if isinstance(value, str):
            try:
                value = float(value)
            except (ValueError, TypeError):
                value = 0.0
        mapped_data[f'fpl_{field}_gw'] = value
    
    # Expected stats (GW) - THESE ACTUALLY EXIST!
    expected_stats = [
        'expected_goals', 'expected_assists', 'expected_goal_involvements',
        'expected_goals_conceded'
    ]
    
    for field in expected_stats:
        value = player_gw_history.get(field, 0)
        if isinstance(value, str):
            try:
                value = float(value)
            except (ValueError, TypeError):
                value = 0.0
        mapped_data[f'fpl_{field}_gw'] = value
    
    # Other GW data
    other_gw_stats = ['starts', 'transfers_in', 'transfers_out']
    for field in other_gw_stats:
        value = player_gw_history.get(field, 0)
        if isinstance(value, str):
            try:
                value = float(value)
            except (ValueError, TypeError):
                value = 0.0
        mapped_data[f'fpl_{field}_gw'] = value
    
    return mapped_data


def map_fpl_manager_gw_data(manager_gw_history: dict) -> dict:
    """
    Map FPL manager gameweek history to schema fields.
    
    Args:
        manager_gw_history: Raw GW data from /entry/{id}/history/current
        
    Returns:
        Dict with mapped FPL manager GW fields for schema
    """
    
    mapped_data = {}
    
    # Manager GW performance
    manager_stats = [
        'points', 'total_points', 'rank', 'overall_rank', 'value', 'bank',
        'event_transfers', 'event_transfers_cost', 'points_on_bench'
    ]
    
    for field in manager_stats:
        value = manager_gw_history.get(field, 0)
        if isinstance(value, str):
            try:
                value = float(value)
            except (ValueError, TypeError):
                value = 0.0
        mapped_data[f'fpl_{field}'] = value
    
    # Additional fields with different names
    if 'percentile_rank' in manager_gw_history:
        mapped_data['fpl_percentile_rank'] = float(manager_gw_history['percentile_rank'])
    
    return mapped_data


def map_fpl_manager_team_data(team_picks: dict, entry_history: dict) -> dict:
    """
    Map FPL manager team picks data to schema fields.
    
    Args:
        team_picks: Raw picks data from /entry/{id}/event/{gw}/picks/
        entry_history: Raw entry history from same endpoint
        
    Returns:
        Dict with mapped FPL team fields for schema
    """
    
    mapped_data = {}
    
    # Process picks data
    if 'picks' in team_picks:
        picks = team_picks['picks']
        
        # Find captain and vice captain
        captain_pick = next((pick for pick in picks if pick.get('is_captain')), None)
        vice_captain_pick = next((pick for pick in picks if pick.get('is_vice_captain')), None)
        
        # Captain flags
        mapped_data['fpl_captain_flag'] = bool(captain_pick)
        mapped_data['fpl_vice_captain_flag'] = bool(vice_captain_pick)
        
        # Captain multiplier
        if captain_pick:
            mapped_data['fpl_multiplier'] = captain_pick.get('multiplier', 1)
        else:
            mapped_data['fpl_multiplier'] = 1
    
    # Process entry history
    if entry_history:
        # Team value and bank (in tenths)
        mapped_data['fpl_team_value'] = float(entry_history.get('value', 0))
        mapped_data['fpl_bank'] = float(entry_history.get('bank', 0))
        
        # Transfers
        mapped_data['fpl_transfers_made'] = int(entry_history.get('event_transfers', 0))
        mapped_data['fpl_transfers_cost'] = int(entry_history.get('event_transfers_cost', 0))
        
        # Bench points
        mapped_data['fpl_bench_points'] = float(entry_history.get('points_on_bench', 0))
    
    return mapped_data


def map_fpl_league_standings_data(manager_standing: dict) -> dict:
    """
    Map FPL league standings data to schema fields.
    
    Args:
        manager_standing: Raw manager data from league standings
        
    Returns:
        Dict with mapped FPL league fields for schema
    """
    
    mapped_data = {}
    
    # League standings fields
    standings_fields = [
        'event_total', 'total', 'rank', 'rank_sort', 'entry', 'entry_name',
        'player_name'
    ]
    
    for field in standings_fields:
        value = manager_standing.get(field, 0)
        if field in ['entry_name', 'player_name']:
            # String fields
            mapped_data[f'fpl_{field}'] = str(value)
        else:
            # Numeric fields
            if isinstance(value, str):
                try:
                    value = float(value)
                except (ValueError, TypeError):
                    value = 0.0
            mapped_data[f'fpl_{field}'] = value
    
    # Rename some fields for clarity
    if 'entry_name' in mapped_data:
        mapped_data['fpl_team_name'] = mapped_data.pop('fpl_entry_name')
    if 'player_name' in mapped_data:
        mapped_data['fpl_manager_name'] = mapped_data.pop('fpl_player_name')
    if 'entry' in mapped_data:
        mapped_data['fpl_entry_id'] = int(mapped_data.pop('fpl_entry'))
    if 'event_total' in mapped_data:
        mapped_data['fpl_gameweek_points'] = mapped_data.pop('fpl_event_total')
    if 'total' in mapped_data:
        mapped_data['fpl_total_points'] = mapped_data.pop('fpl_total')
    if 'rank_sort' in mapped_data:
        mapped_data['fpl_league_rank'] = mapped_data.pop('fpl_rank_sort')
    if 'rank' in mapped_data:
        mapped_data['fpl_overall_rank'] = mapped_data.pop('fpl_rank')
    
    return mapped_data


def combine_fpl_data_sources(
    bootstrap_data: Optional[dict] = None,
    gw_history_data: Optional[dict] = None,
    manager_team_data: Optional[dict] = None,
    league_standings_data: Optional[dict] = None
) -> dict:
    """
    Combine data from multiple FPL API sources into a single record.
    
    Args:
        bootstrap_data: Player data from bootstrap-static
        gw_history_data: Player GW data from element-summary
        manager_team_data: Manager team data from entry picks
        league_standings_data: Manager standings data from league
        
    Returns:
        Combined dict with all FPL fields
    """
    
    combined_data = {}
    
    # Add data from each source
    if bootstrap_data:
        combined_data.update(map_fpl_player_bootstrap_data(bootstrap_data))
    
    if gw_history_data:
        combined_data.update(map_fpl_player_gw_data(gw_history_data))
    
    if manager_team_data:
        combined_data.update(map_fpl_manager_team_data(
            manager_team_data.get('picks', {}),
            manager_team_data.get('entry_history', {})
        ))
    
    if league_standings_data:
        combined_data.update(map_fpl_league_standings_data(league_standings_data))
    
    return combined_data


def validate_fpl_field_mapping(mapped_data: dict) -> List[str]:
    """
    Validate that mapped FPL data contains expected fields.
    
    Args:
        mapped_data: Mapped FPL data dictionary
        
    Returns:
        List of validation errors (empty if valid)
    """
    
    errors = []
    
    # Check for required fields
    required_fields = [
        'fpl_total_points', 'fpl_event_points', 'fpl_goals_scored', 'fpl_assists'
    ]
    
    for field in required_fields:
        if field not in mapped_data:
            errors.append(f"Missing required field: {field}")
        elif mapped_data[field] is None:
            errors.append(f"Required field is None: {field}")
    
    # Check for expected data types
    numeric_fields = [f for f in mapped_data.keys() if f.startswith('fpl_') and not f.endswith('_name')]
    
    for field in numeric_fields:
        value = mapped_data[field]
        if value is not None and not isinstance(value, (int, float)):
            errors.append(f"Non-numeric value in {field}: {value} ({type(value)})")
    
    return errors
