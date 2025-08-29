"""
FPL API integration for live data pulls.

Uses public FPL REST endpoints to pull bootstrap data, fixtures,
league standings, and team entries.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, date
from typing import Dict, List, Optional, Any
from dataclasses import dataclass

import pandas as pd
import httpx

from ..database import get_database


@dataclass
class FPLConfig:
    """Configuration for FPL API access."""
    league_id: str
    session_cookies: Optional[Dict[str, str]] = None  # For private league access if needed


class FPLIntegration:
    """Handles FPL API data pulls and processing."""
    
    BASE_URL = "https://fantasy.premierleague.com/api"
    
    def __init__(self, config: FPLConfig):
        self.config = config
        self.db = get_database()
        self._client = httpx.AsyncClient(
            timeout=30.0,
            cookies=config.session_cookies or {}
        )
    
    async def close(self):
        """Close the HTTP client."""
        await self._client.aclose()
    
    async def pull_bootstrap_static(self) -> Dict[str, pd.DataFrame]:
        """Pull the main bootstrap data: players, teams, positions, etc."""
        response = await self._client.get(f"{self.BASE_URL}/bootstrap-static/")
        response.raise_for_status()
        data = response.json()
        
        # Convert to DataFrames
        bootstrap_data = {
            'elements': pd.DataFrame(data['elements']),  # players
            'teams': pd.DataFrame(data['teams']),        # real clubs
            'element_types': pd.DataFrame(data['element_types']),  # positions
            'events': pd.DataFrame(data['events']),      # gameweeks
        }
        
        # Save players to database
        players_df = bootstrap_data['elements']
        teams_df = bootstrap_data['teams']
        
        # Create team lookup
        team_lookup = dict(zip(teams_df['id'], teams_df['short_name']))
        
        with self.db.connection() as conn:
            for _, player in players_df.iterrows():
                team_code = team_lookup.get(player['team'])
                
                # Store all FPL data as JSON for pricing, ownership, stats, etc.
                fpl_data = {
                    'now_cost': player.get('now_cost'),           # Price in 0.1m units
                    'total_points': player.get('total_points'),   # Season points
                    'selected_by_percent': player.get('selected_by_percent'),  # Ownership %
                    'form': player.get('form'),                   # Recent form
                    'points_per_game': player.get('points_per_game'),
                    'goals_scored': player.get('goals_scored'),
                    'assists': player.get('assists'),
                    'clean_sheets': player.get('clean_sheets'),
                    'goals_conceded': player.get('goals_conceded'),
                    'saves': player.get('saves'),
                    'yellow_cards': player.get('yellow_cards'),
                    'red_cards': player.get('red_cards'),
                    'bonus': player.get('bonus'),
                    'bps': player.get('bps'),                     # Bonus points system
                    'ict_index': player.get('ict_index'),         # ICT index
                    'minutes': player.get('minutes'),
                    'status': player.get('status'),               # Injury/suspension status
                    'chance_of_playing_this_round': player.get('chance_of_playing_this_round'),
                    'chance_of_playing_next_round': player.get('chance_of_playing_next_round'),
                    'value_form': player.get('value_form'),
                    'value_season': player.get('value_season'),
                    'cost_change_start': player.get('cost_change_start'),
                    'cost_change_event': player.get('cost_change_event'),
                    'team': player.get('team'),                   # FPL team ID
                    'element_type': player.get('element_type'),   # Position ID
                    'news': player.get('news'),                   # Injury/news text
                    'updated_at': datetime.utcnow().isoformat()
                }
                
                conn.execute("""
                    INSERT OR REPLACE INTO players 
                    (global_id, name, position, team_code, fpl_element_id, fpl_data)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    f"fpl_{player['id']}", 
                    f"{player['first_name']} {player['second_name']}",
                    player['element_type'],
                    team_code,
                    player['id'],
                    json.dumps(fpl_data)
                ))
            conn.commit()
        
        return bootstrap_data
    
    async def pull_fixtures(self) -> pd.DataFrame:
        """Pull upcoming/past fixtures data."""
        response = await self._client.get(f"{self.BASE_URL}/fixtures/")
        response.raise_for_status()
        data = response.json()
        
        fixtures = pd.DataFrame(data)
        if not fixtures.empty:
            # Convert kickoff times
            fixtures['kickoff_time'] = pd.to_datetime(fixtures['kickoff_time'], errors='coerce')
            
            # Save to database
            with self.db.connection() as conn:
                for _, fixture in fixtures.iterrows():
                    conn.execute("""
                        INSERT OR REPLACE INTO fixtures
                        (fixture_id, week_or_gw, match_id, home_team, away_team, kickoff_dt)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (
                        f"fpl_{fixture['id']}", fixture.get('event'), 
                        str(fixture['id']), str(fixture['team_h']), 
                        str(fixture['team_a']), 
                        fixture['kickoff_time'].isoformat() if pd.notna(fixture['kickoff_time']) else None
                    ))
                conn.commit()
        
        return fixtures
    
    async def pull_league_standings(self) -> pd.DataFrame:
        """Pull current league standings."""
        url = f"{self.BASE_URL}/leagues-classic/{self.config.league_id}/standings/"
        response = await self._client.get(url)
        response.raise_for_status()
        data = response.json()
        
        if 'standings' not in data or 'results' not in data['standings']:
            return pd.DataFrame()
        
        standings = pd.DataFrame(data['standings']['results'])
        
        # Save fantasy teams to database
        with self.db.connection() as conn:
            for _, team in standings.iterrows():
                conn.execute("""
                    INSERT OR REPLACE INTO teams (team_id, league, name, manager)
                    VALUES (?, ?, ?, ?)
                """, (
                    f"fpl_{team['entry']}", 'fpl', 
                    team['entry_name'], team['player_name']
                ))
            conn.commit()
        
        return standings
    
    async def pull_team_entry(self, entry_id: int, gw: Optional[int] = None) -> Dict[str, Any]:
        """Pull detailed entry data for a specific team."""
        # Get current GW if not specified
        if gw is None:
            bootstrap = await self.pull_bootstrap_static()
            current_gw = next(
                (event['id'] for event in bootstrap['events'].to_dict('records') 
                 if event['is_current']), 
                1
            )
            gw = current_gw
        
        # Get team picks for the gameweek
        picks_url = f"{self.BASE_URL}/entry/{entry_id}/event/{gw}/picks/"
        picks_response = await self._client.get(picks_url)
        picks_response.raise_for_status()
        picks_data = picks_response.json()
        
        # Get team history
        history_url = f"{self.BASE_URL}/entry/{entry_id}/history/"
        history_response = await self._client.get(history_url)
        history_response.raise_for_status()
        history_data = history_response.json()
        
        return {
            'entry_id': entry_id,
            'gw': gw,
            'picks': picks_data,
            'history': history_data
        }
    
    async def save_gw_snapshots(self, gw: int) -> Dict[str, Any]:
        """Create and save GW snapshots for all league teams."""
        standings = await self.pull_league_standings()
        snapshots = []
        
        for _, team in standings.iterrows():
            entry_id = team['entry']
            team_id = f"fpl_{entry_id}"
            
            try:
                entry_data = await self.pull_team_entry(entry_id, gw)
                picks_data = entry_data['picks']
                
                # Extract roster information
                roster_ids = [f"fpl_{pick['element']}" for pick in picks_data['picks']]
                starters = [f"fpl_{pick['element']}" for pick in picks_data['picks'] 
                           if pick['multiplier'] > 0]
                bench = [f"fpl_{pick['element']}" for pick in picks_data['picks'] 
                        if pick['multiplier'] == 0]
                
                # Find captain and vice captain
                captain_id = next(
                    (f"fpl_{pick['element']}" for pick in picks_data['picks'] 
                     if pick['is_captain']), None
                )
                vice_captain_id = next(
                    (f"fpl_{pick['element']}" for pick in picks_data['picks'] 
                     if pick['is_vice_captain']), None
                )
                
                # Extract chips used
                chips_used = []
                if 'active_chip' in picks_data and picks_data['active_chip']:
                    chips_used = [picks_data['active_chip']]
                
                snapshot_data = {
                    'snapshot_id': f"fpl_{entry_id}_{gw}_{date.today().isoformat()}",
                    'league_id': self.config.league_id,
                    'gw': gw,
                    'entry_id': entry_id,
                    'team_name': team['entry_name'],
                    'manager_name': team['player_name'],
                    'roster_ids': roster_ids,
                    'starters': starters,
                    'bench': bench,
                    'captain_id': captain_id,
                    'vice_captain_id': vice_captain_id,
                    'actual_points': picks_data.get('entry_history', {}).get('points'),
                    'optimal_points': None,  # Will be calculated later
                    'lineup_efficiency': None,  # Will be calculated later
                    'chips_used': chips_used,
                    'transfers_cost': picks_data.get('entry_history', {}).get('event_transfers_cost', 0),
                    'team_value': picks_data.get('entry_history', {}).get('value', 0) / 10,  # Convert to millions
                    'bank': picks_data.get('entry_history', {}).get('bank', 0) / 10,  # Convert to millions
                    'gw_dt': date.today(),
                }
                
                # Save to database (adapt for FPL table structure)
                with self.db.connection() as conn:
                    conn.execute("""
                        INSERT OR REPLACE INTO fpl_gw_snapshots
                        (snapshot_id, league_id, gw, entry_id, team_name, manager_name,
                         roster_ids, starters, bench, captain_id, vice_captain_id,
                         actual_points, optimal_points, lineup_efficiency, chips_used,
                         transfers_cost, team_value, bank, gw_dt)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        snapshot_data['snapshot_id'], snapshot_data['league_id'],
                        snapshot_data['gw'], snapshot_data['entry_id'],
                        snapshot_data['team_name'], snapshot_data['manager_name'],
                        str(snapshot_data['roster_ids']), str(snapshot_data['starters']),
                        str(snapshot_data['bench']), snapshot_data['captain_id'],
                        snapshot_data['vice_captain_id'], snapshot_data['actual_points'],
                        snapshot_data['optimal_points'], snapshot_data['lineup_efficiency'],
                        str(snapshot_data['chips_used']), snapshot_data['transfers_cost'],
                        snapshot_data['team_value'], snapshot_data['bank'], snapshot_data['gw_dt']
                    ))
                    conn.commit()
                
                snapshots.append(snapshot_data)
                
            except Exception as e:
                print(f"Failed to process entry {entry_id}: {e}")
                continue
        
        return {
            'snapshots_created': len(snapshots),
            'gw': gw,
            'timestamp': datetime.utcnow().isoformat()
        }
    
    async def pull_player_gw_stats(self, gw: int) -> pd.DataFrame:
        """Pull player performance stats for a specific gameweek."""
        url = f"{self.BASE_URL}/event/{gw}/live/"
        response = await self._client.get(url)
        response.raise_for_status()
        data = response.json()
        
        if 'elements' not in data:
            return pd.DataFrame()
        
        stats = []
        for element_id, element_data in data['elements'].items():
            if 'stats' in element_data:
                stat_data = element_data['stats']
                stats.append({
                    'player_id': f"fpl_{element_id}",
                    'gw': gw,
                    'minutes': stat_data.get('minutes', 0),
                    'points': stat_data.get('total_points', 0),
                    'goals_scored': stat_data.get('goals_scored', 0),
                    'assists': stat_data.get('assists', 0),
                    'clean_sheets': stat_data.get('clean_sheets', 0),
                    'saves': stat_data.get('saves', 0),
                    'bonus': stat_data.get('bonus', 0),
                })
        
        df = pd.DataFrame(stats)
        
        # Save to player_week_facts table
        if not df.empty:
            with self.db.connection() as conn:
                for _, row in df.iterrows():
                    fact_id = f"fpl_{row['player_id']}_{gw}"
                    conn.execute("""
                        INSERT OR REPLACE INTO player_week_facts
                        (fact_id, player_id, week_or_gw, minutes_played, points)
                        VALUES (?, ?, ?, ?, ?)
                    """, (fact_id, row['player_id'], gw, row['minutes'], row['points']))
                conn.commit()
        
        return df


def load_fpl_config() -> Optional[FPLConfig]:
    """Load FPL configuration from environment variables."""
    league_id = os.getenv('FPL_LEAGUE_ID')
    
    if not league_id:
        return None
    
    # Optional session cookies for private league access
    cookies = {}
    if os.getenv('FPL_SESSION_ID'):
        cookies['sessionid'] = os.getenv('FPL_SESSION_ID')
    
    return FPLConfig(
        league_id=league_id,
        session_cookies=cookies if cookies else None
    )


def create_fpl_integration() -> Optional[FPLIntegration]:
    """Create FPL integration if configuration is available."""
    config = load_fpl_config()
    if not config:
        return None
    
    return FPLIntegration(config)
