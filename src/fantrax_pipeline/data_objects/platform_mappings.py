"""
Platform Mapping Tables

Handles known differences between platforms for consistent data interpretation.
Instead of resolving conflicts, we maintain explicit mappings that analysis
modules can use to understand platform-specific differences.
"""

from typing import Dict, List, Optional, Set
from dataclasses import dataclass
from enum import Enum


class MappingType(Enum):
    """Types of platform mappings."""
    TEAM_NAME = "team_name"
    POSITION = "position"
    STATUS = "status"
    MANAGER_NAME = "manager_name"


@dataclass
class PlatformMapping:
    """Represents a mapping between platform-specific values."""
    mapping_type: MappingType
    fpl_value: Optional[str]
    fantrax_value: Optional[str]
    canonical_value: str
    confidence: float = 1.0
    notes: Optional[str] = None


class PlatformMappingManager:
    """Manages mappings between platform-specific data values."""
    
    def __init__(self):
        self.mappings: Dict[MappingType, List[PlatformMapping]] = {
            MappingType.TEAM_NAME: [],
            MappingType.POSITION: [],
            MappingType.STATUS: [],
            MappingType.MANAGER_NAME: []
        }
        self._load_default_mappings()
    
    def _load_default_mappings(self):
        """Load default known mappings."""
        
        # Team name mappings
        team_mappings = [
            PlatformMapping(MappingType.TEAM_NAME, "Tottenham", "Spurs", "TOT", 1.0, "Common abbreviation"),
            PlatformMapping(MappingType.TEAM_NAME, "Manchester United", "Man Utd", "MUN", 1.0, "Common abbreviation"),
            PlatformMapping(MappingType.TEAM_NAME, "Manchester City", "Man City", "MCI", 1.0, "Common abbreviation"),
            PlatformMapping(MappingType.TEAM_NAME, "Newcastle United", "Newcastle", "NEW", 1.0, "Common abbreviation"),
            PlatformMapping(MappingType.TEAM_NAME, "Brighton & Hove Albion", "Brighton", "BHA", 1.0, "Common abbreviation"),
            PlatformMapping(MappingType.TEAM_NAME, "Wolverhampton Wanderers", "Wolves", "WOL", 1.0, "Common abbreviation"),
            PlatformMapping(MappingType.TEAM_NAME, "Nottingham Forest", "Nott'm Forest", "NFO", 1.0, "Common abbreviation"),
        ]
        
        # Position mappings
        position_mappings = [
            PlatformMapping(MappingType.POSITION, "GKP", "GK", "GK", 1.0, "Goalkeeper variations"),
            PlatformMapping(MappingType.POSITION, "GKP", "G", "GK", 1.0, "Goalkeeper variations"),
            PlatformMapping(MappingType.POSITION, "DEF", "D", "DEF", 1.0, "Defender variations"),
            PlatformMapping(MappingType.POSITION, "MID", "M", "MID", 1.0, "Midfielder variations"),
            PlatformMapping(MappingType.POSITION, "FWD", "F", "FWD", 1.0, "Forward variations"),
        ]
        
        # Status mappings
        status_mappings = [
            PlatformMapping(MappingType.STATUS, "a", "Active", "Available", 1.0, "Available to play"),
            PlatformMapping(MappingType.STATUS, "d", "Doubtful", "Doubtful", 1.0, "Injury doubt"),
            PlatformMapping(MappingType.STATUS, "i", "Injured", "Injured", 1.0, "Injured"),
            PlatformMapping(MappingType.STATUS, "s", "Suspended", "Suspended", 1.0, "Suspended"),
            PlatformMapping(MappingType.STATUS, "u", "Unavailable", "Unavailable", 1.0, "Unavailable"),
        ]
        
        # Add all mappings
        self.mappings[MappingType.TEAM_NAME].extend(team_mappings)
        self.mappings[MappingType.POSITION].extend(position_mappings)
        self.mappings[MappingType.STATUS].extend(status_mappings)
    
    def get_canonical_value(self, mapping_type: MappingType, 
                           fpl_value: Optional[str] = None,
                           fantrax_value: Optional[str] = None) -> Optional[str]:
        """
        Get canonical value for platform-specific values.
        
        Args:
            mapping_type: Type of mapping to look up
            fpl_value: Value from FPL platform
            fantrax_value: Value from Fantrax platform
            
        Returns:
            Canonical value if mapping found, None otherwise
        """
        for mapping in self.mappings[mapping_type]:
            if fpl_value and mapping.fpl_value == fpl_value:
                return mapping.canonical_value
            if fantrax_value and mapping.fantrax_value == fantrax_value:
                return mapping.canonical_value
        
        # If no mapping found, prefer FPL value, then Fantrax, then None
        return fpl_value or fantrax_value
    
    def find_mapping_conflicts(self, mapping_type: MappingType,
                              fpl_value: Optional[str],
                              fantrax_value: Optional[str]) -> Optional[Dict]:
        """
        Check if FPL and Fantrax values conflict and return mapping info.
        
        Args:
            mapping_type: Type of mapping to check
            fpl_value: Value from FPL
            fantrax_value: Value from Fantrax
            
        Returns:
            Dict with conflict info if found, None if no conflict
        """
        if not fpl_value or not fantrax_value:
            return None
        
        fpl_canonical = self.get_canonical_value(mapping_type, fpl_value=fpl_value)
        fantrax_canonical = self.get_canonical_value(mapping_type, fantrax_value=fantrax_value)
        
        if fpl_canonical != fantrax_canonical:
            return {
                'mapping_type': mapping_type.value,
                'fpl_value': fpl_value,
                'fantrax_value': fantrax_value,
                'fpl_canonical': fpl_canonical,
                'fantrax_canonical': fantrax_canonical,
                'has_mapping': self._has_explicit_mapping(mapping_type, fpl_value, fantrax_value),
                'recommended_action': self._get_recommended_action(mapping_type, fpl_value, fantrax_value)
            }
        
        return None
    
    def _has_explicit_mapping(self, mapping_type: MappingType, 
                             fpl_value: str, fantrax_value: str) -> bool:
        """Check if there's an explicit mapping for these values."""
        for mapping in self.mappings[mapping_type]:
            if (mapping.fpl_value == fpl_value and mapping.fantrax_value == fantrax_value):
                return True
        return False
    
    def _get_recommended_action(self, mapping_type: MappingType,
                               fpl_value: str, fantrax_value: str) -> str:
        """Get recommended action for handling this conflict."""
        if self._has_explicit_mapping(mapping_type, fpl_value, fantrax_value):
            return "use_existing_mapping"
        else:
            return "create_new_mapping"
    
    def add_mapping(self, mapping: PlatformMapping):
        """Add a new platform mapping."""
        self.mappings[mapping.mapping_type].append(mapping)
    
    def get_all_mappings(self, mapping_type: Optional[MappingType] = None) -> Dict:
        """Get all mappings, optionally filtered by type."""
        if mapping_type:
            return {mapping_type.value: self.mappings[mapping_type]}
        return {mt.value: mappings for mt, mappings in self.mappings.items()}
    
    def export_mappings_to_csv(self, output_path: str):
        """Export all mappings to CSV for manual review/editing."""
        import pandas as pd
        
        all_mappings = []
        for mapping_type, mappings in self.mappings.items():
            for mapping in mappings:
                all_mappings.append({
                    'mapping_type': mapping_type.value,
                    'fpl_value': mapping.fpl_value,
                    'fantrax_value': mapping.fantrax_value,
                    'canonical_value': mapping.canonical_value,
                    'confidence': mapping.confidence,
                    'notes': mapping.notes
                })
        
        df = pd.DataFrame(all_mappings)
        df.to_csv(output_path, index=False)
    
    def load_mappings_from_csv(self, csv_path: str):
        """Load additional mappings from CSV file."""
        import pandas as pd
        
        try:
            df = pd.read_csv(csv_path)
            for _, row in df.iterrows():
                mapping = PlatformMapping(
                    mapping_type=MappingType(row['mapping_type']),
                    fpl_value=row['fpl_value'] if pd.notna(row['fpl_value']) else None,
                    fantrax_value=row['fantrax_value'] if pd.notna(row['fantrax_value']) else None,
                    canonical_value=row['canonical_value'],
                    confidence=row.get('confidence', 1.0),
                    notes=row.get('notes')
                )
                self.add_mapping(mapping)
        except Exception as e:
            print(f"Error loading mappings from {csv_path}: {e}")


# Global instance for easy access
platform_mappings = PlatformMappingManager()


def get_canonical_team_name(fpl_team: Optional[str] = None, 
                           fantrax_team: Optional[str] = None) -> Optional[str]:
    """Convenience function to get canonical team name."""
    return platform_mappings.get_canonical_value(MappingType.TEAM_NAME, fpl_team, fantrax_team)


def get_canonical_position(fpl_position: Optional[str] = None,
                          fantrax_position: Optional[str] = None) -> Optional[str]:
    """Convenience function to get canonical position."""
    return platform_mappings.get_canonical_value(MappingType.POSITION, fpl_position, fantrax_position)


def get_canonical_status(fpl_status: Optional[str] = None,
                        fantrax_status: Optional[str] = None) -> Optional[str]:
    """Convenience function to get canonical status."""
    return platform_mappings.get_canonical_value(MappingType.STATUS, fpl_status, fantrax_status)


if __name__ == "__main__":
    # Example usage
    manager = PlatformMappingManager()
    
    # Test team name mapping
    canonical_team = manager.get_canonical_value(MappingType.TEAM_NAME, fpl_value="Tottenham")
    print(f"Tottenham -> {canonical_team}")
    
    # Test conflict detection
    conflict = manager.find_mapping_conflicts(
        MappingType.TEAM_NAME, 
        "Tottenham", 
        "Spurs"
    )
    if conflict:
        print(f"Conflict detected: {conflict}")
    
    # Export mappings for review
    manager.export_mappings_to_csv("platform_mappings.csv")
    print("Mappings exported to platform_mappings.csv")