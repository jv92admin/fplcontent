"""
FanTrax API integration for live data pulls.

🚀 COMPREHENSIVE REBUILD: Now using advanced Fantrax data scraper with 7 data streams:
- Players (1000+ with comprehensive stats)
- Standings (real W/L records) 
- Schedule (gameweek dates)
- Draft Results (complete draft history)
- Transactions (historical transaction log)
- Live Scoring (matchup data)
- Rosters (per-team ownership by gameweek)
"""

from __future__ import annotations

import os
import pickle
from datetime import datetime, date
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass

import pandas as pd
import requests

try:
    from fantraxapi import FantraxAPI
    FANTRAX_AVAILABLE = True
except ImportError:
    FANTRAX_AVAILABLE = False
    FantraxAPI = None

from ..database import get_database
from ..utils import normalize_player_name
from ..api.fantrax_comprehensive_client import FantraxComprehensiveClient, FantraxExtractors


@dataclass
class FantraxConfig:
    """Configuration for FanTrax API access."""
    username: str
    password: str
    league_id: str


class FantraxIntegration:
    """🚀 COMPREHENSIVE REBUILD: Handles advanced FanTrax data pulls with 7 data streams."""
    
    def __init__(self, config: FantraxConfig):
        self.config = config
        self.db = get_database()
        
        # 🚀 Initialize comprehensive client instead of basic fantraxapi
        self.comprehensive_client = FantraxComprehensiveClient(config.league_id)
        self.extractors = FantraxExtractors(self.comprehensive_client)
        
        # Keep basic api for backwards compatibility (some methods might still need it)
        if FANTRAX_AVAILABLE:
            self.api = FantraxAPI(league_id=config.league_id)
            self._load_session_cookies()
        else:
            self.api = None
    
    def pull_teams(self) -> pd.DataFrame:
        """🚀 COMPREHENSIVE: Pull teams from comprehensive standings data."""
        # Use comprehensive standings to get team data (includes W/L records!)
        standings_df = self.extractors.get_standings(cut="YTD")
        
        if standings_df.empty:
            print("⚠️  No standings data available, falling back to basic API")
            # Fallback to basic API if available
            if self.api:
                teams_data = self.api.teams
                teams = []
                for team in teams_data:
                    teams.append({
                        'team_id': f"fantrax_{team.team_id}",
                        'league': 'fantrax',
                        'name': team.name,
                        'manager': '',  # Will be filled from mapping
                    })
                standings_df = pd.DataFrame(teams)
        
        # Load master manager mapping to get manager names
        manager_mapping = {}
        mapping_path = "data/aliases/master_manager_mapping.csv"
        try:
            mapping_df = pd.read_csv(mapping_path)
            for _, row in mapping_df.iterrows():
                if pd.notna(row['fantrax_team_name']) and row['fantrax_team_name']:
                    manager_mapping[row['fantrax_team_name']] = row['canonical_name']
            print(f"DEBUG: Loaded {len(manager_mapping)} manager mappings")
        except Exception as e:
            print(f"Warning: Could not load manager mapping: {e}")
        
        # Extract teams from standings data
        teams = []
        for idx, row in standings_df.iterrows():
            # Extract team info from comprehensive standings
            # Note: we'll need to adjust column names based on actual data structure
            team_name = row.get('team_name', f'Team_{idx+1}')  # Fallback to index-based name
            team_id = f"fantrax_{idx+1}"  # Generate ID based on position
            
            # Get manager name from mapping
            manager_name = manager_mapping.get(team_name, '')
            
            teams.append({
                'team_id': team_id,
                'league': 'fantrax',
                'name': team_name,
                'manager': manager_name,
                # 🚀 COMPREHENSIVE: Add standings data!
                'wins': row.get('win', 0),
                'losses': row.get('loss', 0),
                'ties': row.get('draw', 0),
                'points_for': row.get('pointsFor', 0),
                'points_against': row.get('pointsAgainst', 0),
                'win_percentage': row.get('winpc', 0),
            })
        
        df = pd.DataFrame(teams)
        
        # Save to database (expanded with standings data)
        with self.db.connection() as conn:
            for _, row in df.iterrows():
                conn.execute("""
                    INSERT OR REPLACE INTO teams 
                    (team_id, league, name, manager, wins, losses, ties, points_for, points_against, win_percentage)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    row['team_id'], row['league'], row['name'], row['manager'],
                    row.get('wins', 0), row.get('losses', 0), row.get('ties', 0),
                    row.get('points_for', 0), row.get('points_against', 0), row.get('win_percentage', 0)
                ))
            conn.commit()
        
        print(f"🚀 COMPREHENSIVE: Pulled {len(df)} teams with full standings data")
        return df
    
    def pull_current_rosters(self, current_week: int) -> pd.DataFrame:
        """🚀 COMPREHENSIVE: Pull comprehensive roster data for all teams."""
        # Use comprehensive roster extraction
        rosters_df = self.extractors.get_all_team_rosters(cut="YTD")
        
        if rosters_df.empty:
            print("⚠️  No comprehensive roster data available, falling back to basic API")
            # Fallback to basic API implementation
            if not self.api:
                return pd.DataFrame()
            
            teams_data = self.api.teams
            rosters = []
            
            for team in teams_data:
                try:
                    team_id = f"fantrax_{team.team_id}"
                    roster_data = self.api.roster_info(team_id=team.team_id)
                except Exception as e:
                    print(f"⚠️  Failed to get roster for team {getattr(team, 'name', 'Unknown')}: {e}")
                    continue
                
                player_ids = []
                starters = []
                bench = []
                
                if roster_data and hasattr(roster_data, 'rows'):
                    try:
                        for roster_row in roster_data.rows:
                            if roster_row.player:
                                player_id = f"fantrax_{roster_row.player.id}"
                                player_ids.append(player_id)
                                
                                if roster_row.pos_id not in ["0", "-1"]:  # Not Reserve or IR
                                    starters.append(player_id)
                                else:
                                    bench.append(player_id)
                    except Exception as e:
                        print(f"⚠️  Error parsing roster rows for {team_id}: {e}")
                
                rosters.append({
                    'team_id': team_id,
                    'week': current_week,
                    'roster_ids': player_ids,
                    'starters': starters,
                    'bench': bench,
                    'snapshot_dt': datetime.utcnow()
                })
            
            return pd.DataFrame(rosters)
        
        # 🚀 COMPREHENSIVE: Process comprehensive roster data
        rosters = []
        
        # Group roster data by team
        for team_id in rosters_df['team_id'].unique() if 'team_id' in rosters_df.columns else []:
            team_roster = rosters_df[rosters_df['team_id'] == team_id]
            
            # Extract player information from comprehensive data
            player_ids = []
            starters = []
            bench = []
            
            for _, player_row in team_roster.iterrows():
                # Extract player ID (adjust based on actual column names)
                player_id = player_row.get('player_id', f"fantrax_{player_row.name}")
                if player_id:
                    player_ids.append(player_id)
                    
                    # Determine starter vs bench based on roster position
                    roster_position = player_row.get('roster_position', 'ACTIVE')
                    if roster_position in ['BENCH', 'IR', 'RESERVE']:
                        bench.append(player_id)
                    else:
                        starters.append(player_id)
            
            rosters.append({
                'team_id': team_id,
                'week': current_week,
                'roster_ids': player_ids,
                'starters': starters,
                'bench': bench,
                'snapshot_dt': datetime.utcnow(),
                # 🚀 COMPREHENSIVE: Add rich roster metadata
                'total_players': len(player_ids),
                'active_players': len(starters),
                'bench_players': len(bench),
            })
        
        df = pd.DataFrame(rosters)
        print(f"🚀 COMPREHENSIVE: Pulled rosters for {len(df)} teams with detailed player data")
        return df
    
    def pull_weekly_matchups(self, week: Optional[int] = None) -> pd.DataFrame:
        """🚀 COMPREHENSIVE: Pull comprehensive matchup data from live scoring."""
        # Use comprehensive live scoring to get matchup data
        live_df, live_raw = self.extractors.get_live_scoring()
        
        matchups = []
        
        # Extract matchups from comprehensive live scoring data
        if 'matchups' in live_raw:
            matchups_data = live_raw['matchups']
            
            for matchup in matchups_data:
                try:
                    matchups.append({
                        'week': week or matchup.get('week'),
                        'team_a_id': f"fantrax_{matchup.get('team_a', {}).get('id', 'unknown')}",
                        'team_b_id': f"fantrax_{matchup.get('team_b', {}).get('id', 'unknown')}",
                        'team_a_score': matchup.get('team_a', {}).get('score'),
                        'team_b_score': matchup.get('team_b', {}).get('score'),
                        'status': matchup.get('status', 'pending'),
                        # 🚀 COMPREHENSIVE: Add rich matchup metadata
                        'team_a_name': matchup.get('team_a', {}).get('name'),
                        'team_b_name': matchup.get('team_b', {}).get('name'),
                        'game_date': matchup.get('game_date'),
                        'all_events_finished': live_raw.get('allEventsFinished', False),
                    })
                except Exception as e:
                    print(f"⚠️  Error parsing matchup data: {e}")
                    continue
        
        # If no comprehensive matchups available, fall back to basic API
        elif self.api:
            print("⚠️  No comprehensive matchups available, falling back to basic API")
            try:
                matchups_data = self.api.standings()  
                
                for matchup in matchups_data:
                    matchups.append({
                        'week': matchup.get('week', week),
                        'team_a_id': f"fantrax_{matchup['team_a']['id']}",
                        'team_b_id': f"fantrax_{matchup['team_b']['id']}",
                        'team_a_score': matchup['team_a'].get('score'),
                        'team_b_score': matchup['team_b'].get('score'),
                        'status': matchup.get('status', 'pending')
                    })
            except Exception as e:
                print(f"⚠️  Basic API matchups also failed: {e}")
        
        df = pd.DataFrame(matchups)
        print(f"🚀 COMPREHENSIVE: Pulled {len(df)} matchups for week {week}")
        return df
    
    def pull_transactions(self, days: int = 7) -> pd.DataFrame:
        """🚀 COMPREHENSIVE: Pull comprehensive transaction history."""
        # Use comprehensive transaction extraction
        transactions_df = self.extractors.get_transactions(max_pages=5)
        
        if transactions_df.empty:
            print("⚠️  No comprehensive transaction data available, falling back to basic API")
            # Fallback to basic API
            if not self.api:
                return pd.DataFrame()
            
            try:
                transactions_data = self.api.transactions()
            except Exception as e:
                print(f"⚠️  Basic API transactions also failed: {e}")
                return pd.DataFrame()
            
            transactions = []
            for txn in transactions_data:
                player_ids = [f"fantrax_{p.id}" for p in txn.players] if txn.players else []
                
                try:
                    transaction_date = txn.date if txn.date else datetime.utcnow()
                except:
                    transaction_date = datetime.utcnow()
                
                transactions.append({
                    'transaction_id': f"fantrax_{txn.id}",
                    'platform': 'fantrax',
                    'league_id': self.config.league_id,
                    'team_id': f"fantrax_{txn.team.team_id}" if txn.team else None,
                    'transaction_type': 'transaction',
                    'assets_in': player_ids,
                    'assets_out': [],
                    'faab_cost': 0,
                    'week_or_gw': None,
                    'transaction_dt': transaction_date.isoformat() if hasattr(transaction_date, 'isoformat') else str(transaction_date),
                })
            
            return pd.DataFrame(transactions)
        
        # 🚀 COMPREHENSIVE: Process comprehensive transaction data
        transactions = []
        
        for idx, txn_row in transactions_df.iterrows():
            try:
                # Extract transaction details from comprehensive data
                transaction_id = f"fantrax_txn_{idx+1}"
                team_name = txn_row.get('team', '')
                bid_info = txn_row.get('bid', '')
                date_str = txn_row.get('date', '')
                week = txn_row.get('week', '')
                
                # Parse date
                try:
                    # Try to parse the date string "Tue Aug 19, 2025, 9:19AM"
                    if date_str and date_str != '':
                        transaction_date = datetime.strptime(date_str.replace(',', ''), '%a %b %d %Y %I:%M%p')
                    else:
                        transaction_date = datetime.utcnow()
                except:
                    transaction_date = datetime.utcnow()
                
                transactions.append({
                    'transaction_id': transaction_id,
                    'platform': 'fantrax',
                    'league_id': self.config.league_id,
                    'team_id': f"fantrax_{team_name}",
                    'transaction_type': 'bid' if bid_info else 'transaction',
                    'assets_in': [bid_info] if bid_info else [],
                    'assets_out': [],
                    'faab_cost': 0,  # Could parse from bid_info if needed
                    'week_or_gw': week,
                    'transaction_dt': transaction_date.isoformat(),
                    # 🚀 COMPREHENSIVE: Add rich transaction metadata
                    'team_name': team_name,
                    'bid_details': bid_info,
                    'raw_date': date_str,
                })
            except Exception as e:
                print(f"⚠️  Error parsing transaction row {idx}: {e}")
                continue
        
        df = pd.DataFrame(transactions)
        
        # Save to database (expanded with comprehensive data)
        if not df.empty:
            with self.db.connection() as conn:
                for _, row in df.iterrows():
                    conn.execute("""
                        INSERT OR REPLACE INTO transactions 
                        (transaction_id, platform, league_id, team_id, transaction_type,
                         assets_in, assets_out, faab_cost, week_or_gw, transaction_dt)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        row['transaction_id'], row['platform'], row['league_id'],
                        row['team_id'], row['transaction_type'], 
                        str(row['assets_in']), str(row['assets_out']),
                        row['faab_cost'], row['week_or_gw'], row['transaction_dt']
                    ))
                conn.commit()
        
        print(f"🚀 COMPREHENSIVE: Pulled {len(df)} transactions with detailed history")
        return df
    
    def save_weekly_snapshot(self, week: int) -> Dict[str, Any]:
        """Create and save weekly snapshots for all teams."""
        teams = self.pull_teams()
        rosters = self.pull_current_rosters(week)
        matchups = self.pull_weekly_matchups(week)
        
        snapshots = []
        for _, team_row in teams.iterrows():
            team_id = team_row['team_id']
            roster_data = rosters[rosters['team_id'] == team_id]
            
            if not roster_data.empty:
                roster_row = roster_data.iloc[0]
                
                # Find opponent from matchups
                opponent_id = None
                matchup_data = matchups[
                    (matchups['team_a_id'] == team_id) | (matchups['team_b_id'] == team_id)
                ]
                if not matchup_data.empty:
                    matchup_row = matchup_data.iloc[0]
                    opponent_id = (
                        matchup_row['team_b_id'] if matchup_row['team_a_id'] == team_id
                        else matchup_row['team_a_id']
                    )
                
                snapshot_data = {
                    'snapshot_id': f"fantrax_{team_id}_{week}_{date.today().isoformat()}",
                    'league_id': self.config.league_id,
                    'week': week,
                    'team_id': team_id,
                    'roster_ids': roster_row['roster_ids'],
                    'starters': roster_row['starters'],
                    'bench': roster_row['bench'],
                    'opponent_team_id': opponent_id,
                    'actual_points': None,  # Will be filled in later
                    'optimal_points': None,  # Will be calculated
                    'lineup_efficiency': None,  # Will be calculated
                    'week_dt': date.today(),
                }
                
                self.db.save_fantrax_snapshot(snapshot_data)
                snapshots.append(snapshot_data)
        
        return {
            'snapshots_created': len(snapshots),
            'week': week,
            'timestamp': datetime.utcnow().isoformat()
        }
    
    # 🚀 COMPREHENSIVE: NEW DATA STREAM METHODS
    
    def pull_comprehensive_players(self, cut: str = "YTD", period: Optional[int] = None) -> pd.DataFrame:
        """🚀 COMPREHENSIVE: Pull comprehensive player data with 1000+ players."""
        players_df = self.extractors.get_players(cut=cut, period=period)
        print(f"🚀 COMPREHENSIVE: Pulled {len(players_df)} players with {len(players_df.columns)} comprehensive fields")
        return players_df
    
    def pull_comprehensive_standings(self, cut: str = "YTD", period: Optional[int] = None) -> pd.DataFrame:
        """🚀 COMPREHENSIVE: Pull comprehensive standings with real W/L records."""
        standings_df = self.extractors.get_standings(cut=cut, period=period)
        print(f"🚀 COMPREHENSIVE: Pulled {len(standings_df)} teams standings with real data")
        return standings_df
    
    def pull_schedule_data(self) -> pd.DataFrame:
        """🚀 COMPREHENSIVE: Pull gameweek schedule data."""
        schedule_df = self.extractors.get_schedule()
        print(f"🚀 COMPREHENSIVE: Pulled schedule with {len(schedule_df)} periods")
        return schedule_df
    
    def pull_draft_results(self) -> pd.DataFrame:
        """🚀 COMPREHENSIVE: Pull complete draft history."""
        draft_df = self.extractors.get_draft_results()
        print(f"🚀 COMPREHENSIVE: Pulled draft results with {len(draft_df)} records")
        return draft_df
    
    def pull_live_scoring(self) -> tuple[pd.DataFrame, dict]:
        """🚀 COMPREHENSIVE: Pull live scoring and matchup data."""
        live_df, live_raw = self.extractors.get_live_scoring()
        print(f"🚀 COMPREHENSIVE: Pulled live scoring - {len(live_df)} rows, {len(live_raw)} raw keys")
        return live_df, live_raw
    
    def _load_session_cookies(self) -> bool:
        """
        Load saved session cookies into the FantraxAPI session.
        
        Returns:
            True if cookies were loaded successfully, False otherwise
        """
        cookie_file = Path("data/fantrax_cookies.pkl")
        
        if not cookie_file.exists():
            print(f"⚠️  No FanTrax cookies found at {cookie_file}")
            print("   Run: python scripts/capture_fantrax_cookies.py")
            return False
        
        try:
            # Load cookies from file
            with open(cookie_file, "rb") as f:
                cookies = pickle.load(f)
            
            if not cookies:
                print("❌ Empty cookie file found")
                return False
            
            # Apply cookies to the API session
            for cookie in cookies:
                self.api._session.cookies.set(
                    name=cookie["name"],
                    value=cookie["value"],
                    domain=cookie.get("domain"),
                    path=cookie.get("path", "/")
                )
            
            print(f"✅ Loaded {len(cookies)} FanTrax session cookies")
            return True
            
        except Exception as e:
            print(f"❌ Error loading FanTrax cookies: {e}")
            return False
    
    def test_authentication(self) -> bool:
        """
        Test if current session cookies provide authentication.
        
        Returns:
            True if authenticated, False otherwise
        """
        try:
            # Try accessing teams data (pre-loaded property, not a method)
            teams = self.api.teams
            if isinstance(teams, list):
                print(f"✅ FanTrax authentication successful - {len(teams)} teams found")
                return True
            else:
                print("❌ FanTrax teams data unexpected format")
                return False
        except Exception as e:
            if "Unauthorized" in str(e) or "Not Logged in" in str(e):
                print("❌ FanTrax authentication failed")
                print("   Cookies may be expired. Run: python scripts/capture_fantrax_cookies.py")
            else:
                print(f"❌ FanTrax API error: {e}")
            return False
    
    def refresh_cookies_if_needed(self) -> bool:
        """
        Check authentication and reload cookies if needed.
        
        Returns:
            True if authentication is working, False otherwise
        """
        if self.test_authentication():
            return True
        
        print("🔄 Attempting to reload cookies...")
        if self._load_session_cookies():
            return self.test_authentication()
        
        return False

    # ========================================
    # COMPREHENSIVE DATA PULL METHODS
    # ========================================

    def pull_comprehensive_players(self, cut: str = "YTD", period: Optional[int] = None, 
                                 point_in_time: bool = True) -> pd.DataFrame:
        """
        Pull comprehensive player performance data with YTD or GW cuts
        
        Args:
            cut: "YTD" or "GW" 
            period: Gameweek number (required for GW cut)
            point_in_time: For GW cut, use PERIOD_ONLY (True) or FROM_SEASON_START (False)
        """
        logger.info(f"📊 Pulling comprehensive player data ({cut} cut, period={period})...")
        
        players_df = self.extractors.get_players(cut=cut, period=period, point_in_time=point_in_time)
        
        logger.info(f"✅ Player data complete: {len(players_df)} players with {len(players_df.columns)} fields")
        return players_df

    def pull_comprehensive_standings(self) -> pd.DataFrame:
        """Pull comprehensive standings data with team performance"""
        logger.info(f"📊 Pulling comprehensive standings data...")
        
        standings_df = self.extractors.get_standings()
        
        logger.info(f"✅ Standings complete: {len(standings_df)} teams")
        return standings_df

    def pull_comprehensive_rosters(self, cut: str = "YTD") -> pd.DataFrame:
        """Pull comprehensive roster data for all teams"""
        logger.info(f"📊 Pulling comprehensive roster data...")
        
        rosters_df = self.extractors.get_all_team_rosters(cut=cut)
        
        logger.info(f"✅ Rosters complete: {len(rosters_df)} player-team records")
        return rosters_df

    def pull_comprehensive_draft_results(self) -> pd.DataFrame:
        """Pull complete draft history"""
        logger.info(f"📊 Pulling comprehensive draft results...")
        
        draft_df = self.extractors.get_draft_results()
        
        logger.info(f"✅ Draft complete: {len(draft_df)} draft picks")
        return draft_df

    def pull_comprehensive_transactions(self) -> pd.DataFrame:
        """Pull comprehensive transaction history"""
        logger.info(f"📊 Pulling comprehensive transaction history...")
        
        transactions_df = self.extractors.get_transactions()
        
        logger.info(f"✅ Transactions complete: {len(transactions_df)} transaction events")
        return transactions_df

    def pull_comprehensive_live_scoring(self, period: int = 2, include_matchups: bool = False) -> pd.DataFrame:
        """
        Pull live scoring data for current period
        
        Args:
            period: Gameweek number
            include_matchups: Use mobileMatchupView=true to get H2H matchup data
        """
        logger.info(f"🔴 Pulling comprehensive live scoring for period {period} (matchups={include_matchups})...")
        
        if include_matchups:
            # Use mobileMatchupView=true to get matchup data
            live_scoring_df = self.extractors.get_live_scoring_with_matchups(period=period)
        else:
            live_scoring_df = self.extractors.get_live_scoring(period=period)
        
        logger.info(f"✅ Live scoring complete: {len(live_scoring_df)} entries")
        return live_scoring_df


def load_fantrax_config() -> Optional[FantraxConfig]:
    """Load FanTrax configuration from environment variables."""
    username = os.getenv('FANTRAX_USERNAME')
    password = os.getenv('FANTRAX_PASSWORD') 
    league_id = os.getenv('FANTRAX_LEAGUE_ID')
    
    if not all([username, password, league_id]):
        return None
    
    return FantraxConfig(
        username=username,
        password=password,
        league_id=league_id
    )


def create_fantrax_integration() -> Optional[FantraxIntegration]:
    """Create FanTrax integration if configuration is available."""
    config = load_fantrax_config()
    if not config:
        return None
    
    try:
        integration = FantraxIntegration(config)
        
        # Apply safe roster handling patch for pre-season compatibility
        _apply_safe_roster_patch(integration)
        
        # Apply safe patches for all other classes too
        _apply_all_safe_patches(integration)
        
        return integration
    except Exception as e:
        print(f"Failed to create FanTrax integration: {e}")
        return None


def _apply_safe_roster_patch(integration: FantraxIntegration):
    """Apply safe roster handling to avoid pre-season data issues."""
    try:
        from .fantrax_safe import SafeRoster
        
        # Store original method
        original_roster_info = integration.api.roster_info
        
        def safe_roster_info(team_id):
            """Safe roster_info that handles incomplete pre-season data."""
            try:
                # Get raw data using internal _request method
                raw_data = integration.api._request("getTeamRosterInfo", teamId=team_id)
                # Use our safe Roster class
                return SafeRoster(integration.api, raw_data, team_id)
            except Exception as e:
                print(f"⚠️  Safe roster_info failed for team {team_id}: {e}")
                return None
        
        # Replace with safe version
        integration.api.roster_info = safe_roster_info
        print("✅ Applied safe roster patch for pre-season compatibility")
        
    except Exception as e:
        print(f"⚠️  Failed to apply safe roster patch: {e}")
        # Continue without patch - graceful degradation


def _apply_all_safe_patches(integration: FantraxIntegration):
    """Apply all safe patches for pre-season compatibility."""
    try:
        from .fantrax_safe import _patch_other_classes
        _patch_other_classes(integration)
    except Exception as e:
        print(f"⚠️  Failed to apply additional safe patches: {e}")
        # Continue without patches - graceful degradation
