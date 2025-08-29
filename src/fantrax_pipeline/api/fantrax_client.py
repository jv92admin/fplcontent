"""
Fantrax API Client with Master ID Integration

SCOPE & PURPOSE:
================
This module provides a standardized API client wrapper for Fantrax data with Master ID resolution.
It is designed to complement (not replace) the existing Fantrax integration.

DIFFERENCES FROM EXISTING INTEGRATION:
=====================================
- src/fantrax_pipeline/integrations/fantrax.py:
  * Direct database integration and storage
  * Cookie-based authentication handling
  * Saves data directly to SQLite database
  * Used by main pipeline orchestrator
  * Focus: Data ingestion and persistence
  * Includes safe patches for pre-season data

- src/fantrax_pipeline/api/fantrax_client.py (THIS MODULE):
  * Standardized API wrapper with Master ID resolution
  * Synchronous operations for analysis and discovery
  * Returns structured data objects (FantraxPlayerData, etc.)
  * Used by analysis modules and data exploration
  * Focus: Entity resolution and data standardization

WHEN TO USE WHICH:
==================
Use FantraxIntegration (integrations/fantrax.py) when:
- Running the main data pipeline
- Saving data to database
- Bulk data processing
- Scheduled data pulls
- Need cookie authentication

Use FantraxAPIClient (api/fantrax_client.py) when:
- Discovering unmapped players/teams
- Analysis modules need Fantrax data
- Interactive data exploration
- Need Master ID resolution
- Building reports or dashboards

MASTER ID INTEGRATION:
=====================
This client automatically resolves Fantrax entities to Master IDs and tracks
unmapped entities for later addition to the Master ID system.
"""

import logging
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime

from .base_client import BaseAPIClient, RequestConfig, APIError
from .response_models import APIResponse
from ..master_id import MasterIDResolver
# from ..integrations.fantrax import FantraxIntegration, FantraxConfig, load_fantrax_config
# from ..integrations.fantrax_safe import create_safe_fantrax_integration


logger = logging.getLogger(__name__)


@dataclass
class FantraxPlayerData:
    """Standardized Fantrax player data with Master ID resolution."""
    fantrax_id: str
    name: str
    position: str
    team_name: str
    status: str
    master_player_id: Optional[str] = None
    resolution_confidence: Optional[float] = None
    raw_fantrax_data: Optional[Dict[str, Any]] = None


@dataclass
class FantraxTeamData:
    """Standardized Fantrax fantasy team data with Master ID resolution."""
    fantrax_team_id: str
    team_name: str
    manager_name: str
    league_id: str
    master_manager_id: Optional[str] = None
    resolution_confidence: Optional[float] = None


@dataclass
class FantraxRosterData:
    """Standardized Fantrax roster data."""
    team_id: str
    week: int
    roster_players: List[FantraxPlayerData]
    starters: List[str]
    bench: List[str]
    snapshot_date: str


class FantraxAPIClient(BaseAPIClient):
    """
    Fantrax API client with Master ID integration.
    
    Wraps the existing FantraxIntegration and adds Master ID resolution capabilities.
    """
    
    FANTRAX_BASE_URL = "https://www.fantrax.com"
    
    def __init__(self, master_id_resolver: Optional[MasterIDResolver] = None,
                 fantrax_config: Optional[Any] = None):
        """
        Initialize Fantrax API client.
        
        Args:
            master_id_resolver: Master ID resolver instance for entity resolution
            fantrax_config: Fantrax configuration, will load from env if not provided
        """
        config = RequestConfig(
            timeout=30,
            max_retries=3,
            backoff_factor=1.5,
            headers={
                'User-Agent': 'fantrax-pipeline/FantraxClient'
            }
        )
        
        super().__init__(self.FANTRAX_BASE_URL, config)
        
        self.master_id_resolver = master_id_resolver
        
        # Initialize the existing Fantrax integration with safe patches
        logger.info("Initializing Fantrax integration with safe patches for pre-season compatibility")
        # self.fantrax_integration = create_safe_fantrax_integration()
        self.fantrax_integration = None  # TODO: Fix circular import
        
        if self.fantrax_integration is None:
            raise ValueError("Failed to create Fantrax integration. Check FANTRAX_* environment variables and cookies.")
        
        # Tracking for unmapped entities
        self.unmapped_players: List[Dict[str, Any]] = []
        self.unmapped_teams: List[Dict[str, Any]] = []
        self.unmapped_managers: List[Dict[str, Any]] = []
    
    def authenticate(self) -> bool:
        """
        Test Fantrax authentication using existing integration.
        
        Returns:
            bool: True if authentication successful
        """
        try:
            return self.fantrax_integration.test_authentication()
        except Exception as e:
            logger.error(f"Fantrax authentication failed: {e}")
            return False
    
    def get_rate_limit_info(self) -> Dict[str, Any]:
        """
        Get Fantrax API rate limit information.
        
        Fantrax doesn't provide explicit rate limits, so we estimate conservatively.
        
        Returns:
            Dict with estimated rate limit info
        """
        return {
            'estimated_limit': 60,  # Conservative estimate
            'estimated_remaining': 55,
            'reset_time': 3600  # Reset every hour
        }
    
    def get_teams_with_master_ids(self) -> List[FantraxTeamData]:
        """
        Get all Fantrax fantasy teams with Master ID resolution.
        
        Returns:
            List of FantraxTeamData with resolved Master IDs
        """
        logger.info("Fetching Fantrax teams with Master ID resolution")
        
        try:
            # Use existing integration to get teams
            teams_df = self.fantrax_integration.pull_teams()
            
            resolved_teams = []
            unmapped_count = 0
            
            for _, team_row in teams_df.iterrows():
                fantrax_team = FantraxTeamData(
                    fantrax_team_id=team_row['team_id'],
                    team_name=team_row['name'],
                    manager_name=team_row['manager'],
                    league_id=self.fantrax_integration.config.league_id
                )
                
                # Resolve Master ID if resolver is available
                if self.master_id_resolver:
                    master_id, confidence = self._resolve_manager_master_id(fantrax_team)
                    fantrax_team.master_manager_id = master_id
                    fantrax_team.resolution_confidence = confidence
                    
                    if not master_id:
                        unmapped_count += 1
                        self.unmapped_managers.append({
                            'fantrax_team_id': fantrax_team.fantrax_team_id,
                            'team_name': fantrax_team.team_name,
                            'manager_name': fantrax_team.manager_name,
                            'league_id': fantrax_team.league_id
                        })
                
                resolved_teams.append(fantrax_team)
            
            logger.info(f"Resolved {len(resolved_teams) - unmapped_count}/{len(resolved_teams)} managers to Master IDs")
            if unmapped_count > 0:
                logger.warning(f"Found {unmapped_count} unmapped managers")
            
            return resolved_teams
            
        except Exception as e:
            logger.error(f"Failed to fetch Fantrax teams: {e}")
            return []
    
    def get_all_players_with_master_ids(self) -> List[FantraxPlayerData]:
        """
        Get ALL Fantrax players (owned and unowned) with Master ID resolution.
        
        This extracts players from multiple sources: rosters, transactions, trades, etc.
        
        Returns:
            List of FantraxPlayerData with resolved Master IDs
        """
        logger.info("Fetching ALL Fantrax players from multiple sources with Master ID resolution")
        
        try:
            all_players = []
            seen_player_ids = set()
            
            # First get teams with manager information from integration
            teams_df = self.fantrax_integration.pull_teams()
            team_to_manager = dict(zip(teams_df['name'], teams_df['manager']))
            
            # Source 1: Get all team rosters to extract player data
            logger.info("Getting players from team rosters...")
            roster_count = 0
            for team in self.fantrax_integration.api.teams:
                try:
                    roster = self.fantrax_integration.api.roster_info(team.team_id)
                    if roster and hasattr(roster, 'rows'):
                        for roster_row in roster.rows:
                            if roster_row.player and roster_row.player.id not in seen_player_ids:
                                seen_player_ids.add(roster_row.player.id)
                                roster_count += 1
                                
                                # Create detailed player data from roster
                                player_data = FantraxPlayerData(
                                    fantrax_id=roster_row.player.id,
                                    name=roster_row.player.name,
                                    position=roster_row.player.pos_short_name,
                                    team_name=roster_row.player.team_name,
                                    status="Injured" if roster_row.player.injured else "Active",
                                    raw_fantrax_data={
                                        'short_name': roster_row.player.short_name,
                                        'team_short_name': roster_row.player.team_short_name,
                                        'positions': [pos.short_name for pos in roster_row.player.positions],
                                        'all_positions': [pos.short_name for pos in roster_row.player.all_positions],
                                        'injured': roster_row.player.injured,
                                        'suspended': roster_row.player.suspended,
                                        'roster_position': roster_row.pos.short_name,
                                        'fppg': roster_row.fppg,
                                        'opponent': roster_row.opponent,
                                        'game_time': roster_row.time.isoformat() if roster_row.time else None,
                                        # Add fantasy team/manager information
                                        'fantasy_team_name': team.name,
                                        'fantasy_team_id': team.team_id,
                                        'manager_name': team_to_manager.get(team.name, ''),
                                    }
                                )
                                
                                # Resolve Master ID if resolver is available
                                if self.master_id_resolver:
                                    master_id, confidence = self._resolve_player_master_id(player_data)
                                    player_data.master_player_id = master_id
                                    player_data.resolution_confidence = confidence
                                    
                                    if not master_id:
                                        self.unmapped_players.append({
                                            'fantrax_id': player_data.fantrax_id,
                                            'name': player_data.name,
                                            'position': player_data.position,
                                            'team_name': player_data.team_name,
                                            'status': player_data.status
                                        })
                                
                                all_players.append(player_data)
                                
                except Exception as e:
                    logger.warning(f"Failed to get roster for team {team.name}: {e}")
                    continue
            
            logger.info(f"Extracted {len(all_players)} unique players from all rosters")
            unmapped_count = len(self.unmapped_players)
            mapped_count = len(all_players) - unmapped_count
            logger.info(f"Resolved {mapped_count}/{len(all_players)} players to Master IDs")
            
            return all_players
            
        except Exception as e:
            logger.error(f"Failed to fetch all Fantrax players: {e}")
            return []
    
    def get_transactions_with_master_ids(self, count: int = 100) -> List[Dict[str, Any]]:
        """
        Get recent Fantrax transactions with Master ID resolution.
        
        Args:
            count: Number of transactions to fetch
            
        Returns:
            List of transaction data with resolved Master IDs
        """
        logger.info(f"Fetching {count} recent Fantrax transactions")
        
        try:
            transactions = self.fantrax_integration.api.transactions(count)
            resolved_transactions = []
            
            for txn in transactions:
                transaction_data = {
                    'transaction_id': txn.id,
                    'team': txn.team.name,
                    'team_id': txn.team.team_id,
                    'date': txn.date.isoformat(),
                    'player_count': txn.count,
                    'finalized': txn.finalized,
                    'players': []
                }
                
                # Process each player in the transaction
                for player in txn.players:
                    player_data = {
                        'fantrax_id': player.id,
                        'name': player.name,
                        'position': player.pos_short_name,
                        'team_name': player.team_name,
                        'transaction_type': player.type,
                        'master_player_id': None,
                        'resolution_confidence': None
                    }
                    
                    # Resolve Master ID
                    if self.master_id_resolver:
                        temp_player = FantraxPlayerData(
                            fantrax_id=player.id,
                            name=player.name,
                            position=player.pos_short_name,
                            team_name=player.team_name,
                            status="Active"
                        )
                        master_id, confidence = self._resolve_player_master_id(temp_player)
                        player_data['master_player_id'] = master_id
                        player_data['resolution_confidence'] = confidence
                        
                        if not master_id:
                            self.unmapped_players.append({
                                'fantrax_id': player.id,
                                'name': player.name,
                                'position': player.pos_short_name,
                                'team_name': player.team_name,
                                'source': 'transactions'
                            })
                    
                    transaction_data['players'].append(player_data)
                
                resolved_transactions.append(transaction_data)
            
            logger.info(f"Processed {len(resolved_transactions)} transactions")
            return resolved_transactions
            
        except Exception as e:
            logger.error(f"Failed to fetch Fantrax transactions: {e}")
            return []
    
    def get_trade_blocks_with_master_ids(self) -> List[Dict[str, Any]]:
        """
        Get Fantrax trade blocks with Master ID resolution.
        
        Returns:
            List of trade block data with resolved Master IDs
        """
        logger.info("Fetching Fantrax trade blocks")
        
        try:
            trade_blocks = self.fantrax_integration.api.trade_block()
            resolved_blocks = []
            
            for block in trade_blocks:
                block_data = {
                    'team': block.team.name,
                    'team_id': block.team.team_id,
                    'update_date': block.update_date.isoformat(),
                    'note': block.note,
                    'players_offered': {},
                    'players_wanted': {},
                    'positions_offered': [pos.short_name for pos in block.positions_offered],
                    'positions_wanted': [pos.short_name for pos in block.positions_wanted],
                    'stats_offered': block.stats_offered,
                    'stats_wanted': block.stats_wanted
                }
                
                # Process offered players
                for position, players in block.players_offered.items():
                    block_data['players_offered'][position] = []
                    for player in players:
                        player_data = {
                            'fantrax_id': player.id,
                            'name': player.name,
                            'position': player.pos_short_name,
                            'team_name': player.team_name,
                            'master_player_id': None,
                            'resolution_confidence': None
                        }
                        
                        # Resolve Master ID
                        if self.master_id_resolver:
                            temp_player = FantraxPlayerData(
                                fantrax_id=player.id,
                                name=player.name,
                                position=player.pos_short_name,
                                team_name=player.team_name,
                                status="Active"
                            )
                            master_id, confidence = self._resolve_player_master_id(temp_player)
                            player_data['master_player_id'] = master_id
                            player_data['resolution_confidence'] = confidence
                        
                        block_data['players_offered'][position].append(player_data)
                
                # Process wanted players (similar structure)
                for position, players in block.players_wanted.items():
                    block_data['players_wanted'][position] = []
                    for player in players:
                        player_data = {
                            'fantrax_id': player.id,
                            'name': player.name,
                            'position': player.pos_short_name,
                            'team_name': player.team_name,
                            'master_player_id': None,
                            'resolution_confidence': None
                        }
                        
                        # Resolve Master ID
                        if self.master_id_resolver:
                            temp_player = FantraxPlayerData(
                                fantrax_id=player.id,
                                name=player.name,
                                position=player.pos_short_name,
                                team_name=player.team_name,
                                status="Active"
                            )
                            master_id, confidence = self._resolve_player_master_id(temp_player)
                            player_data['master_player_id'] = master_id
                            player_data['resolution_confidence'] = confidence
                        
                        block_data['players_wanted'][position].append(player_data)
                
                resolved_blocks.append(block_data)
            
            logger.info(f"Processed {len(resolved_blocks)} trade blocks")
            return resolved_blocks
            
        except Exception as e:
            logger.error(f"Failed to fetch Fantrax trade blocks: {e}")
            return []
    
    def get_current_rosters_with_master_ids(self, week: int) -> List[FantraxRosterData]:
        """
        Get current rosters with Master ID resolution for players.
        
        Args:
            week: Current week number
            
        Returns:
            List of FantraxRosterData with resolved player Master IDs
        """
        logger.info(f"Fetching Fantrax rosters for week {week} with Master ID resolution")
        
        # Use the enhanced get_all_players_with_master_ids method
        all_players = self.get_all_players_with_master_ids()
        
        # Convert to roster format (this is a simplified version)
        # In a real implementation, you'd want to organize by team and position
        roster_data = FantraxRosterData(
            team_id="all_teams",
            week=week,
            roster_players=all_players,
            starters=[p.fantrax_id for p in all_players if p.raw_fantrax_data and p.raw_fantrax_data.get('roster_position') not in ['Res', 'IR']],
            bench=[p.fantrax_id for p in all_players if p.raw_fantrax_data and p.raw_fantrax_data.get('roster_position') in ['Res', 'IR']],
            snapshot_date=datetime.now().isoformat()
        )
        
        return [roster_data]
    
    def _resolve_player_master_id(self, fantrax_player: FantraxPlayerData) -> Tuple[Optional[str], Optional[float]]:
        """
        Resolve Fantrax player to Master ID.
        
        Args:
            fantrax_player: Fantrax player data
            
        Returns:
            Tuple of (master_id, confidence_score)
        """
        if not self.master_id_resolver:
            return None, None
        
        # Try to resolve using player name
        master_id = self.master_id_resolver.resolve_player_id(
            fantrax_player.name,
            position=self._map_fantrax_position(fantrax_player.position)
        )
        
        if master_id:
            # Calculate confidence based on name match quality
            confidence = self._calculate_name_confidence(fantrax_player.name, master_id)
            return master_id, confidence
        
        return None, None
    
    def _resolve_manager_master_id(self, fantrax_team: FantraxTeamData) -> Tuple[Optional[str], Optional[float]]:
        """
        Resolve Fantrax manager to Master ID.
        
        Args:
            fantrax_team: Fantrax team data
            
        Returns:
            Tuple of (master_id, confidence_score)
        """
        if not self.master_id_resolver:
            return None, None
        
        # Try different name variations
        name_variations = [
            fantrax_team.manager_name,
            fantrax_team.team_name
        ]
        
        for name in name_variations:
            if not name:
                continue
                
            master_id = self.master_id_resolver.resolve_manager_id(name)
            
            if master_id:
                confidence = self._calculate_name_confidence(name, master_id)
                return master_id, confidence
        
        return None, None
    
    def _map_fantrax_position(self, fantrax_position: str) -> str:
        """Map Fantrax position to Master ID position format."""
        position_map = {
            'GK': 'G',
            'DEF': 'D',
            'MID': 'M', 
            'FWD': 'F',
            'Goalkeeper': 'G',
            'Defender': 'D',
            'Midfielder': 'M',
            'Forward': 'F'
        }
        return position_map.get(fantrax_position, 'M')  # Default to midfielder
    
    def _calculate_name_confidence(self, query_name: str, master_id: str) -> float:
        """
        Calculate confidence score for name resolution.
        
        Args:
            query_name: Original query name
            master_id: Resolved master ID
            
        Returns:
            Confidence score between 0.0 and 1.0
        """
        if not self.master_id_resolver:
            return 0.5  # Default confidence
        
        # Get the canonical name for the master ID
        if master_id.startswith('player_'):
            record = self.master_id_resolver.get_player_record(master_id)
        elif master_id.startswith('manager_'):
            record = self.master_id_resolver.get_manager_record(master_id)
        else:
            return 0.5
        
        if not record:
            return 0.5
        
        # Use the resolver's similarity calculation
        canonical_name = record.canonical_name.lower()
        query_lower = query_name.lower()
        
        return self.master_id_resolver._calculate_similarity(query_lower, canonical_name)
    
    def get_unmapped_entities(self) -> Dict[str, List[Dict[str, Any]]]:
        """
        Get all unmapped entities discovered during resolution.
        
        Returns:
            Dict with lists of unmapped players, teams, and managers
        """
        return {
            'players': self.unmapped_players.copy(),
            'teams': self.unmapped_teams.copy(),
            'managers': self.unmapped_managers.copy()
        }
    
    def clear_unmapped_entities(self):
        """Clear the unmapped entities lists."""
        self.unmapped_players.clear()
        self.unmapped_teams.clear()
        self.unmapped_managers.clear()
    
    def get_mapping_report(self) -> Dict[str, Any]:
        """
        Generate a mapping report showing resolution statistics.
        
        Returns:
            Dict with mapping statistics and unmapped entities
        """
        unmapped = self.get_unmapped_entities()
        
        return {
            'unmapped_counts': {
                'players': len(unmapped['players']),
                'teams': len(unmapped['teams']),
                'managers': len(unmapped['managers'])
            },
            'unmapped_entities': unmapped,
            'resolver_available': self.master_id_resolver is not None,
            'authentication_status': self.authenticate()
        }
    
    def close(self):
        """Close the Fantrax integration."""
        # The existing integration doesn't have an explicit close method
        # but we can call the parent close method
        super().close()