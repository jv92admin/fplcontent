"""
Schema Versioning System

This module handles schema versioning, migration, and backward compatibility
for the comprehensive flat file schema.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from datetime import datetime
from enum import Enum
import json
from pathlib import Path

from .flat_file_schema import FlatFileSchema, FieldDefinition, DataType, SourcePlatform


class ChangeType(Enum):
    """Types of schema changes."""
    FIELD_ADDED = "field_added"
    FIELD_REMOVED = "field_removed"  # Deprecated, not actually removed
    FIELD_MODIFIED = "field_modified"
    FIELD_DEPRECATED = "field_deprecated"
    VALIDATION_CHANGED = "validation_changed"


@dataclass
class SchemaChange:
    """Represents a single change to the schema."""
    change_type: ChangeType
    field_name: str
    description: str
    version: str
    timestamp: datetime
    old_value: Optional[Any] = None
    new_value: Optional[Any] = None
    migration_notes: str = ""


@dataclass
class SchemaVersion:
    """Represents a specific version of the schema."""
    version: str
    release_date: datetime
    description: str
    changes: List[SchemaChange] = field(default_factory=list)
    schema: Optional[FlatFileSchema] = None
    backward_compatible: bool = True
    migration_required: bool = False


class SchemaVersionManager:
    """Manages schema versions and migrations."""
    
    def __init__(self, schema_dir: Optional[Path] = None):
        self.schema_dir = schema_dir or Path("data/schema_versions")
        self.schema_dir.mkdir(parents=True, exist_ok=True)
        self.versions: Dict[str, SchemaVersion] = {}
        self.current_version = "1.0.0"
        self._load_versions()
    
    def _load_versions(self) -> None:
        """Load all schema versions from disk."""
        # For now, we'll define versions in code
        # In production, these would be loaded from JSON files
        self._initialize_version_history()
    
    def _initialize_version_history(self) -> None:
        """Initialize the schema version history."""
        
        # Version 1.0.0 - Initial comprehensive schema
        v1_0_0 = SchemaVersion(
            version="1.0.0",
            release_date=datetime(2025, 8, 18),
            description="Initial comprehensive flat file schema with 125+ fields from FPL and Fantrax APIs",
            changes=[
                SchemaChange(
                    change_type=ChangeType.FIELD_ADDED,
                    field_name="*",
                    description="Initial schema creation with all discovered fields",
                    version="1.0.0",
                    timestamp=datetime(2025, 8, 18),
                    migration_notes="Initial release - no migration needed"
                )
            ],
            backward_compatible=True,
            migration_required=False
        )
        
        self.versions["1.0.0"] = v1_0_0
    
    def get_version(self, version: str) -> Optional[SchemaVersion]:
        """Get a specific schema version."""
        return self.versions.get(version)
    
    def get_current_version(self) -> SchemaVersion:
        """Get the current schema version."""
        return self.versions[self.current_version]
    
    def get_all_versions(self) -> List[str]:
        """Get all available schema versions."""
        return sorted(self.versions.keys())
    
    def is_version_compatible(self, from_version: str, to_version: str) -> bool:
        """Check if migration from one version to another is backward compatible."""
        if from_version == to_version:
            return True
        
        # For now, assume all versions are backward compatible
        # In practice, this would check the compatibility matrix
        return True
    
    def get_migration_path(self, from_version: str, to_version: str) -> List[str]:
        """Get the migration path between two versions."""
        if from_version == to_version:
            return []
        
        # For now, direct migration
        # In practice, this might require intermediate steps
        return [from_version, to_version]
    
    def create_new_version(self, 
                          version: str,
                          description: str,
                          changes: List[SchemaChange],
                          backward_compatible: bool = True) -> SchemaVersion:
        """Create a new schema version."""
        
        new_version = SchemaVersion(
            version=version,
            release_date=datetime.now(),
            description=description,
            changes=changes,
            backward_compatible=backward_compatible,
            migration_required=not backward_compatible
        )
        
        self.versions[version] = new_version
        return new_version
    
    def add_field_to_schema(self, 
                           field_def: FieldDefinition,
                           version: str,
                           description: str) -> SchemaChange:
        """Add a new field to the schema and track the change."""
        
        change = SchemaChange(
            change_type=ChangeType.FIELD_ADDED,
            field_name=field_def.name,
            description=description,
            version=version,
            timestamp=datetime.now(),
            new_value=field_def,
            migration_notes=f"New field '{field_def.name}' added with default value: {field_def.default_value}"
        )
        
        return change
    
    def deprecate_field(self,
                       field_name: str,
                       version: str,
                       reason: str,
                       replacement_field: Optional[str] = None) -> SchemaChange:
        """Deprecate a field (mark for future removal)."""
        
        migration_note = f"Field '{field_name}' deprecated: {reason}"
        if replacement_field:
            migration_note += f" Use '{replacement_field}' instead."
        
        change = SchemaChange(
            change_type=ChangeType.FIELD_DEPRECATED,
            field_name=field_name,
            description=f"Deprecated field: {reason}",
            version=version,
            timestamp=datetime.now(),
            migration_notes=migration_note
        )
        
        return change
    
    def modify_field(self,
                    field_name: str,
                    old_definition: FieldDefinition,
                    new_definition: FieldDefinition,
                    version: str,
                    description: str) -> SchemaChange:
        """Modify an existing field definition."""
        
        change = SchemaChange(
            change_type=ChangeType.FIELD_MODIFIED,
            field_name=field_name,
            description=description,
            version=version,
            timestamp=datetime.now(),
            old_value=old_definition,
            new_value=new_definition,
            migration_notes=f"Field '{field_name}' modified: {description}"
        )
        
        return change
    
    def export_version_history(self, output_path: Path) -> None:
        """Export version history to JSON file."""
        
        history = {
            "current_version": self.current_version,
            "versions": {}
        }
        
        for version, schema_version in self.versions.items():
            history["versions"][version] = {
                "version": schema_version.version,
                "release_date": schema_version.release_date.isoformat(),
                "description": schema_version.description,
                "backward_compatible": schema_version.backward_compatible,
                "migration_required": schema_version.migration_required,
                "changes": [
                    {
                        "change_type": change.change_type.value,
                        "field_name": change.field_name,
                        "description": change.description,
                        "timestamp": change.timestamp.isoformat(),
                        "migration_notes": change.migration_notes
                    }
                    for change in schema_version.changes
                ]
            }
        
        with open(output_path, 'w') as f:
            json.dump(history, f, indent=2)
    
    def generate_migration_guide(self, from_version: str, to_version: str) -> str:
        """Generate a migration guide between two versions."""
        
        if from_version == to_version:
            return "No migration needed - versions are identical."
        
        guide = f"# Migration Guide: {from_version} → {to_version}\n\n"
        
        # Get all changes between versions
        changes = []
        for version in self.get_migration_path(from_version, to_version)[1:]:
            if version in self.versions:
                changes.extend(self.versions[version].changes)
        
        if not changes:
            guide += "No breaking changes - migration is automatic.\n"
            return guide
        
        # Group changes by type
        added_fields = [c for c in changes if c.change_type == ChangeType.FIELD_ADDED]
        deprecated_fields = [c for c in changes if c.change_type == ChangeType.FIELD_DEPRECATED]
        modified_fields = [c for c in changes if c.change_type == ChangeType.FIELD_MODIFIED]
        
        if added_fields:
            guide += "## New Fields Added\n\n"
            for change in added_fields:
                guide += f"- **{change.field_name}**: {change.description}\n"
                if change.migration_notes:
                    guide += f"  - Migration: {change.migration_notes}\n"
            guide += "\n"
        
        if deprecated_fields:
            guide += "## Deprecated Fields\n\n"
            for change in deprecated_fields:
                guide += f"- **{change.field_name}**: {change.description}\n"
                if change.migration_notes:
                    guide += f"  - Migration: {change.migration_notes}\n"
            guide += "\n"
        
        if modified_fields:
            guide += "## Modified Fields\n\n"
            for change in modified_fields:
                guide += f"- **{change.field_name}**: {change.description}\n"
                if change.migration_notes:
                    guide += f"  - Migration: {change.migration_notes}\n"
            guide += "\n"
        
        guide += "## Migration Steps\n\n"
        guide += "1. Update your code to use the new schema version\n"
        guide += "2. Handle any deprecated fields by switching to replacements\n"
        guide += "3. Test with sample data to ensure compatibility\n"
        guide += "4. Update any hardcoded column references\n"
        
        return guide


# Example future version planning
def plan_future_versions():
    """Example of how future versions might be planned."""
    
    # Version 1.1.0 - Add historical data support
    v1_1_0_changes = [
        SchemaChange(
            change_type=ChangeType.FIELD_ADDED,
            field_name="historical_data_available",
            description="Flag indicating if historical data is available",
            version="1.1.0",
            timestamp=datetime.now(),
            migration_notes="New boolean field, defaults to False"
        ),
        SchemaChange(
            change_type=ChangeType.FIELD_ADDED,
            field_name="data_collection_date",
            description="Date when this data point was collected",
            version="1.1.0",
            timestamp=datetime.now(),
            migration_notes="New datetime field for time-series support"
        )
    ]
    
    # Version 1.2.0 - Enhanced Fantrax integration
    v1_2_0_changes = [
        SchemaChange(
            change_type=ChangeType.FIELD_ADDED,
            field_name="fantrax_trade_value",
            description="Player trade value in Fantrax",
            version="1.2.0",
            timestamp=datetime.now(),
            migration_notes="New float field from enhanced Fantrax API integration"
        )
    ]
    
    return {
        "1.1.0": v1_1_0_changes,
        "1.2.0": v1_2_0_changes
    }


if __name__ == "__main__":
    # Example usage
    manager = SchemaVersionManager()
    
    print(f"Current version: {manager.current_version}")
    print(f"Available versions: {manager.get_all_versions()}")
    
    # Generate migration guide
    guide = manager.generate_migration_guide("1.0.0", "1.0.0")
    print("\nMigration Guide:")
    print(guide)
    
    # Export version history
    manager.export_version_history(Path("data/schema_version_history.json"))