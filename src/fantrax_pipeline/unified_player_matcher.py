#!/usr/bin/env python3
"""
Unified Player Matching System

This module provides a unified approach to matching players across FPL and Fantrax sources,
eliminating ID mismatches and duplicates through smart fuzzy matching and persistent CSV mapping.
"""

import os
import re
import csv
import uuid
import pandas as pd
import unicodedata
from typing import Dict, List, Optional, Tuple, Any
from difflib import SequenceMatcher
from collections import defaultdict
import logging

logger = logging.getLogger(__name__)

class UnifiedPlayerMatcher:
    """
    Unified player matching system that manages cross-source player identification.
    
    Features:
    - Persistent CSV mapping file
    - Smart fuzzy matching with club context
    - Name normalization and alias generation
    - Progressive learning from resolved matches
    """
    
    def __init__(self, mapping_file: str = "data/aliases/unified_player_mapping.csv"):
        """
        Initialize the unified player matcher.
        
        Args:
            mapping_file: Path to the CSV mapping file
        """
        self.mapping_file = mapping_file
        self.player_mapping = {}  # master_id -> player_data
        self.name_to_master = {}  # normalized_name -> master_id
        self.alias_to_master = {}  # alias -> master_id
        
        # Ensure directory exists
        os.makedirs(os.path.dirname(mapping_file), exist_ok=True)
        
        # Load existing mapping
        self._load_mapping()
        
        logger.info(f"UnifiedPlayerMatcher initialized with {len(self.player_mapping)} existing players")
    
    def _load_mapping(self) -> None:
        """Load existing player mapping from CSV file."""
        if not os.path.exists(self.mapping_file):
            logger.info(f"Creating new mapping file: {self.mapping_file}")
            self._create_empty_mapping_file()
            return
        
        try:
            with open(self.mapping_file, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    master_id = row['master_player_id']
                    self.player_mapping[master_id] = row
                    
                    # Index canonical name
                    canonical_name = row.get('canonical_name', '')
                    if canonical_name:
                        normalized = self.normalize_name(canonical_name)
                        self.name_to_master[normalized] = master_id
                    
                    # Index FPL aliases
                    fpl_aliases = row.get('fpl_aliases', '')
                    if fpl_aliases:
                        for alias in fpl_aliases.split(','):
                            alias = alias.strip()
                            if alias:
                                normalized = self.normalize_name(alias)
                                self.alias_to_master[normalized] = master_id
                    
                    # Index Fantrax aliases
                    fx_aliases = row.get('fx_aliases', '')
                    if fx_aliases:
                        for alias in fx_aliases.split(','):
                            alias = alias.strip()
                            if alias:
                                normalized = self.normalize_name(alias)
                                self.alias_to_master[normalized] = master_id
                                
            logger.info(f"Loaded {len(self.player_mapping)} players from mapping file")
            
        except Exception as e:
            logger.error(f"Error loading mapping file: {e}")
            self._create_empty_mapping_file()
    
    def _create_empty_mapping_file(self) -> None:
        """Create empty CSV mapping file with headers."""
        headers = [
            'master_player_id', 'canonical_name', 'fx_name', 'fpl_first_name', 
            'fpl_second_name', 'fpl_web_name', 'fx_aliases', 'fpl_aliases',
            'club_fx', 'club_fpl', 'fx_player_id', 'fpl_player_id', 'match_confidence'
        ]
        
        with open(self.mapping_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(headers)
    
    def _save_mapping(self) -> None:
        """Save current mapping to CSV file."""
        try:
            with open(self.mapping_file, 'w', newline='', encoding='utf-8') as f:
                if not self.player_mapping:
                    # Write empty file with headers
                    self._create_empty_mapping_file()
                    return
                
                fieldnames = list(next(iter(self.player_mapping.values())).keys())
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                
                for player_data in self.player_mapping.values():
                    writer.writerow(player_data)
                    
            logger.debug(f"Saved {len(self.player_mapping)} players to mapping file")
            
        except Exception as e:
            logger.error(f"Error saving mapping file: {e}")
    
    @staticmethod
    def normalize_name(name: str) -> str:
        """
        Normalize player names for matching.
        Handles accents, hyphens, apostrophes, and spacing.
        
        Args:
            name: Raw player name string
            
        Returns:
            Normalized name string
        """
        if not name or pd.isna(name):
            return ""
        
        # Convert to string and strip
        name = str(name).strip()
        
        # Remove accents and diacritics  
        name = unicodedata.normalize('NFD', name)
        name = ''.join(char for char in name if unicodedata.category(char) != 'Mn')
        
        # Convert to lowercase
        name = name.lower()
        
        # Handle hyphens and apostrophes - keep them but also create space versions
        # "van de Ven" vs "van-de-ven" should match
        name = re.sub(r'[-]', ' ', name)  # Convert hyphens to spaces
        name = re.sub(r"[']", '', name)   # Remove apostrophes entirely
        
        # Remove other punctuation 
        name = re.sub(r'[^\w\s]', ' ', name)
        
        # Normalize whitespace
        name = re.sub(r'\s+', ' ', name).strip()
        
        return name
    
    # Team aliases mapping for common mismatches
    TEAM_ALIASES = {
        'spurs': 'tottenham hotspur',
        'tottenham': 'tottenham hotspur',
        'man city': 'manchester city',
        'man utd': 'manchester united',
        'man united': 'manchester united',
        'wolves': 'wolverhampton wanderers',
        'wolverhampton': 'wolverhampton wanderers',
        'brighton': 'brighton & hove albion',
        'newcastle': 'newcastle united',
        'west ham': 'west ham united',
        'sheffield utd': 'sheffield united',
        'nottm forest': 'nottingham forest',
        'luton': 'luton town'
    }

    @staticmethod
    def normalize_team_name(team: str) -> str:
        """Normalize team name and apply alias mapping."""
        if not team or pd.isna(team):
            return ""
        
        normalized = UnifiedPlayerMatcher.normalize_name(team)
        
        # Apply team aliases
        return UnifiedPlayerMatcher.TEAM_ALIASES.get(normalized, normalized)
    
    @staticmethod
    def extract_name_variations(name: str) -> List[str]:
        """
        Extract all possible name variations for matching.
        Handles complex names with multiple parts, hyphens, etc.
        
        Args:
            name: Full player name
            
        Returns:
            List of name variations (most specific to least specific)
        """
        if not name:
            return []
        
        variations = []
        
        # Original and normalized
        variations.append(name)
        normalized = UnifiedPlayerMatcher.normalize_name(name)
        variations.append(normalized)
        
        # Split into parts
        parts = normalized.split()
        if len(parts) >= 2:
            # Full name (already added as normalized)
            
            # First + Last (skip middle names)
            variations.append(f"{parts[0]} {parts[-1]}")
            
            # Last name only (most common short form)
            variations.append(parts[-1])
            
            # First name only
            variations.append(parts[0])
            
            # First initial + Last
            if len(parts[0]) > 0:
                variations.append(f"{parts[0][0]} {parts[-1]}")
                variations.append(f"{parts[0][0]}. {parts[-1]}")
            
            # Handle compound names (e.g., "van de Ven", "da Silva")
            if len(parts) >= 3:
                # Last two parts (e.g., "de Ven", "da Silva")
                variations.append(f"{parts[-2]} {parts[-1]}")
                
                # First + Last two (e.g., "Micky van de Ven" → "Micky de Ven")  
                variations.append(f"{parts[0]} {parts[-2]} {parts[-1]}")
        
        # Remove empty strings, duplicates while preserving order
        seen = set()
        unique_variations = []
        for var in variations:
            if var and len(var) > 1 and var not in seen:  # Minimum length 2
                seen.add(var)
                unique_variations.append(var)
        
        return unique_variations
    
    @staticmethod
    def calculate_similarity(name1: str, name2: str, team1: str = "", team2: str = "") -> float:
        """
        Calculate similarity between two player names with optional team context.
        
        Args:
            name1: First player name
            name2: Second player name  
            team1: First player team (optional)
            team2: Second player team (optional)
            
        Returns:
            Similarity score (0.0 to 1.0)
        """
        if not name1 or not name2:
            return 0.0
        
        # Normalize names
        norm1 = UnifiedPlayerMatcher.normalize_name(name1)
        norm2 = UnifiedPlayerMatcher.normalize_name(name2)
        
        if norm1 == norm2:
            return 1.0
        
        # Get name variations
        vars1 = UnifiedPlayerMatcher.extract_name_variations(name1)
        vars2 = UnifiedPlayerMatcher.extract_name_variations(name2)
        
        # Test all combinations
        max_similarity = 0.0
        for v1 in vars1:
            for v2 in vars2:
                # Sequence similarity
                seq_sim = SequenceMatcher(None, v1, v2).ratio()
                
                # Token overlap similarity
                tokens1 = set(v1.split())
                tokens2 = set(v2.split())
                if tokens1 and tokens2:
                    token_sim = len(tokens1 & tokens2) / len(tokens1 | tokens2)
                else:
                    token_sim = 0.0
                
                # Combined similarity
                combined = max(seq_sim, token_sim)
                max_similarity = max(max_similarity, combined)
        
        # Team context boost (using team aliases)
        if team1 and team2 and UnifiedPlayerMatcher.normalize_team_name(team1) == UnifiedPlayerMatcher.normalize_team_name(team2):
            max_similarity = min(1.0, max_similarity + 0.2)
        
        return max_similarity
    
    def find_player(self, name: str, fpl_id: str = "", fx_id: str = "", team: str = "") -> Optional[str]:
        """
        Find existing player by name or ID.
        
        Args:
            name: Player name to search for
            fpl_id: FPL player ID (optional)
            fx_id: Fantrax player ID (optional)  
            team: Player team (optional)
            
        Returns:
            Master player ID if found, None otherwise
        """
        # Direct ID lookup
        if fpl_id:
            for master_id, player_data in self.player_mapping.items():
                if player_data.get('fpl_player_id') == str(fpl_id):
                    return master_id
        
        if fx_id:
            for master_id, player_data in self.player_mapping.items():
                if player_data.get('fx_player_id') == str(fx_id):
                    return master_id
        
        # Name-based lookup
        normalized = self.normalize_name(name)
        
        # Exact match in canonical names
        if normalized in self.name_to_master:
            return self.name_to_master[normalized]
        
        # Exact match in aliases
        if normalized in self.alias_to_master:
            return self.alias_to_master[normalized]
        
        # Fuzzy matching
        return self._fuzzy_match_player(name, team)
    
    def _fuzzy_match_player(self, name: str, team: str = "") -> Optional[str]:
        """
        Perform fuzzy matching against existing players.
        
        Args:
            name: Player name to match
            team: Player team for context
            
        Returns:
            Master player ID if good match found, None otherwise
        """
        # REQUIRE team match for any fuzzy matching to prevent false positives
        if not team:
            logger.debug(f"No team provided for '{name}' - skipping fuzzy matching")
            return None
        
        best_matches = {}  # Dict of master_id -> (score, reason) to avoid duplicates
        
        for master_id, player_data in self.player_mapping.items():
            # Get player's team - MANDATORY for fuzzy matching
            player_fpl_team = player_data.get('club_fpl', '')
            player_fx_team = player_data.get('club_fx', '')
            
            # REQUIREMENT: Team must match for fuzzy matching (using team aliases)
            normalized_input_team = self.normalize_team_name(team)
            normalized_fpl_team = self.normalize_team_name(player_fpl_team) if player_fpl_team else ""
            normalized_fx_team = self.normalize_team_name(player_fx_team) if player_fx_team else ""
            
            team_matches = (
                (normalized_fpl_team and normalized_input_team == normalized_fpl_team) or
                (normalized_fx_team and normalized_input_team == normalized_fx_team)
            )
            
            if not team_matches:
                continue  # Skip if team doesn't match
            
            # Get player's names for comparison
            canonical_name = player_data.get('canonical_name', '')
            fx_name = player_data.get('fx_name', '')
            fpl_first = player_data.get('fpl_first_name', '')
            fpl_second = player_data.get('fpl_second_name', '')
            fpl_full = f"{fpl_first} {fpl_second}".strip()
            
            # Test against all name variations with HIGH threshold
            # Keep only the BEST score for each master_id to avoid duplicates
            best_score_for_player = 0.0
            best_reason_for_player = ""
            
            for existing_name in [canonical_name, fx_name, fpl_full]:
                if existing_name:
                    similarity = self.calculate_similarity(name, existing_name, team, player_fpl_team or player_fx_team)
                    if similarity >= 0.90 and similarity > best_score_for_player:  # Very high threshold - only very confident matches
                        best_score_for_player = similarity
                        best_reason_for_player = f"'{name}' vs '{existing_name}'"
            
            # Add the best match for this player (if any)
            if best_score_for_player > 0:
                best_matches[master_id] = (best_score_for_player, best_reason_for_player)
        
        if not best_matches:
            return None
        
        # Convert to list and sort by score descending
        match_list = [(master_id, score, reason) for master_id, (score, reason) in best_matches.items()]
        match_list.sort(key=lambda x: x[1], reverse=True)
        
        best_match, best_score, reason = match_list[0]
        
        # Additional check: ensure the best match is significantly better than others
        # Only reject if there are genuinely different players with similar scores
        if len(match_list) > 1:
            second_score = match_list[1][1]
            if (best_score - second_score) < 0.05:
                logger.warning(f"Ambiguous fuzzy match for '{name}' - skipping (top scores: {best_score:.3f} vs {second_score:.3f})")
                return None
        
        logger.info(f"FUZZY MATCH: {reason} → {best_match} (score: {best_score:.3f}, team: {team})")
        return best_match
    
    def add_or_update_player(self, 
                           name: str,
                           fpl_id: str = "",
                           fx_id: str = "",
                           fpl_first_name: str = "",
                           fpl_second_name: str = "",
                           fpl_web_name: str = "",
                           fx_name: str = "",
                           team: str = "",
                           source: str = "unknown") -> str:
        """
        Add new player or update existing player with additional source data.
        
        Args:
            name: Primary player name (canonical)
            fpl_id: FPL player ID
            fx_id: Fantrax player ID
            fpl_first_name: FPL first name
            fpl_second_name: FPL second name  
            fpl_web_name: FPL web name
            fx_name: Fantrax full name
            team: Player team
            source: Source of the data ('fpl' or 'fantrax')
            
        Returns:
            Master player ID
        """
        # Try to find existing player
        existing_master_id = self.find_player(name, fpl_id, fx_id, team)
        
        if existing_master_id:
            # Update existing player with new source data
            self._update_existing_player(existing_master_id, name, fpl_id, fx_id, 
                                       fpl_first_name, fpl_second_name, fpl_web_name,
                                       fx_name, team, source)
            return existing_master_id
        else:
            # Create new player
            return self._create_new_player(name, fpl_id, fx_id, fpl_first_name,
                                         fpl_second_name, fpl_web_name, fx_name, team, source)
    
    def _update_existing_player(self, master_id: str, name: str, fpl_id: str, fx_id: str,
                              fpl_first_name: str, fpl_second_name: str, fpl_web_name: str,
                              fx_name: str, team: str, source: str) -> None:
        """Update existing player with additional source data."""
        player_data = self.player_mapping[master_id]
        
        # Update IDs
        if fpl_id and not player_data.get('fpl_player_id'):
            player_data['fpl_player_id'] = str(fpl_id)
        if fx_id and not player_data.get('fx_player_id'):
            player_data['fx_player_id'] = str(fx_id)
        
        # Update names
        if fpl_first_name and not player_data.get('fpl_first_name'):
            player_data['fpl_first_name'] = fpl_first_name
        if fpl_second_name and not player_data.get('fpl_second_name'):
            player_data['fpl_second_name'] = fpl_second_name
        if fpl_web_name and not player_data.get('fpl_web_name'):
            player_data['fpl_web_name'] = fpl_web_name
        if fx_name and not player_data.get('fx_name'):
            player_data['fx_name'] = fx_name
        
        # Update team
        if team:
            if source == 'fpl' and not player_data.get('club_fpl'):
                player_data['club_fpl'] = team
            elif source == 'fantrax' and not player_data.get('club_fx'):
                player_data['club_fx'] = team
        
        # Add to aliases if this was a fuzzy match
        self._add_alias(master_id, name, source)
        
        # Save changes
        self._save_mapping()
        
        logger.debug(f"Updated existing player {master_id} with {source} data")
    
    def _create_new_player(self, name: str, fpl_id: str, fx_id: str,
                          fpl_first_name: str, fpl_second_name: str, fpl_web_name: str,
                          fx_name: str, team: str, source: str) -> str:
        """Create new player entry."""
        master_id = f"player_{uuid.uuid4().hex[:8]}"
        
        # Determine canonical name (prefer full names)
        if fpl_first_name and fpl_second_name:
            canonical_name = f"{fpl_first_name} {fpl_second_name}".strip()
        elif fx_name:
            canonical_name = fx_name
        else:
            canonical_name = name
        
        player_data = {
            'master_player_id': master_id,
            'canonical_name': canonical_name,
            'fx_name': fx_name or '',
            'fpl_first_name': fpl_first_name or '',
            'fpl_second_name': fpl_second_name or '',
            'fpl_web_name': fpl_web_name or '',
            'fx_aliases': '',
            'fpl_aliases': '',
            'club_fx': team if source == 'fantrax' else '',
            'club_fpl': team if source == 'fpl' else '',
            'fx_player_id': str(fx_id) if fx_id else '',
            'fpl_player_id': str(fpl_id) if fpl_id else '',
            'match_confidence': '1.0'
        }
        
        # Store player
        self.player_mapping[master_id] = player_data
        
        # Index canonical name
        normalized = self.normalize_name(canonical_name)
        self.name_to_master[normalized] = master_id
        
        # Save changes
        self._save_mapping()
        
        logger.debug(f"Created new player {master_id}: {canonical_name}")
        return master_id
    
    def _add_alias(self, master_id: str, alias: str, source: str) -> None:
        """Add alias to existing player."""
        if master_id not in self.player_mapping:
            return
        
        player_data = self.player_mapping[master_id]
        
        # Add to appropriate alias field
        alias_field = f"{source}_aliases"
        if alias_field in player_data:
            existing_aliases = player_data[alias_field]
            if existing_aliases:
                aliases = [a.strip() for a in existing_aliases.split(',')]
                if alias not in aliases:
                    aliases.append(alias)
                    player_data[alias_field] = ','.join(aliases)
            else:
                player_data[alias_field] = alias
        
        # Index the alias
        normalized = self.normalize_name(alias)
        self.alias_to_master[normalized] = master_id
    
    def get_stats(self) -> Dict[str, Any]:
        """Get matching statistics."""
        total_players = len(self.player_mapping)
        fpl_players = sum(1 for p in self.player_mapping.values() if p.get('fpl_player_id'))
        fx_players = sum(1 for p in self.player_mapping.values() if p.get('fx_player_id'))
        cross_matched = sum(1 for p in self.player_mapping.values() 
                           if p.get('fpl_player_id') and p.get('fx_player_id'))
        
        return {
            'total_players': total_players,
            'fpl_players': fpl_players,
            'fx_players': fx_players,
            'cross_matched': cross_matched,
            'cross_match_rate': cross_matched / max(1, min(fpl_players, fx_players))
        }
