"""
Comprehensive Fantrax API Client
Replays the same JSON calls the web app makes to https://www.fantrax.com/fxpa/req

Based on the fantrax_mini_league_data_export project plan.
"""

import json
import requests
import pandas as pd
from typing import Dict, List, Optional, Tuple, Any
from pathlib import Path
import pickle
import logging
import unicodedata
import re
# Import directly from the utils.py file
import importlib.util
from pathlib import Path

from ..unified_player_matcher import UnifiedPlayerMatcher

# Load normalize_player_name function directly
_utils_path = Path(__file__).parent.parent / 'utils.py'
_spec = importlib.util.spec_from_file_location("utils_module", _utils_path)
_utils_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_utils_module)
normalize_player_name = _utils_module.normalize_player_name

logger = logging.getLogger(__name__)


class FantraxMasterIDResolver:
    """Resolves raw Fantrax names to master ID system using aliases."""
    
    @staticmethod
    def normalize_name(name: str) -> str:
        """
        Use the existing proven normalization function from utils.py.
        
        This ensures consistency with the rest of the pipeline.
        """
        return normalize_player_name(name)
    
    def __init__(self):
        self.player_mapping = {}
        self.manager_mapping = {}
        self.team_mapping = {}
        
        # Auto-generation counters for unmapped entities
        self.next_player_id = 1001  # Start from player_1001
        self.next_manager_id = 15   # Start from manager_015 (after known managers)
        self.generated_players = {}  # Cache generated IDs
        self.generated_managers = {}  # Cache generated IDs
        
        # Track new mappings for persistence
        self.new_player_mappings = {}
        self.new_manager_mappings = {}
        
        self._load_mappings()
        self._set_next_counters()  # Set counters to avoid existing IDs
    
    def _load_mappings(self):
        """Load all mapping files into memory."""
        try:
            # Load player mapping
            player_path = Path("data/aliases/master_player_mapping.csv")
            if player_path.exists():
                df = pd.read_csv(player_path)
                # Map ALL available name aliases -> master_player_id, canonical_name
                name_columns = [
                    'fantrax_2025_name', 'fantrax_2024_name', 'fpl_2025_name', 'fpl_2024_name',
                    'canonical_name', 'draft_2025_name', 'historical_2024_name', 
                    'transfers_name', 'injuries_name', 'setpieces_name'
                ]
                
                for _, row in df.iterrows():
                    master_player_id = row['master_player_id']
                    canonical_name = row['canonical_name']
                    position = row.get('position', '')
                    real_team_code = row.get('real_team_code', '')
                    
                    player_data = {
                        'master_player_id': master_player_id,
                        'canonical_name': canonical_name,
                        'position': position,
                        'real_team_code': real_team_code
                    }
                    
                    # Add ALL name variations as aliases
                    for name_col in name_columns:
                        name = row.get(name_col)
                        if pd.notna(name) and str(name).strip():
                            # Store multiple variations for better matching
                            clean_name = str(name).strip()
                            
                            # 1. Normalized version (primary)
                            normalized_name = self.normalize_name(clean_name)
                            if normalized_name:
                                self.player_mapping[normalized_name] = player_data
                            
                            # 2. Legacy lowercase (for backward compatibility)
                            self.player_mapping[clean_name.lower()] = player_data
                            
                            # 3. Exact case (for legacy compatibility)
                            if clean_name != clean_name.lower():
                                self.player_mapping[clean_name] = player_data
                            
                            # 4. 🔥 AUTO-GENERATE SHORT NAME ALIASES
                            # For full names like "Mason Mount", also add "Mount" as an alias
                            name_parts = clean_name.split()
                            if len(name_parts) >= 2:
                                # Add last name as alias (Mount, Hudson-Odoi, etc.)
                                last_name = name_parts[-1]
                                self.player_mapping[self.normalize_name(last_name)] = player_data
                                self.player_mapping[last_name.lower()] = player_data
                                if last_name != last_name.lower():
                                    self.player_mapping[last_name] = player_data
                logger.info(f"Loaded {len(self.player_mapping)} player mappings")
                
                # Unified player matching system initialized (old debug logs removed)
            
            # Load manager mapping  
            manager_path = Path("data/aliases/master_manager_mapping.csv")
            if manager_path.exists():
                df = pd.read_csv(manager_path)
                # Map fantrax_team_name -> master_manager_id, canonical_name
                for _, row in df.iterrows():
                    master_manager_id = row['master_manager_id']
                    canonical_name = row['canonical_name']
                    
                    # Add Fantrax team name mapping
                    fantrax_team = row.get('fantrax_team_name')
                    if pd.notna(fantrax_team) and fantrax_team:
                        self.manager_mapping[fantrax_team] = {
                            'master_manager_id': master_manager_id,
                            'canonical_name': canonical_name
                        }
                    
                    # 🔥 FIX: Parse FPL aliases from league_code field
                    league_code = row.get('league_code')
                    if pd.notna(league_code) and league_code:
                        # Extract FPL team name
                        if 'FPL_TEAM:' in league_code:
                            fpl_team_part = league_code.split('FPL_TEAM:')[1].split(';')[0]
                            if fpl_team_part:
                                self.manager_mapping[fpl_team_part] = {
                                    'master_manager_id': master_manager_id,
                                    'canonical_name': canonical_name
                                }
                        
                        # Extract FPL entry ID as alias too
                        if 'FPL_ENTRY:' in league_code:
                            fpl_entry_part = league_code.split('FPL_ENTRY:')[1].split(';')[0]
                            if fpl_entry_part:
                                self.manager_mapping[fpl_entry_part] = {
                                    'master_manager_id': master_manager_id,
                                    'canonical_name': canonical_name
                                }
                logger.info(f"Loaded {len(self.manager_mapping)} manager mappings")
                
        except Exception as e:
            logger.warning(f"Could not load mapping files: {e}")
    
    def _set_next_counters(self):
        """Set next ID counters to avoid collisions with existing IDs."""
        # Find highest existing player ID
        existing_player_ids = []
        for mapping_data in self.player_mapping.values():
            player_id = mapping_data['master_player_id']
            if player_id.startswith('player_'):
                try:
                    existing_player_ids.append(int(player_id.split('_')[1]))
                except ValueError:
                    continue
        
        if existing_player_ids:
            self.next_player_id = max(existing_player_ids) + 1
            logger.info(f"Set next player ID counter to: player_{self.next_player_id:04d}")
        
        # Find highest existing manager ID
        existing_manager_ids = []
        for mapping_data in self.manager_mapping.values():
            manager_id = mapping_data['master_manager_id']
            if manager_id.startswith('manager_'):
                try:
                    existing_manager_ids.append(int(manager_id.split('_')[1]))
                except ValueError:
                    continue
        
        if existing_manager_ids:
            self.next_manager_id = max(existing_manager_ids) + 1
            logger.info(f"Set next manager ID counter to: manager_{self.next_manager_id:03d}")
    
    def resolve_player(self, fantrax_name: str, team_code: str = None) -> Dict[str, Any]:
        """Resolve player name to master ID using fuzzy matching with team context."""
        
        # Clean the name
        clean_name = str(fantrax_name).strip()
        if not clean_name or clean_name.lower() in ['unknown', 'n/a', '']:
            return {
                'master_player_id': 'unknown_player',
                'canonical_name': 'Unknown Player',
                'position': '',
                'real_team_code': ''
            }
        
        # Normalize for better matching
        normalized_name = self.normalize_name(clean_name)
        
        # 1. Try exact match first (normalized)
        if normalized_name in self.player_mapping:
            return self.player_mapping[normalized_name]
        
        # 2. Try legacy exact match (case insensitive, non-normalized)
        if clean_name.lower() in self.player_mapping:
            return self.player_mapping[clean_name.lower()]
        
        # 3. Check if we've already generated an ID for this player
        if clean_name in self.generated_players:
            return self.generated_players[clean_name]
        
        # 4. Try fuzzy matching with token analysis
        best_match = self._fuzzy_match_player(clean_name, team_code)
        if best_match:
            return best_match
        
        # 🔥 REVERSE LOOKUP: Check if this might be a variant of existing player
        reverse_match = self._find_existing_player_variant(clean_name)
        if reverse_match:
            logging.debug(f"🔄 REVERSE MATCH: '{clean_name}' → existing {reverse_match['master_player_id']} ({reverse_match['canonical_name']})")
            return reverse_match
        
        # Auto-generate new player ID
        new_player_id = f'player_{self.next_player_id:04d}'
        self.next_player_id += 1
        
        generated_player = {
            'master_player_id': new_player_id,
            'canonical_name': clean_name,
            'position': '',  # Will be filled from player data
            'real_team_code': ''  # Will be filled from player data
        }
        
        # Cache the generated ID
        self.generated_players[clean_name] = generated_player
        
        # 🔥 TRACK FOR PERSISTENCE: Add to new mappings for saving
        self.new_player_mappings[clean_name] = generated_player
        
        logger.debug(f"Auto-generated player ID: {clean_name} → {new_player_id}")
        return generated_player
    
    def _fuzzy_match_player(self, query_name: str, team_code: str = None) -> Dict[str, Any]:
        """Advanced fuzzy matching using token analysis and team context."""
        
        # Normalize query name for better matching
        normalized_query = self.normalize_name(query_name)
        query_tokens = set(normalized_query.split())
        
        candidates = []
        
        # Check all aliases in mapping
        for alias, player_data in self.player_mapping.items():
            # Normalize alias for consistent comparison
            normalized_alias = self.normalize_name(alias)
            alias_tokens = set(normalized_alias.split())
            
            # Skip if no meaningful tokens
            if not query_tokens or not alias_tokens:
                continue
            
            # Calculate different similarity scores
            scores = []
            
            # 1. Token overlap score (Jaccard similarity)
            if query_tokens and alias_tokens:
                intersection = len(query_tokens & alias_tokens)
                union = len(query_tokens | alias_tokens)
                token_score = intersection / union if union > 0 else 0
                scores.append(token_score)
            
            # 2. Substring containment score (using normalized strings)
            if normalized_query in normalized_alias or normalized_alias in normalized_query:
                containment_score = min(len(normalized_query), len(normalized_alias)) / max(len(normalized_query), len(normalized_alias))
                scores.append(containment_score)
            
            # 3. Character-level similarity (using normalized strings)
            char_score = self._simple_similarity(normalized_query, normalized_alias)
            scores.append(char_score)
            
            # Calculate average score
            avg_score = sum(scores) / len(scores) if scores else 0
            
            # Bonus for team match
            team_bonus = 0
            if team_code and player_data.get('real_team_code') == team_code:
                team_bonus = 0.15
            
            final_score = avg_score + team_bonus
            
            # Only consider candidates above minimum threshold
            if final_score >= 0.6:  # Configurable threshold
                candidates.append((player_data, final_score, alias))
        
        # Return best candidate if above stricter threshold
        if candidates:
            best_candidate = max(candidates, key=lambda x: x[1])
            player_data, score, matched_alias = best_candidate
            
            # Require higher confidence for final match
            if score >= 0.65:  # More reasonable threshold for accent differences and variations
                return player_data
        
        return None
    
    def _simple_similarity(self, s1: str, s2: str) -> float:
        """Simple character-level similarity score."""
        if not s1 or not s2:
            return 0
        
        # Simple approach: count matching characters in order
        i = j = matches = 0
        while i < len(s1) and j < len(s2):
            if s1[i] == s2[j]:
                matches += 1
                i += 1
                j += 1
            else:
                i += 1
        
        return matches / max(len(s1), len(s2))
    
    def _find_existing_player_variant(self, query_name: str) -> Dict[str, Any]:
        """Find if query_name might be a variant of an existing player."""
        normalized_query = self.normalize_name(query_name)
        
        # Check all existing players to see if query_name is contained in their name
        for alias, player_data in self.player_mapping.items():
            canonical_name = player_data['canonical_name']
            normalized_canonical = self.normalize_name(canonical_name)
            
            # Case 1: Query is a substring of canonical name (e.g., "Mount" in "Mason Mount")
            if normalized_query in normalized_canonical and len(normalized_query) >= 3:
                # Additional check: make sure it's a meaningful match (not just "an" in "Mane")
                words_canonical = normalized_canonical.split()
                words_query = normalized_query.split()
                
                # Check if query words are all found in canonical words (substring or exact)
                matches = 0
                for q_word in words_query:
                    for c_word in words_canonical:
                        if q_word == c_word or q_word in c_word or c_word in q_word:
                            matches += 1
                            break
                
                # If all query words have matches, this is likely the same player
                if matches == len(words_query):
                    logging.debug(f"🔄 VARIANT DETECTED: '{query_name}' is likely variant of '{canonical_name}'")
                    return player_data
            
            # Case 2: Canonical name is a substring of query (e.g., "Mount" in "Mason Mount Jr")
            if normalized_canonical in normalized_query and len(normalized_canonical) >= 3:
                logging.debug(f"🔄 VARIANT DETECTED: '{query_name}' extends existing '{canonical_name}'")
                return player_data
        
        return None
    
    def resolve_manager(self, fantrax_team_name: str) -> Dict[str, Any]:
        """Resolve Fantrax team name to master manager ID, auto-generating if needed."""
        
        # Clean the team name
        clean_name = str(fantrax_team_name).strip()
        if not clean_name or clean_name.lower() in ['unknown', 'n/a', '']:
            return {
                'master_manager_id': 'unknown_manager',
                'canonical_name': 'Unknown Manager'
            }
        
        # Check existing mapping first
        if clean_name in self.manager_mapping:
            return self.manager_mapping[clean_name]
        
        # Check if we've already generated an ID for this manager
        if clean_name in self.generated_managers:
            return self.generated_managers[clean_name]
        
        # Auto-generate new manager ID
        new_manager_id = f'manager_{self.next_manager_id:03d}'
        self.next_manager_id += 1
        
        generated_manager = {
            'master_manager_id': new_manager_id,
            'canonical_name': clean_name
        }
        
        # Cache the generated ID
        self.generated_managers[clean_name] = generated_manager
        
        # 🔥 TRACK FOR PERSISTENCE: Add to new mappings for saving
        self.new_manager_mappings[clean_name] = generated_manager
        
        logger.debug(f"Auto-generated manager ID: {clean_name} → {new_manager_id}")
        return generated_manager
    
    def get_player_name_by_id(self, master_player_id: str) -> str:
        """Get player name from master ID for consistent naming across all players."""
        # Check existing mapping first
        for player_name, mapping_data in self.player_mapping.items():
            if mapping_data['master_player_id'] == master_player_id:
                return player_name
        
        # 🔥 FIX: Also check newly generated players
        for player_name, mapping_data in self.generated_players.items():
            if mapping_data['master_player_id'] == master_player_id:
                return player_name
                
        return None
    
    def save_new_mappings(self):
        """Save newly generated mappings back to CSV files for future consistency."""
        
        # Save new player mappings
        if self.new_player_mappings:
            player_path = Path("data/aliases/master_player_mapping.csv")
            
            # Read existing data
            if player_path.exists():
                existing_df = pd.read_csv(player_path)
            else:
                existing_df = pd.DataFrame(columns=['fantrax_2025_name', 'master_player_id', 'canonical_name', 'position', 'real_team_code'])
            
            # Add new mappings
            new_rows = []
            for fantrax_name, mapping_data in self.new_player_mappings.items():
                new_rows.append({
                    'fantrax_2025_name': fantrax_name,
                    'master_player_id': mapping_data['master_player_id'],
                    'canonical_name': mapping_data['canonical_name'],
                    'position': mapping_data.get('position', ''),
                    'real_team_code': mapping_data.get('real_team_code', '')
                })
            
            if new_rows:
                new_df = pd.DataFrame(new_rows)
                combined_df = pd.concat([existing_df, new_df], ignore_index=True)
                combined_df.to_csv(player_path, index=False)
                logger.info(f"💾 Saved {len(new_rows)} new player mappings to {player_path}")
        
        # Save new manager mappings
        if self.new_manager_mappings:
            manager_path = Path("data/aliases/master_manager_mapping.csv")
            
            # Read existing data
            if manager_path.exists():
                existing_df = pd.read_csv(manager_path)
            else:
                existing_df = pd.DataFrame(columns=['fantrax_team_name', 'master_manager_id', 'canonical_name'])
            
            # Add new mappings
            new_rows = []
            for fantrax_team, mapping_data in self.new_manager_mappings.items():
                new_rows.append({
                    'fantrax_team_name': fantrax_team,
                    'master_manager_id': mapping_data['master_manager_id'],
                    'canonical_name': mapping_data['canonical_name']
                })
            
            if new_rows:
                new_df = pd.DataFrame(new_rows)
                combined_df = pd.concat([existing_df, new_df], ignore_index=True)
                combined_df.to_csv(manager_path, index=False)
                logger.info(f"💾 Saved {len(new_rows)} new manager mappings to {manager_path}")
        
        # Clear the tracking after saving
        self.new_player_mappings.clear()
        self.new_manager_mappings.clear()


class FantraxComprehensiveClient:
    """
    Comprehensive Fantrax client using direct /fxpa/req API calls.
    Provides much richer data than the limited fantraxapi library.
    """
    
    FXPA_URL = "https://www.fantrax.com/fxpa/req"
    
    def __init__(self, league_id: str, session: Optional[requests.Session] = None,
                 unified_player_matcher: Optional[UnifiedPlayerMatcher] = None):
        """
        Initialize comprehensive Fantrax client with unified player matching.
        
        Args:
            league_id: Your Fantrax league ID
            session: Requests session with cookies (will load from file if None)
            unified_player_matcher: Unified player matcher for cross-source matching
        """
        self.league_id = league_id
        self.session = session or self._load_session()
        self.unified_player_matcher = unified_player_matcher
        
        # Seed unified player matcher with Fantrax players if provided
        if self.unified_player_matcher:
            self._seed_fantrax_players()
    
    def _seed_fantrax_players(self) -> None:
        """Seed the unified player matcher with Fantrax player universe."""
        try:
            logger.info("🌱 Seeding unified player matcher with Fantrax player universe...")
            
            # Create temporary extractor to access FULL player universe (not just rosters)
            temp_extractor = FantraxExtractors(self)
            logger.info("Attempting to extract FULL player data for seeding (not just rosters)...")
            players_data = temp_extractor.get_players(cut="YTD")  # Get ALL players, not just rostered
            logger.info(f"Player extraction result: {len(players_data)} rows, {list(players_data.columns) if not players_data.empty else 'EMPTY'}")
            
            if players_data.empty:
                logger.warning("No player data for seeding")
                return
            
            logger.info(f"Processing {len(players_data)} player records for seeding...")
            
            # Check available fields from first few rows
            if not players_data.empty:
                sample_fields = list(players_data.columns)
                logger.info(f"Available player fields: {sample_fields[:10]}...")  # Show first 10 fields
            
            processed_count = 0
            # Add each Fantrax player to unified matcher
            for _, player_row in players_data.iterrows():
                # Use optimal name source (prefer full name over short name)
                fx_full_name = player_row.get('name', '')  # Could be full or short
                fx_short_name = player_row.get('shortName', '') or player_row.get('short_name', '')
                fx_id = player_row.get('playerId', '') or player_row.get('player_id', '') or player_row.get('scorerId', '')
                team_name = player_row.get('team_name', '') or player_row.get('teamName', '')
                
                # Choose best available name (prefer longer/more complete name)
                if len(fx_full_name) > len(fx_short_name):
                    primary_name = fx_full_name
                else:
                    primary_name = fx_short_name or fx_full_name
                
                # Debug only first few players
                if processed_count < 3:
                    logger.info(f"Sample player {processed_count}: full='{fx_full_name}', short='{fx_short_name}', chosen='{primary_name}', team='{team_name}'")
                
                if primary_name:  # Only process if we have a name
                    # Add to unified matcher
                    master_id = self.unified_player_matcher.add_or_update_player(
                        name=primary_name,
                        fx_id=str(fx_id) if fx_id else "",
                        fx_name=primary_name,
                        team=team_name,
                        source='fantrax'
                    )
                    processed_count += 1
            
            stats = self.unified_player_matcher.get_stats()
            logger.info(f"✅ Seeded {stats['fx_players']} Fantrax players into unified matcher")
            
        except Exception as e:
            logger.error(f"Error seeding Fantrax rosters: {e}")
        
    def _load_session(self) -> requests.Session:
        """Load session with cookies from fantrax_cookies.pkl"""
        session = requests.Session()
        
        cookie_file = Path("data/fantrax_cookies.pkl")
        if cookie_file.exists():
            try:
                with open(cookie_file, "rb") as f:
                    cookies = pickle.load(f)
                
                if cookies:
                    for cookie in cookies:
                        session.cookies.set(
                            name=cookie["name"],
                            value=cookie["value"],
                            domain=cookie.get("domain"),
                            path=cookie.get("path", "/")
                        )
                    logger.info(f"Loaded {len(cookies)} Fantrax session cookies")
                else:
                    logger.warning("No cookies found in fantrax_cookies.pkl")
            except Exception as e:
                logger.error(f"Could not load Fantrax cookies: {e}")
        else:
            logger.warning("fantrax_cookies.pkl not found - may need authentication")
            
        return session
    
    def post(self, method: str, data: dict) -> dict:
        """
        Core POST method to Fantrax /fxpa/req endpoint.
        
        Args:
            method: Fantrax API method name (e.g., 'getPlayerStats')
            data: Method-specific data payload
            
        Returns:
            Response data dict
        """
        payload = {
            "msgs": [{
                "method": method, 
                "data": {"leagueId": self.league_id, **(data or {})}
            }]
        }
        
        try:
            response = self.session.post(
                self.FXPA_URL, 
                params={"leagueId": self.league_id}, 
                json=payload,
                timeout=30
            )
            
            response.raise_for_status()
            result = response.json()
            
            if "pageError" in result:
                raise RuntimeError(f"Fantrax API error: {json.dumps(result)[:600]}")
                
            return result["responses"][0]["data"]
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Fantrax API request failed: {e}")
            raise
        except (KeyError, IndexError) as e:
            logger.error(f"Fantrax API response format error: {e}")
            raise
    
    def to_dataframe(self, response: dict) -> pd.DataFrame:
        """
        Universal table normalizer for Fantrax table responses.
        Converts Fantrax table format to pandas DataFrame.
        
        Args:
            response: Fantrax API response containing table data
            
        Returns:
            Normalized DataFrame
        """
        # Handle different response formats
        
        # Format 1: Standard table format (standings, roster, etc.)
        table = response.get("table")
        if not table and "tableList" in response:
            table_list = response["tableList"]
            table = table_list[0] if table_list else {}
        
        if table:
            # Extract headers
            header = table.get("header", {}).get("cells", [])
            columns = []
            for i, cell in enumerate(header):
                col_name = cell.get("label") or cell.get("key") or f"col_{i}"
                columns.append(col_name)
            
            # Extract rows
            rows = []
            for row in table.get("rows", []):
                cells = row.get("cells", [])
                row_data = []
                for i in range(len(columns)):
                    if i < len(cells):
                        content = cells[i].get("content", "")
                        # Handle tooltip data if present
                        tooltip = cells[i].get("toolTip")
                        if tooltip and tooltip != content:
                            content = f"{content} ({tooltip})"
                        row_data.append(content)
                    else:
                        row_data.append("")
                rows.append(row_data)
            
            df = pd.DataFrame(rows, columns=columns)
            logger.info(f"Normalized standard table to DataFrame: {len(df)} rows × {len(df.columns)} columns")
            return df
        
        # Format 2: statsTable format (player stats)
        stats_table = response.get("statsTable", [])
        if stats_table:
            # Get headers from tableHeader
            table_header = response.get("tableHeader", {}).get("cells", [])
            columns = []
            for i, cell in enumerate(table_header):
                # 🔥 IMPROVED HEADER PARSING: Use multiple fallback options
                col_name = (
                    cell.get("key") or           # Primary: key field
                    cell.get("shortName") or     # Secondary: shortName 
                    cell.get("label") or         # Tertiary: label
                    cell.get("name") or          # Quaternary: full name
                    f"col_{i}"                   # Fallback: generic name
                )
                # Clean up column names (remove HTML, special chars)
                col_name = col_name.replace('/', '_per_').replace('%', 'pct').replace('+', 'plus').replace('-', 'minus')
                columns.append(col_name)
            
            # Extract rows from statsTable
            rows = []
            for row in stats_table:
                cells = row.get("cells", [])
                row_data = []
                for i in range(len(columns)):
                    if i < len(cells):
                        content = cells[i].get("content", "")
                        # Handle tooltip data if present
                        tooltip = cells[i].get("toolTip")
                        if tooltip and tooltip != content:
                            content = f"{content} ({tooltip})"
                        row_data.append(content)
                    else:
                        row_data.append("")
                rows.append(row_data)
            
            df = pd.DataFrame(rows, columns=columns)
            logger.info(f"Normalized statsTable to DataFrame: {len(df)} rows × {len(df.columns)} columns")
            return df
        
        # Format 3: tables format (roster data with multiple tables)
        tables = response.get("tables", [])
        if tables:
            # Combine all tables into one DataFrame
            all_dfs = []
            
            for table_idx, table in enumerate(tables):
                # Get headers from this table
                table_header = table.get("header", {}).get("cells", [])
                columns = []
                for i, cell in enumerate(table_header):
                    # 🔥 IMPROVED HEADER PARSING: Use multiple fallback options
                    col_name = (
                        cell.get("key") or           # Primary: key field
                        cell.get("shortName") or     # Secondary: shortName 
                        cell.get("label") or         # Tertiary: label
                        cell.get("name") or          # Quaternary: full name
                        f"col_{i}"                   # Fallback: generic name
                    )
                    # Clean up column names (remove HTML, special chars)
                    col_name = col_name.replace('/', '_per_').replace('%', 'pct').replace('+', 'plus').replace('-', 'minus')
                    columns.append(col_name)
                
                # Extract rows from this table
                rows = []
                table_rows = table.get("rows", [])
                for row in table_rows:
                    cells = row.get("cells", [])
                    row_data = []
                    
                    # Add player info from scorer
                    scorer = row.get("scorer", {})
                    player_name = scorer.get("name", "Unknown")
                    player_id = scorer.get("scorerId", "")
                    team_name = scorer.get("teamName", "")
                    
                    for i in range(len(columns)):
                        if i < len(cells):
                            content = cells[i].get("content", "")
                            # Handle HTML and special formatting
                            if "<br/>" in content:
                                content = content.replace("<br/>", " ")
                            row_data.append(content)
                        else:
                            row_data.append("")
                    
                    # Add metadata columns (🔥 FIXED: Include position)
                    scorer = row.get("scorer", {})
                    position = scorer.get("posShortNames", "")  # 🔥 FIXED: Extract position from raw scorer
                    row_data.extend([player_name, player_id, team_name, table_idx, position])
                    rows.append(row_data)
                
                # Add metadata columns to headers (🔥 FIXED: Include position)
                extended_columns = columns + ["player_name", "player_id", "real_team", "table_group", "position"]
                
                if rows:
                    table_df = pd.DataFrame(rows, columns=extended_columns)
                    all_dfs.append(table_df)
            
            if all_dfs:
                combined_df = pd.concat(all_dfs, ignore_index=True, sort=False)
                logger.info(f"Normalized tables format to DataFrame: {len(combined_df)} rows × {len(combined_df.columns)} columns")
                return combined_df
        
        # No recognizable table format found
        logger.warning("No table, statsTable, or tables found in response")
        return pd.DataFrame()


class FantraxCuts:
    """Helper class to build cut dictionaries for different data types and time periods."""
    
    @staticmethod
    def players_cut(cut: str, period: Optional[int] = None, dates: Optional[Tuple[str, str]] = None, 
                   point_in_time: bool = True) -> dict:
        """
        Build players cut for YTD or gameweek data.
        
        Args:
            cut: 'YTD' or 'GW'
            period: Gameweek number (required for GW)
            dates: Optional (start_date, end_date) tuple
            point_in_time: For GW cuts - True=PERIOD_ONLY (gameweek X only), False=FROM_SEASON_START (cumulative through gameweek X)
            
        Returns:
            Cut dictionary for getPlayerStats
        """
        if cut.upper() == "YTD":
            return {
                "seasonOrProjection": "SEASON_925_YEAR_TO_DATE",
                "timeframeTypeCode": "YEAR_TO_DATE"
            }
        elif cut.upper() == "GW":
            if period is None:
                raise ValueError("period is required for GW cut")
            
            # 🔥 TWO GW MODES: point-in-time vs cumulative
            time_start_type = "PERIOD_ONLY" if point_in_time else "FROM_SEASON_START"
            
            result = {
                "seasonOrProjection": "SEASON_925_BY_PERIOD",
                "timeframeTypeCode": "BY_PERIOD",
                "transactionPeriod": int(period),
                "timeStartType": time_start_type,
                "scoringCategoryType": "5"
            }
            
            # Only add dates if explicitly provided
            if dates:
                result.update({"startDate": dates[0], "endDate": dates[1]})
            
            return result
        else:
            raise ValueError("cut must be 'YTD' or 'GW'")
    
    @staticmethod
    def roster_cut(cut: str, period: Optional[int] = None, dates: Optional[Tuple[str, str]] = None, point_in_time: bool = True) -> dict:
        """
        Build roster cut for YTD or gameweek data.
        
        Args:
            cut: 'YTD' or 'GW'
            period: Gameweek number (required for GW)
            dates: Optional (start_date, end_date) tuple
            point_in_time: For GW cuts - True=PERIOD_ONLY (gameweek X only), False=FROM_SEASON_START (cumulative)
            
        Returns:
            Cut dictionary for getTeamRosterInfo
        """
        if cut.upper() == "YTD":
            return {"timeframeTypeCode": "YEAR_TO_DATE"}
        elif cut.upper() == "GW":
            if period is None:
                raise ValueError("period is required for GW cut")
            
            # 🔥 FIXED: Add point-in-time support for roster cuts to match player cuts
            time_start_type = "PERIOD_ONLY" if point_in_time else "FROM_SEASON_START"
            
            result = {
                "timeframeTypeCode": "BY_PERIOD",
                "period": int(period),
                "scoringPeriod": int(period),
                "timeStartType": time_start_type  # 🔥 FIXED: Add missing time start type
            }
            if dates:
                result.update({"startDate": dates[0], "endDate": dates[1]})
            return result
        else:
            raise ValueError("cut must be 'YTD' or 'GW'")
    
    @staticmethod
    def standings_cut(cut: str, period: Optional[int] = None) -> dict:
        """
        Build standings cut for YTD or gameweek data.
        
        Args:
            cut: 'YTD' or 'GW'
            period: Gameweek number (required for GW)
            
        Returns:
            Cut dictionary for getStandings
        """
        if cut.upper() == "YTD":
            return {"timeframeType": "YEAR_TO_DATE"}
        elif cut.upper() == "GW":
            if period is None:
                raise ValueError("period is required for GW cut")
            return {
                "period": int(period),
                "timeframeType": "BY_PERIOD",
                "timeStartType": "FROM_SEASON_START"
            }
        else:
            raise ValueError("cut must be 'YTD' or 'GW'")


class FantraxExtractors:
    """High-level extractors for different Fantrax data types."""
    
    def __init__(self, client: FantraxComprehensiveClient):
        self.client = client
        self.unified_player_matcher = client.unified_player_matcher  # 🔥 Unified matcher
        self.id_resolver = FantraxMasterIDResolver()  # 🔥 Keep for manager resolution only
    
    def get_players(self, cut: str = "YTD", period: Optional[int] = None, 
                   filters: Optional[dict] = None, max_pages: int = 10,
                   point_in_time: bool = True) -> pd.DataFrame:
        """
        Get comprehensive player data.
        
        Args:
            cut: 'YTD' or 'GW'
            period: Gameweek number (for GW cut)
            filters: Additional filters (position, team, etc.)
            max_pages: Maximum pages to fetch
            point_in_time: For GW cuts - True=gameweek only, False=cumulative through gameweek
            
        Returns:
            DataFrame with all player data
        """
        base_filters = {
            "statusOrTeamFilter": "ALL",           # 🔥 FIXED: Get ALL players (rostered + available)
            "positionOrGroup": "ALL", 
            "view": "STATS",
            "sortType": "SCORE",                   
            "maxResultsPerPage": 1000,             # High limit to get all ~622 players
            "transactionPeriod": 1,
            "miscDisplayType": 1,
            "schedulePageAdj": 0,
            "searchName": ""
        }
        
        if filters:
            base_filters.update(filters)
        
        # Add temporal cut
        cut_data = FantraxCuts.players_cut(cut, period, point_in_time=point_in_time)
        data = {**base_filters, **cut_data}
        
        # 🔥 SINGLE CALL: API ignores pagination anyway, just get all data
        try:
            response = self.client.post("getPlayerStats", data)
            df = self.client.to_dataframe(response)
            
            if df.empty:
                logger.warning("No player data retrieved")
                return pd.DataFrame()
            
            # 🔥 RESOLVE MASTER IDs: Add master player IDs using actual player names  
            self._add_master_player_ids_from_raw_response(df, [response])
            
            pagination_info = response.get("paginatedResultSet", {})
            total_results = pagination_info.get("totalNumResults", len(df))
            
            logger.info(f"Retrieved {len(df)} players ({cut} cut) with master ID resolution (API reports {total_results} total)")
            return df
            
        except Exception as e:
            logger.error(f"Error fetching players: {e}")
            return pd.DataFrame()
    

    
    def get_roster(self, team_id: str, cut: str = "YTD", 
                  period: Optional[int] = None) -> pd.DataFrame:
        """
        Get roster data for a specific team.
        
        Args:
            team_id: Team ID
            cut: 'YTD' or 'GW'
            period: Gameweek number (for GW cut)
            
        Returns:
            DataFrame with team roster data
        """
        base_data = {"view": "STATS", "teamId": team_id}
        cut_data = FantraxCuts.roster_cut(cut, period)
        data = {**base_data, **cut_data}
        
        try:
            response = self.client.post("getTeamRosterInfo", data)
            df = self.client.to_dataframe(response)
            
            # Add metadata
            if not df.empty:
                df["team_id"] = team_id
                df["cut"] = cut
                if period:
                    df["period"] = period
            
            logger.info(f"Retrieved roster for team {team_id}: {len(df)} players")
            return df
            
        except Exception as e:
            logger.error(f"Error fetching roster for team {team_id}: {e}")
            return pd.DataFrame()
    
    def get_standings(self, cut: str = "YTD", period: Optional[int] = None) -> pd.DataFrame:
        """
        Get league standings.
        
        Args:
            cut: 'YTD' or 'GW'
            period: Gameweek number (for GW cut)
            
        Returns:
            DataFrame with standings data
        """
        cut_data = FantraxCuts.standings_cut(cut, period)
        
        try:
            response = self.client.post("getStandings", cut_data)
            df = self.client.to_dataframe(response)
            
            # 🔥 SPECIAL HANDLING: Extract team names from fixedCells (missing from to_dataframe)
            if not df.empty and 'tableList' in response and response['tableList']:
                table = response['tableList'][0]
                if 'rows' in table:
                    team_names = []
                    team_ids = []
                    
                    for row in table['rows']:
                        if 'fixedCells' in row and len(row['fixedCells']) > 1:
                            # Team name is in fixedCells[1].content
                            team_name = row['fixedCells'][1].get('content', 'Unknown')
                            team_id = row['fixedCells'][1].get('teamId', '')
                            team_names.append(team_name)
                            team_ids.append(team_id)
                        else:
                            team_names.append('Unknown')
                            team_ids.append('')
                    
                    # Add team identity columns
                    df['team_name'] = team_names[:len(df)]
                    df['team_id'] = team_ids[:len(df)]
            
            # Add metadata
            if not df.empty:
                df["cut"] = cut
                if period:
                    df["period"] = period
                
                # 🔥 RESOLVE MASTER IDs: Add master manager IDs for team names  
                if 'team_name' in df.columns:
                    self._add_master_manager_ids(df, 'team_name')
            
            logger.info(f"Retrieved standings ({cut} cut): {len(df)} teams with master ID resolution")
            return df
            
        except Exception as e:
            logger.error(f"Error fetching standings: {e}")
            return pd.DataFrame()
    
    def get_schedule(self) -> pd.DataFrame:
        """
        Get period schedule (gameweek dates).
        
        Returns:
            DataFrame with period schedule
        """
        try:
            response = self.client.post("getStandings", {"view": "SCHEDULE"})
            df = self.client.to_dataframe(response)
            
            logger.info(f"Retrieved schedule: {len(df)} periods")
            return df
            
        except Exception as e:
            logger.error(f"Error fetching schedule: {e}")
            return pd.DataFrame()
    
    def get_all_team_rosters(self, cut: str = "YTD", period: Optional[int] = None, point_in_time: bool = True) -> pd.DataFrame:
        """
        🔥 FIXED: Get roster data for all teams using proper team ID extraction.
        
        Args:
            cut: 'YTD' or 'GW'
            period: Gameweek number (for GW cut)
            
        Returns:
            DataFrame with all team roster data combined
        """
        # Get team IDs from standings response (fantasyTeamInfo)
        try:
            standings_response = self.client.post('getStandings', {
                'statusOrTeamFilter': 'ALL',
                'view': 'STATS'
            })
            
            if 'fantasyTeamInfo' not in standings_response:
                logger.error("No fantasyTeamInfo found in standings response")
                return pd.DataFrame()
            
            team_info = standings_response['fantasyTeamInfo']
            # Filter out system entries (like '-3')
            team_ids = [tid for tid in team_info.keys() if not tid.startswith('-')]
            logger.info(f"Found {len(team_ids)} teams for roster extraction")
            
        except Exception as e:
            logger.error(f"Could not get team IDs from standings: {e}")
            return pd.DataFrame()
        
        # Get roster for each team
        all_rosters = []
        for i, team_id in enumerate(team_ids):
            try:
                team_name = team_info[team_id]['name']
                logger.info(f"Getting roster for team {i+1}/{len(team_ids)}: {team_name} ({team_id})")
                
                # 🔥 FIX: Add temporal cut parameters for proper YTD/GW support
                roster_params = {
                    'teamId': team_id,
                    'view': 'STATS'
                }
                
                # Add temporal cut using the same logic as players endpoint
                cut_params = FantraxCuts.roster_cut(cut, period, point_in_time=point_in_time)  # 🔥 FIXED: Pass point_in_time parameter
                roster_params.update(cut_params)
                
                roster_response = self.client.post('getTeamRosterInfo', roster_params)
                
                # Use our updated normalizer that handles 'tables' format
                roster_df = self.client.to_dataframe(roster_response)
                
                if not roster_df.empty:
                    # Add team metadata
                    roster_df['fantrax_team_id'] = team_id
                    roster_df['fantrax_team_name'] = team_name
                    roster_df['cut_type'] = cut
                    if period:
                        roster_df['period'] = period
                    
                    all_rosters.append(roster_df)
                    logger.info(f"✅ Retrieved roster for {team_name}: {len(roster_df)} players")
                else:
                    logger.warning(f"⚠️  Empty roster data for {team_name}")
                    
            except Exception as e:
                logger.warning(f"❌ Could not get roster for team {team_id}: {e}")
                continue
        
        if all_rosters:
            combined = pd.concat(all_rosters, ignore_index=True)
            
            # 🔥 RESOLVE IDs: Add master player and manager IDs
            self._add_master_player_ids(combined)
            self._add_master_manager_ids(combined, 'fantrax_team_name')
            
            logger.info(f"🚀 ROSTER SUCCESS: Combined {len(combined)} total player-team records from {len(all_rosters)} teams with ID resolution")
            return combined
        else:
            logger.warning("No roster data retrieved from any team")
            return pd.DataFrame()
    
    def get_draft_results(self) -> pd.DataFrame:
        """
        Get draft results with proper draft pick extraction.
        
        Returns:
            DataFrame with individual draft picks
        """
        try:
            response = self.client.post("getDraftResults", {})
            
            # 🔥 FIX: Extract individual draft picks from nested structure
            if "draftPicksOrdered" in response and "scorers" in response and "fantasyTeamsOrdered" in response:
                draft_picks = response["draftPicksOrdered"]
                scorers = {scorer["scorerId"]: scorer for scorer in response["scorers"]}
                teams = {team["id"]: team for team in response["fantasyTeamsOrdered"]}
                
                # Build proper draft picks DataFrame
                draft_rows = []
                for pick in draft_picks:
                    # Get player info from scorers
                    scorer_id = pick.get("scorerId", "")
                    scorer = scorers.get(scorer_id, {})
                    
                    # Get team info 
                    team_id = pick.get("teamId", "")
                    team = teams.get(team_id, {})
                    
                    draft_row = {
                        # Draft context (from draftPicksOrdered)
                        "round": pick.get("round"),
                        "pickNumber": pick.get("pickNumber"), 
                        "modifiedDate": pick.get("modifiedDate"),
                        "teamId": team_id,
                        "scorerId": scorer_id,
                        
                        # Player info (from scorers)
                        "name": scorer.get("name", ""),
                        "shortName": scorer.get("shortName", ""),
                        "teamName": scorer.get("teamName", ""),
                        "posShortNames": scorer.get("posShortNames", ""),
                        
                        # Team info (from fantasyTeamsOrdered)
                        "fantasyTeamName": team.get("name", ""),
                        "fantasyTeamShortName": team.get("shortName", "")
                    }
                    draft_rows.append(draft_row)
                
                df = pd.DataFrame(draft_rows)
                
                # 🔥 ADD MASTER ID RESOLUTION
                if not df.empty:
                    self._add_draft_master_ids(df)
                
                logger.info(f"Retrieved draft results (extracted): {len(df)} individual picks")
                return df
            
            # Fallback to generic method
            df = self.client.to_dataframe(response)
            logger.info(f"Retrieved draft results (fallback): {len(df)} records")
            return df
            
        except Exception as e:
            logger.error(f"Error fetching draft results: {e}")
            return pd.DataFrame()
    
    def get_transactions(self, max_pages: int = 5) -> pd.DataFrame:
        """
        Get transaction history with proper field extraction.
        Now includes BOTH claims/drops AND trades!
        
        Args:
            max_pages: Maximum pages to fetch
            
        Returns:
            DataFrame with transactions including player names and metadata
        """
        # 🔥 NEW: Fetch both CLAIM_DROP and TRADE views
        all_frames = []
        
        for view_type in ["CLAIM_DROP", "TRADE"]:
            base_data = {
                "view": view_type,
                "includeDeleted": False,
                "executedOnly": True,
                "maxResultsPerPage": 250
            }
            
            frames = []
            page = 1
            
            while page <= max_pages:
                try:
                    data = {**base_data, "pageNumber": page}
                    response = self.client.post("getTransactionDetailsHistory", data)
                    
                    # 🔥 FIX: Extract transaction data with proper field mapping
                    df = self._extract_transaction_data(response)
                    
                    if df.empty:
                        break
                        
                    frames.append(df)
                    
                    # Check if we've reached the end
                    table_info = response.get("table", {})
                    total = table_info.get("total")
                    if total and page * 250 >= int(total):
                        break
                    if len(df) < 250:  # Less than page size = last page
                        break
                        
                    page += 1
                    
                except Exception as e:
                    logger.error(f"Error fetching {view_type} transactions page {page}: {e}")
                    break
            
            # Combine pages for this view type
            if frames:
                view_df = pd.concat(frames, ignore_index=True)
                all_frames.append(view_df)
                logger.info(f"Fetched {len(view_df)} {view_type} transactions")
        
        # 🔥 NEW: Combine both CLAIM_DROP and TRADE results
        if all_frames:
            result = pd.concat(all_frames, ignore_index=True)
            logger.info(f"Total transactions fetched: {len(result)} (CLAIM_DROP + TRADE)")
            
            # 🔥 ADD MASTER ID RESOLUTION
            if not result.empty:
                self._add_transaction_master_ids(result)
            
            logger.info(f"Retrieved transactions: {len(result)} records")
            return result
        else:
            logger.warning("No transaction data retrieved")
            return pd.DataFrame()
    
    def get_live_scoring(self) -> tuple[pd.DataFrame, dict]:
        """
        Get live scoring/matchup data.
        
        Returns:
            Tuple of (DataFrame if table present, raw response dict)
        """
        base_data = {
            "sppId": "-1",
            "mobileMatchupView": True,
            "newView": True
        }
        
        try:
            response = self.client.post("getLiveScoringStats", base_data)
            
            # Try to normalize table if present
            df = self.client.to_dataframe(response)
            
            logger.info(f"Retrieved live scoring - DataFrame: {len(df)} rows, Raw keys: {list(response.keys())[:10]}")
            
            return df, response
            
        except Exception as e:
            logger.error(f"Error fetching live scoring: {e}")
            return pd.DataFrame(), {}
    
    def _add_master_player_ids_from_raw_response(self, df: pd.DataFrame, raw_responses: list) -> None:
        """Add master player IDs using actual player names from raw statsTable responses."""
        if df.empty or not raw_responses:
            return
            
        # Initialize new columns
        df['master_player_id'] = ''
        df['canonical_name'] = '' 
        df['resolved_position'] = ''
        df['resolved_real_team'] = ''
        
        # Extract player names from raw responses
        all_player_data = []
        for response in raw_responses:
            stats_table = response.get('statsTable', [])
            for entry in stats_table:
                scorer = entry.get('scorer', {})
                if 'name' in scorer:
                    # 🔥 CLEAN INGESTION: Prioritize full names, use consistent normalization
                    full_name = scorer.get('name', '').strip()
                    short_name = scorer.get('shortName', '').strip()
                    
                    # Choose best available name (prefer full over short)
                    primary_name = full_name if full_name else short_name
                    
                    all_player_data.append({
                        'player_name': primary_name,  # Use best available name
                        'short_name': short_name,
                        'real_team': scorer.get('teamName', ''),
                        'position': scorer.get('posShortNames', ''),
                        'scorer_id': scorer.get('scorerId', '')
                    })
        
        logger.info(f"Extracted {len(all_player_data)} player records from raw responses")
        
        # Resolve master IDs for each DataFrame row with corresponding player data
        resolved_count = 0
        total_count = min(len(df), len(all_player_data))
        
        for i in range(total_count):
            player_data = all_player_data[i]
            player_name = player_data['player_name']
            
            if player_name and self.unified_player_matcher:
                # Resolve using unified player matcher
                team_name = player_data.get('real_team', '')
                scorer_id = player_data.get('scorer_id', '')
                
                master_id = self.unified_player_matcher.add_or_update_player(
                    name=player_name,
                    fx_id=str(scorer_id) if scorer_id else "",
                    fx_name=player_name,
                    team=team_name,
                    source='fantrax'
                )
                
                df.at[i, 'master_player_id'] = master_id
                df.at[i, 'canonical_name'] = player_name  # Use Fantrax name as canonical for now
                df.at[i, 'resolved_position'] = player_data['position']
                df.at[i, 'resolved_real_team'] = player_data['real_team']
                resolved_count += 1
        
        logger.info(f"Player ID resolution from raw response: {resolved_count}/{len(df)} DataFrame rows, {len(all_player_data)} total player records")
    
    def _add_master_player_ids(self, df: pd.DataFrame) -> None:
        """Add master player ID columns to DataFrame in-place."""
        if df.empty:
            return
            
        # Initialize new columns
        df['master_player_id'] = ''
        df['canonical_name'] = '' 
        df['resolved_position'] = ''
        df['resolved_real_team'] = ''
        
        # Resolve each player (look for player name in 'status' column or other name fields)
        for idx, row in df.iterrows():
            # Try to extract player name from various fields
            player_name = None
            
            # 🔥 OPTIMAL INGESTION: Use scorer.name as primary (matches endpoint documentation)
            name_candidates = []
            
            # Priority 1: scorer.name (full player name from Fantrax API - OPTIMAL)
            if 'name' in row and pd.notna(row['name']):
                candidate = str(row['name']).strip()
                if candidate and len(candidate) > 1:  # Valid name
                    name_candidates.append((candidate, 'optimal'))
            
            # Priority 2: player_name (preprocessed full name - GOOD)
            elif 'player_name' in row and pd.notna(row['player_name']):
                candidate = str(row['player_name']).strip()
                if candidate and len(candidate.split()) >= 2:  # Likely full name
                    name_candidates.append((candidate, 'good'))
            
            # Priority 3: short_name (fallback for aliases - ACCEPTABLE)
            elif 'short_name' in row and pd.notna(row['short_name']):
                candidate = str(row['short_name']).strip()
                if candidate:
                    name_candidates.append((candidate, 'short'))
            
            # Priority 4: status field cleanup (last resort - SUBOPTIMAL)
            elif 'status' in row and pd.notna(row['status']):
                raw_name = str(row['status'])
                # Clean up HTML and extract name (status field has format like "Hospital (HospitalFC)")
                if '(' in raw_name:
                    candidate = raw_name.split('(')[0].strip()
                else:
                    candidate = raw_name.strip()
                if candidate and not candidate.lower() in ['fa', 'free agent', 'waiver', 'waivers']:
                    name_candidates.append((candidate, 'fallback'))
            
            # Use best available name
            if name_candidates:
                player_name = name_candidates[0][0]  # First candidate is highest priority
            else:
                player_name = None
            
            if player_name and self.unified_player_matcher:
                # Resolve using unified player matcher
                team_name = row.get('real_team', '')
                
                master_id = self.unified_player_matcher.add_or_update_player(
                    name=player_name,
                    fx_name=player_name,
                    team=team_name,
                    source='fantrax'
                )
                
                df.at[idx, 'master_player_id'] = master_id
                df.at[idx, 'canonical_name'] = player_name
                df.at[idx, 'resolved_position'] = ''  # Not available in this context
                df.at[idx, 'resolved_real_team'] = team_name
        
        resolved_count = len(df[df['master_player_id'].str.startswith('player_')])
        total_count = len(df)
        logger.info(f"Player ID resolution: {resolved_count}/{total_count} players resolved to master IDs")
    
    def _add_master_manager_ids(self, df: pd.DataFrame, team_name_column: str = 'fantrax_team_name') -> None:
        """Add master manager ID columns to DataFrame in-place."""
        if df.empty or team_name_column not in df.columns:
            return
            
        # Initialize new columns
        df['master_manager_id'] = ''
        df['canonical_manager_name'] = ''
        
        # Resolve each team/manager
        for idx, row in df.iterrows():
            team_name = row[team_name_column] 
            if pd.notna(team_name) and team_name:
                resolved = self.id_resolver.resolve_manager(str(team_name))
                df.at[idx, 'master_manager_id'] = resolved['master_manager_id']
                df.at[idx, 'canonical_manager_name'] = resolved['canonical_name']
        
        resolved_count = len(df[df['master_manager_id'].str.startswith('manager_')])
        total_count = len(df)
        logger.info(f"Manager ID resolution: {resolved_count}/{total_count} managers resolved to master IDs")

    def get_live_scoring_with_matchups(self, period: int = 2) -> pd.DataFrame:
        """
        Get live scoring data WITH matchup information using mobileMatchupView=true
        
        This unlocks the H2H matchup data that we discovered!
        
        Args:
            period: Gameweek number
            
        Returns:
            DataFrame with matchup data and live scoring
        """
        logger.info(f"🎯 Getting live scoring WITH matchups for period {period}...")
        
        response = self.client.post('getLiveScoringStats', {
            'sppId': '-1',
            'mobileMatchupView': True,
            'newView': True,
            'period': period
        })
        
        # Process the rich matchup data
        matchup_data = []
        
        # Extract matchups (the key discovery!)
        matchups = response.get('matchups', [])
        fantasy_teams = response.get('fantasyTeams', [])
        
        logger.info(f"🎯 Found {len(matchups)} matchups and {len(fantasy_teams)} fantasy teams")
        
        # Create team lookup
        team_lookup = {team['id']: team['name'] for team in fantasy_teams}
        
        # Process each matchup
        for i, matchup_string in enumerate(matchups):
            if isinstance(matchup_string, str) and '_' in matchup_string:
                team1_id, team2_id = matchup_string.split('_')
                
                matchup_record = {
                    'matchup_id': i + 1,
                    'period': period,
                    'team1_id': team1_id,
                    'team2_id': team2_id,
                    'team1_name': team_lookup.get(team1_id, 'Unknown'),
                    'team2_name': team_lookup.get(team2_id, 'Unknown'),
                    'matchup_string': matchup_string
                }
                
                matchup_data.append(matchup_record)
        
        # Convert to DataFrame
        df = pd.DataFrame(matchup_data)
        
        # Add fantasy teams data as separate rows
        teams_data = []
        for team in fantasy_teams:
            team_record = {
                'team_id': team.get('id'),
                'team_name': team.get('name'),
                'short_name': team.get('shortName'),
                'logo_url': team.get('logoUrl128'),
                'period': period
            }
            teams_data.append(team_record)
        
        teams_df = pd.DataFrame(teams_data)
        
        # Store raw response for additional processing
        df.attrs['raw_response'] = response
        df.attrs['fantasy_teams'] = teams_df
        
        logger.info(f"✅ Live scoring with matchups retrieved: {len(df)} matchups, {len(teams_df)} teams")
        return df

    def _extract_transaction_data(self, response: dict) -> pd.DataFrame:
        """
        Extract transaction data from response with proper field mapping.
        
        Args:
            response: Raw transaction API response
            
        Returns:
            DataFrame with properly extracted transaction data
        """
        if "table" not in response or "rows" not in response["table"]:
            return pd.DataFrame()
        
        transaction_rows = []
        for row in response["table"]["rows"]:
            # Extract player info (from scorer)
            scorer = row.get("scorer", {})
            player_name = scorer.get("name", "")
            scorer_id = scorer.get("scorerId", "")
            real_team = scorer.get("teamName", "")
            position = scorer.get("posShortNames", "")
            
            # Extract transaction metadata
            transaction_type = row.get("transactionType", "")
            claim_type = row.get("claimType", "")
            result_code = row.get("resultCode", "")
            
            # Extract cells data (team, bid, date, gameweek)
            cells = row.get("cells", [])
            team = cells[0].get("content", "") if len(cells) > 0 else ""
            bid = cells[1].get("content", "") if len(cells) > 1 else ""
            date = cells[2].get("content", "") if len(cells) > 2 else ""
            gameweek = cells[3].get("content", "") if len(cells) > 3 else ""
            
            transaction_row = {
                # Player info (was missing before!)
                "name": player_name,
                "scorerId": scorer_id,
                "playerRealTeam": real_team,
                "playerPosition": position,
                
                # Transaction metadata (was missing before!)
                "transactionType": transaction_type,
                "claimType": claim_type,
                "resultCode": result_code,
                
                # Original cells data (now with proper names)
                "team": team,
                "bid": bid,
                "date": date,
                "week": gameweek
            }
            transaction_rows.append(transaction_row)
        
        return pd.DataFrame(transaction_rows)
    
    def _add_draft_master_ids(self, df: pd.DataFrame) -> None:
        """Add master IDs to draft DataFrame in-place."""
        if df.empty:
            return
            
        df['master_player_id'] = ''
        df['master_manager_id'] = ''
        
        for idx, row in df.iterrows():
            # 🔥 CLEAN INGESTION: Prioritize full names over short names
            player_name = None
            
            # Priority 1: Full name fields (prefer these)
            for full_name_field in ['name', 'player_name']:
                if full_name_field in row and pd.notna(row[full_name_field]):
                    candidate = str(row[full_name_field]).strip()
                    if candidate and len(candidate.split()) >= 2:  # Likely full name
                        player_name = candidate
                        break
            
            # Priority 2: Short name fields (fallback)
            if not player_name:
                for short_field in ['shortName', 'short_name']:
                    if short_field in row and pd.notna(row[short_field]):
                        candidate = str(row[short_field]).strip()
                        if candidate:
                            player_name = candidate
                            break
            
            # Resolve player using unified matcher
            if player_name and self.unified_player_matcher:
                master_id = self.unified_player_matcher.add_or_update_player(
                    name=player_name,
                    fx_name=player_name,
                    source='fantrax'
                )
                df.at[idx, 'master_player_id'] = master_id
            
            # Resolve manager from fantasy team name
            team_name = row.get('fantasyTeamName', '')
            if team_name:
                resolved_manager = self.id_resolver.resolve_manager(team_name)
                df.at[idx, 'master_manager_id'] = resolved_manager['master_manager_id']
        
        resolved_players = len(df[df['master_player_id'].str.startswith('player_')])
        resolved_managers = len(df[df['master_manager_id'].str.startswith('manager_')])
        logger.info(f"Draft ID resolution: {resolved_players}/{len(df)} players, {resolved_managers}/{len(df)} managers")
    
    def _add_transaction_master_ids(self, df: pd.DataFrame) -> None:
        """Add master IDs to transaction DataFrame in-place."""
        if df.empty:
            return
            
        df['master_player_id'] = ''
        df['master_manager_id'] = ''
        
        for idx, row in df.iterrows():
            # 🔥 CLEAN INGESTION: Prioritize full names over short names
            player_name = None
            
            # Priority 1: Full name fields (prefer these)
            for full_name_field in ['name', 'player_name']:
                if full_name_field in row and pd.notna(row[full_name_field]):
                    candidate = str(row[full_name_field]).strip()
                    if candidate and len(candidate.split()) >= 2:  # Likely full name
                        player_name = candidate
                        break
            
            # Priority 2: Short name fields (fallback)
            if not player_name:
                for short_field in ['shortName', 'short_name']:
                    if short_field in row and pd.notna(row[short_field]):
                        candidate = str(row[short_field]).strip()
                        if candidate:
                            player_name = candidate
                            break
            
            # Resolve player using unified matcher
            if player_name and self.unified_player_matcher:
                master_id = self.unified_player_matcher.add_or_update_player(
                    name=player_name,
                    fx_name=player_name,
                    source='fantrax'
                )
                df.at[idx, 'master_player_id'] = master_id
            
            # Resolve manager from team name
            team_name = row.get('team', '')
            if team_name:
                resolved_manager = self.id_resolver.resolve_manager(team_name)
                df.at[idx, 'master_manager_id'] = resolved_manager['master_manager_id']
        
        resolved_players = len(df[df['master_player_id'].str.startswith('player_')])
        resolved_managers = len(df[df['master_manager_id'].str.startswith('manager_')])
        logger.info(f"Transaction ID resolution: {resolved_players}/{len(df)} players, {resolved_managers}/{len(df)} managers")


# Comprehensive endpoint testing
if __name__ == "__main__":
    import os
    from dotenv import load_dotenv
    
    load_dotenv()
    league_id = os.getenv('FANTRAX_LEAGUE_ID')
    
    if league_id:
        print("🧪 COMPREHENSIVE FANTRAX ENDPOINT TESTING")
        print("=" * 60)
        
        # Initialize comprehensive client
        client = FantraxComprehensiveClient(league_id)
        extractors = FantraxExtractors(client)
        
        # Test all 7 data streams
        print("\n1️⃣  PLAYERS (getPlayerStats)")
        print("-" * 30)
        players_ytd = extractors.get_players(cut="YTD")
        print(f"📊 YTD Players: {len(players_ytd)} rows, {len(players_ytd.columns)} columns")
        if not players_ytd.empty:
            print(f"📋 Columns: {list(players_ytd.columns)}")
            print(f"📝 Sample row: {players_ytd.iloc[0].to_dict()}")
        
        print("\n2️⃣  STANDINGS (getStandings)")
        print("-" * 30)
        standings_ytd = extractors.get_standings(cut="YTD")
        print(f"🏆 YTD Standings: {len(standings_ytd)} rows, {len(standings_ytd.columns)} columns")
        if not standings_ytd.empty:
            print(f"📋 Columns: {list(standings_ytd.columns)}")
            print(f"📝 Sample row: {standings_ytd.iloc[0].to_dict()}")
        
        print("\n3️⃣  SCHEDULE (getStandings + view=SCHEDULE)")
        print("-" * 30)
        schedule = extractors.get_schedule()
        print(f"📅 Schedule: {len(schedule)} periods, {len(schedule.columns)} columns")
        if not schedule.empty:
            print(f"📋 Columns: {list(schedule.columns)}")
            print(f"📝 Sample row: {schedule.iloc[0].to_dict()}")
        
        print("\n4️⃣  ROSTERS (getTeamRosterInfo)")
        print("-" * 30)
        rosters = extractors.get_all_team_rosters(cut="YTD")
        print(f"👥 Combined Rosters: {len(rosters)} rows, {len(rosters.columns)} columns")
        if not rosters.empty:
            print(f"📋 Columns: {list(rosters.columns)}")
            print(f"📝 Sample row: {rosters.iloc[0].to_dict()}")
        
        print("\n5️⃣  DRAFT RESULTS (getDraftResults)")
        print("-" * 30)
        draft = extractors.get_draft_results()
        print(f"🎯 Draft Results: {len(draft)} rows, {len(draft.columns)} columns")
        if not draft.empty:
            print(f"📋 Columns: {list(draft.columns)}")
            if len(draft) > 0:
                print(f"📝 Sample row: {draft.iloc[0].to_dict()}")
        
        print("\n6️⃣  TRANSACTIONS (getTransactionDetailsHistory)")
        print("-" * 30)
        transactions = extractors.get_transactions(max_pages=2)
        print(f"💱 Transactions: {len(transactions)} rows, {len(transactions.columns)} columns")
        if not transactions.empty:
            print(f"📋 Columns: {list(transactions.columns)}")
            print(f"📝 Sample row: {transactions.iloc[0].to_dict()}")
        
        print("\n7️⃣  LIVE SCORING/MATCHUPS (getLiveScoringStats)")
        print("-" * 30)
        live_df, live_raw = extractors.get_live_scoring()
        print(f"⚡ Live Scoring DataFrame: {len(live_df)} rows, {len(live_df.columns)} columns")
        print(f"🔍 Raw response keys: {list(live_raw.keys())[:10]}")
        if not live_df.empty:
            print(f"📋 DataFrame columns: {list(live_df.columns)}")
            print(f"📝 Sample row: {live_df.iloc[0].to_dict()}")
        
        print("\n🎉 COMPREHENSIVE TESTING COMPLETE!")
        print("=" * 60)
        
        # Summary
        total_data_points = sum([
            len(players_ytd) * len(players_ytd.columns) if not players_ytd.empty else 0,
            len(standings_ytd) * len(standings_ytd.columns) if not standings_ytd.empty else 0,
            len(schedule) * len(schedule.columns) if not schedule.empty else 0,
            len(rosters) * len(rosters.columns) if not rosters.empty else 0,
            len(draft) * len(draft.columns) if not draft.empty else 0,
            len(transactions) * len(transactions.columns) if not transactions.empty else 0,
            len(live_df) * len(live_df.columns) if not live_df.empty else 0
        ])
        
        print(f"\n📊 COMPREHENSIVE DATA SUMMARY")
        print(f"Total data points available: ~{total_data_points:,}")
        print(f"vs Current system: ~{17 * 224} = 3,808 data points") 
        print(f"🚀 Data richness improvement: ~{total_data_points // 3808 if total_data_points > 3808 else 1}x")
        
    else:
        print("❌ FANTRAX_LEAGUE_ID not found in environment")
