"""Master ID resolution engine with fuzzy matching and conflict detection."""

import csv
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Set
from dataclasses import asdict
from difflib import SequenceMatcher
import re

from .schema import PlayerMappingRecord, TeamMappingRecord, ManagerMappingRecord, MasterIDSchema


logger = logging.getLogger(__name__)


class ConflictResolution:
    """Represents a mapping conflict that needs resolution."""
    
    def __init__(self, entity_type: str, query_name: str, matches: List[Tuple[str, str, float]]):
        self.entity_type = entity_type
        self.query_name = query_name
        self.matches = matches  # List of (master_id, canonical_name, confidence_score)
        self.timestamp = None
    
    def __str__(self):
        match_str = ", ".join([f"{name} ({score:.2f})" for _, name, score in self.matches])
        return f"Conflict for {self.entity_type} '{self.query_name}': {match_str}"


class MasterIDResolver:
    """Core ID resolution engine with fuzzy matching and conflict detection."""
    
    def __init__(self, mapping_dir: str = "data/aliases"):
        self.mapping_dir = Path(mapping_dir)
        self.player_mappings: Dict[str, PlayerMappingRecord] = {}
        self.team_mappings: Dict[str, TeamMappingRecord] = {}
        self.manager_mappings: Dict[str, ManagerMappingRecord] = {}
        
        # Reverse lookup indices for fast alias resolution
        self.player_alias_index: Dict[str, str] = {}  # alias -> master_id
        self.team_alias_index: Dict[str, str] = {}
        self.manager_alias_index: Dict[str, str] = {}
        
        # Conflict tracking
        self.conflicts: List[ConflictResolution] = []
        
        # Configuration
        self.fuzzy_threshold = 0.8  # Minimum similarity for fuzzy matches
        self.conflict_threshold = 0.9  # Similarity threshold for conflict detection
        
        self._load_mappings()
    
    def _load_mappings(self):
        """Load all mapping files and build indices."""
        self._load_player_mappings()
        self._load_team_mappings()
        self._load_manager_mappings()
        logger.info(f"Loaded {len(self.player_mappings)} players, {len(self.team_mappings)} teams, {len(self.manager_mappings)} managers")
    
    def _load_player_mappings(self):
        """Load player mappings from CSV file."""
        player_file = self.mapping_dir / "master_player_mapping.csv"
        if not player_file.exists():
            logger.warning(f"Player mapping file not found: {player_file}")
            return
        
        with open(player_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    record = PlayerMappingRecord(
                        master_player_id=row['master_player_id'],
                        canonical_name=row['canonical_name'],
                        position=row['position'],
                        real_team_code=row['real_team_code'],
                        fantrax_2025_name=row.get('fantrax_2025_name') or None,
                        fantrax_2024_name=row.get('fantrax_2024_name') or None,
                        fpl_2025_name=row.get('fpl_2025_name') or None,
                        fpl_2024_name=row.get('fpl_2024_name') or None,
                        draft_2025_name=row.get('draft_2025_name') or None,
                        historical_2024_name=row.get('historical_2024_name') or None,
                        transfers_name=row.get('transfers_name') or None,
                        injuries_name=row.get('injuries_name') or None,
                        setpieces_name=row.get('setpieces_name') or None,
                        created_date=row.get('created_date') or None,
                        last_updated=row.get('last_updated') or None,
                        notes=row.get('notes') or None
                    )
                    
                    self.player_mappings[record.master_player_id] = record
                    
                    # Build alias index
                    self.player_alias_index[record.canonical_name.lower()] = record.master_player_id
                    for alias in record.get_aliases().values():
                        if alias:
                            self.player_alias_index[alias.lower()] = record.master_player_id
                    
                except Exception as e:
                    logger.error(f"Error loading player record: {row}, error: {e}")
    
    def _load_team_mappings(self):
        """Load team mappings from CSV file."""
        team_file = self.mapping_dir / "master_team_mapping.csv"
        if not team_file.exists():
            logger.warning(f"Team mapping file not found: {team_file}")
            return
        
        with open(team_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    record = TeamMappingRecord(
                        master_team_id=row['master_team_id'],
                        canonical_name=row['canonical_name'],
                        canonical_code=row['canonical_code'],
                        league=row['league'],
                        fantrax_name=row.get('fantrax_name') or None,
                        fantrax_code=row.get('fantrax_code') or None,
                        fpl_name=row.get('fpl_name') or None,
                        fpl_code=row.get('fpl_code') or None,
                        draft_name=row.get('draft_name') or None,
                        draft_code=row.get('draft_code') or None,
                        fixtures_name=row.get('fixtures_name') or None,
                        fixtures_code=row.get('fixtures_code') or None,
                        created_date=row.get('created_date') or None,
                        last_updated=row.get('last_updated') or None,
                        notes=row.get('notes') or None
                    )
                    
                    self.team_mappings[record.master_team_id] = record
                    
                    # Build alias index
                    self.team_alias_index[record.canonical_name.lower()] = record.master_team_id
                    self.team_alias_index[record.canonical_code.lower()] = record.master_team_id
                    for alias in record.get_aliases().values():
                        if alias:
                            self.team_alias_index[alias.lower()] = record.master_team_id
                    
                except Exception as e:
                    logger.error(f"Error loading team record: {row}, error: {e}")
    
    def _load_manager_mappings(self):
        """Load manager mappings from CSV file."""
        manager_file = self.mapping_dir / "master_manager_mapping.csv"
        if not manager_file.exists():
            logger.warning(f"Manager mapping file not found: {manager_file}")
            return
        
        with open(manager_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    record = ManagerMappingRecord(
                        master_manager_id=row['master_manager_id'],
                        canonical_name=row['canonical_name'],
                        fantrax_team_name=row.get('fantrax_team_name') or None,
                        fantrax_manager_name=row.get('fantrax_manager_name') or None,
                        draft_team_name=row.get('draft_team_name') or None,
                        historical_team_name=row.get('historical_team_name') or None,
                        current_season=row.get('current_season') or None,
                        previous_season_team=row.get('previous_season_team') or None,
                        league_code=row.get('league_code') or None,
                        status=row.get('status') or None,
                        created_date=row.get('created_date') or None,
                        last_updated=row.get('last_updated') or None,
                        notes=row.get('notes') or None
                    )
                    
                    self.manager_mappings[record.master_manager_id] = record
                    
                    # Build alias index
                    self.manager_alias_index[record.canonical_name.lower()] = record.master_manager_id
                    for alias in record.get_aliases().values():
                        if alias:
                            # Handle comma-separated aliases
                            if ',' in alias:
                                for sub_alias in alias.split(','):
                                    sub_alias = sub_alias.strip()
                                    if sub_alias:
                                        self.manager_alias_index[sub_alias.lower()] = record.master_manager_id
                            else:
                                self.manager_alias_index[alias.lower()] = record.master_manager_id
                    
                    # Add FPL-specific aliases if present
                    if record.current_season and 'FPL:' in record.current_season:
                        # Extract FPL manager name
                        fpl_parts = record.current_season.split('FPL:')
                        for part in fpl_parts[1:]:  # Skip first empty part
                            fpl_name = part.split(';')[0].strip()
                            if fpl_name:
                                self.manager_alias_index[fpl_name.lower()] = record.master_manager_id
                    
                    if record.league_code:
                        # Extract FPL team name and entry ID
                        if 'FPL_TEAM:' in record.league_code:
                            team_part = record.league_code.split('FPL_TEAM:')[1].split(';')[0]
                            if team_part:
                                self.manager_alias_index[team_part.lower()] = record.master_manager_id
                        
                        if 'FPL_ENTRY:' in record.league_code:
                            entry_part = record.league_code.split('FPL_ENTRY:')[1].split(';')[0]
                            if entry_part:
                                self.manager_alias_index[entry_part] = record.master_manager_id
                    
                except Exception as e:
                    logger.error(f"Error loading manager record: {row}, error: {e}")
    
    def resolve_player_id(self, name: str, position: Optional[str] = None, 
                         team_code: Optional[str] = None) -> Optional[str]:
        """Resolve player name to master ID with optional context for disambiguation."""
        # Try exact match first
        exact_match = self.player_alias_index.get(name.lower())
        if exact_match:
            return exact_match
        
        # Try fuzzy matching
        fuzzy_matches = self._fuzzy_match_player(name, position, team_code)
        
        if not fuzzy_matches:
            logger.debug(f"No matches found for player: {name}")
            return None
        
        if len(fuzzy_matches) == 1:
            master_id, _, confidence = fuzzy_matches[0]
            if confidence >= self.fuzzy_threshold:
                logger.debug(f"Fuzzy match for player '{name}': {master_id} (confidence: {confidence:.2f})")
                return master_id
        
        # Multiple matches - check for conflicts
        high_confidence_matches = [m for m in fuzzy_matches if m[2] >= self.conflict_threshold]
        if len(high_confidence_matches) > 1:
            conflict = ConflictResolution('player', name, high_confidence_matches)
            self.conflicts.append(conflict)
            logger.warning(f"Player resolution conflict: {conflict}")
            return None
        
        # Return best match if above threshold
        best_match = fuzzy_matches[0]
        if best_match[2] >= self.fuzzy_threshold:
            return best_match[0]
        
        return None
    
    def resolve_team_id(self, name_or_code: str) -> Optional[str]:
        """Resolve team name or code to master ID."""
        # Try exact match first
        exact_match = self.team_alias_index.get(name_or_code.lower())
        if exact_match:
            return exact_match
        
        # Try fuzzy matching
        fuzzy_matches = self._fuzzy_match_team(name_or_code)
        
        if not fuzzy_matches:
            logger.debug(f"No matches found for team: {name_or_code}")
            return None
        
        if len(fuzzy_matches) == 1:
            master_id, _, confidence = fuzzy_matches[0]
            if confidence >= self.fuzzy_threshold:
                logger.debug(f"Fuzzy match for team '{name_or_code}': {master_id} (confidence: {confidence:.2f})")
                return master_id
        
        # Multiple matches - check for conflicts
        high_confidence_matches = [m for m in fuzzy_matches if m[2] >= self.conflict_threshold]
        if len(high_confidence_matches) > 1:
            conflict = ConflictResolution('team', name_or_code, high_confidence_matches)
            self.conflicts.append(conflict)
            logger.warning(f"Team resolution conflict: {conflict}")
            return None
        
        # Return best match if above threshold
        best_match = fuzzy_matches[0]
        if best_match[2] >= self.fuzzy_threshold:
            return best_match[0]
        
        return None
    
    def resolve_manager_id(self, name: str) -> Optional[str]:
        """Resolve manager name to master ID."""
        # Try exact match first
        exact_match = self.manager_alias_index.get(name.lower())
        if exact_match:
            return exact_match
        
        # Try fuzzy matching
        fuzzy_matches = self._fuzzy_match_manager(name)
        
        if not fuzzy_matches:
            logger.debug(f"No matches found for manager: {name}")
            return None
        
        if len(fuzzy_matches) == 1:
            master_id, _, confidence = fuzzy_matches[0]
            if confidence >= self.fuzzy_threshold:
                logger.debug(f"Fuzzy match for manager '{name}': {master_id} (confidence: {confidence:.2f})")
                return master_id
        
        # Multiple matches - check for conflicts
        high_confidence_matches = [m for m in fuzzy_matches if m[2] >= self.conflict_threshold]
        if len(high_confidence_matches) > 1:
            conflict = ConflictResolution('manager', name, high_confidence_matches)
            self.conflicts.append(conflict)
            logger.warning(f"Manager resolution conflict: {conflict}")
            return None
        
        # Return best match if above threshold
        best_match = fuzzy_matches[0]
        if best_match[2] >= self.fuzzy_threshold:
            return best_match[0]
        
        return None
    
    def _fuzzy_match_player(self, name: str, position: Optional[str] = None, 
                           team_code: Optional[str] = None) -> List[Tuple[str, str, float]]:
        """Perform fuzzy matching for players with optional context."""
        matches = []
        name_lower = name.lower()
        
        for master_id, record in self.player_mappings.items():
            # Check canonical name
            similarity = self._calculate_similarity(name_lower, record.canonical_name.lower())
            if similarity >= self.fuzzy_threshold:
                # Apply context bonuses
                if position and record.position == position:
                    similarity = min(1.0, similarity + 0.1)
                if team_code and record.real_team_code == team_code:
                    similarity = min(1.0, similarity + 0.1)
                
                matches.append((master_id, record.canonical_name, similarity))
            
            # Check aliases
            for alias in record.get_aliases().values():
                if alias:
                    similarity = self._calculate_similarity(name_lower, alias.lower())
                    if similarity >= self.fuzzy_threshold:
                        # Apply context bonuses
                        if position and record.position == position:
                            similarity = min(1.0, similarity + 0.1)
                        if team_code and record.real_team_code == team_code:
                            similarity = min(1.0, similarity + 0.1)
                        
                        matches.append((master_id, record.canonical_name, similarity))
        
        # Remove duplicates and sort by confidence
        unique_matches = {}
        for master_id, canonical_name, confidence in matches:
            if master_id not in unique_matches or confidence > unique_matches[master_id][2]:
                unique_matches[master_id] = (master_id, canonical_name, confidence)
        
        return sorted(unique_matches.values(), key=lambda x: x[2], reverse=True)
    
    def _fuzzy_match_team(self, name_or_code: str) -> List[Tuple[str, str, float]]:
        """Perform fuzzy matching for teams."""
        matches = []
        query_lower = name_or_code.lower()
        
        for master_id, record in self.team_mappings.items():
            # Check canonical name and code
            name_similarity = self._calculate_similarity(query_lower, record.canonical_name.lower())
            code_similarity = self._calculate_similarity(query_lower, record.canonical_code.lower())
            similarity = max(name_similarity, code_similarity)
            
            if similarity >= self.fuzzy_threshold:
                matches.append((master_id, record.canonical_name, similarity))
            
            # Check aliases
            for alias in record.get_aliases().values():
                if alias:
                    similarity = self._calculate_similarity(query_lower, alias.lower())
                    if similarity >= self.fuzzy_threshold:
                        matches.append((master_id, record.canonical_name, similarity))
        
        # Remove duplicates and sort by confidence
        unique_matches = {}
        for master_id, canonical_name, confidence in matches:
            if master_id not in unique_matches or confidence > unique_matches[master_id][2]:
                unique_matches[master_id] = (master_id, canonical_name, confidence)
        
        return sorted(unique_matches.values(), key=lambda x: x[2], reverse=True)
    
    def _fuzzy_match_manager(self, name: str) -> List[Tuple[str, str, float]]:
        """Perform fuzzy matching for managers."""
        matches = []
        name_lower = name.lower()
        
        for master_id, record in self.manager_mappings.items():
            # Check canonical name
            similarity = self._calculate_similarity(name_lower, record.canonical_name.lower())
            if similarity >= self.fuzzy_threshold:
                matches.append((master_id, record.canonical_name, similarity))
            
            # Check aliases
            for alias in record.get_aliases().values():
                if alias:
                    similarity = self._calculate_similarity(name_lower, alias.lower())
                    if similarity >= self.fuzzy_threshold:
                        matches.append((master_id, record.canonical_name, similarity))
        
        # Remove duplicates and sort by confidence
        unique_matches = {}
        for master_id, canonical_name, confidence in matches:
            if master_id not in unique_matches or confidence > unique_matches[master_id][2]:
                unique_matches[master_id] = (master_id, canonical_name, confidence)
        
        return sorted(unique_matches.values(), key=lambda x: x[2], reverse=True)
    
    def _calculate_similarity(self, str1: str, str2: str) -> float:
        """Calculate similarity between two strings using SequenceMatcher."""
        return SequenceMatcher(None, str1, str2).ratio()
    
    def generate_new_player_id(self) -> str:
        """Generate a new unique player ID."""
        existing_ids = list(self.player_mappings.keys())
        return MasterIDSchema.generate_next_player_id(existing_ids)
    
    def generate_new_team_id(self) -> str:
        """Generate a new unique team ID."""
        existing_ids = list(self.team_mappings.keys())
        return MasterIDSchema.generate_next_team_id(existing_ids)
    
    def generate_new_manager_id(self) -> str:
        """Generate a new unique manager ID."""
        existing_ids = list(self.manager_mappings.keys())
        return MasterIDSchema.generate_next_manager_id(existing_ids)
    
    def get_player_record(self, master_id: str) -> Optional[PlayerMappingRecord]:
        """Get player record by master ID."""
        return self.player_mappings.get(master_id)
    
    def get_team_record(self, master_id: str) -> Optional[TeamMappingRecord]:
        """Get team record by master ID."""
        return self.team_mappings.get(master_id)
    
    def get_manager_record(self, master_id: str) -> Optional[ManagerMappingRecord]:
        """Get manager record by master ID."""
        return self.manager_mappings.get(master_id)
    
    def get_conflicts(self) -> List[ConflictResolution]:
        """Get all unresolved conflicts."""
        return self.conflicts.copy()
    
    def clear_conflicts(self):
        """Clear all conflicts."""
        self.conflicts.clear()
    
    def reload_mappings(self):
        """Reload all mapping files."""
        self.player_mappings.clear()
        self.team_mappings.clear()
        self.manager_mappings.clear()
        self.player_alias_index.clear()
        self.team_alias_index.clear()
        self.manager_alias_index.clear()
        self.conflicts.clear()
        self._load_mappings()