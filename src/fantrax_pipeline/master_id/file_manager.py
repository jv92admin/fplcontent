"""Mapping file management utilities with backup, versioning, and validation."""

import csv
import shutil
import logging
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
from datetime import datetime
import json

from .schema import PlayerMappingRecord, TeamMappingRecord, ManagerMappingRecord, MasterIDSchema


logger = logging.getLogger(__name__)


class ValidationError(Exception):
    """Exception raised for mapping file validation errors."""
    pass


class MappingFileManager:
    """Manages CRUD operations on mapping files with backup and validation."""
    
    def __init__(self, mapping_dir: str = "data/aliases"):
        self.mapping_dir = Path(mapping_dir)
        self.backup_dir = self.mapping_dir / "backups"
        self.backup_dir.mkdir(exist_ok=True)
        
        # File paths
        self.player_file = self.mapping_dir / "master_player_mapping.csv"
        self.team_file = self.mapping_dir / "master_team_mapping.csv"
        self.manager_file = self.mapping_dir / "master_manager_mapping.csv"
        
        # Validation tracking
        self.validation_errors: List[str] = []
    
    def create_backup(self, entity_type: str) -> str:
        """Create a timestamped backup of the specified mapping file."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        file_map = {
            'player': self.player_file,
            'team': self.team_file,
            'manager': self.manager_file
        }
        
        if entity_type not in file_map:
            raise ValueError(f"Unknown entity type: {entity_type}")
        
        source_file = file_map[entity_type]
        if not source_file.exists():
            logger.warning(f"Source file does not exist: {source_file}")
            return ""
        
        backup_filename = f"{entity_type}_mapping_{timestamp}.csv"
        backup_path = self.backup_dir / backup_filename
        
        shutil.copy2(source_file, backup_path)
        logger.info(f"Created backup: {backup_path}")
        
        # Also create metadata file
        metadata = {
            'original_file': str(source_file),
            'backup_time': timestamp,
            'file_size': source_file.stat().st_size,
            'record_count': self._count_records(source_file)
        }
        
        metadata_path = self.backup_dir / f"{entity_type}_mapping_{timestamp}.json"
        with open(metadata_path, 'w') as f:
            json.dump(metadata, f, indent=2)
        
        return str(backup_path)
    
    def restore_from_backup(self, entity_type: str, backup_timestamp: str) -> bool:
        """Restore mapping file from a specific backup."""
        backup_filename = f"{entity_type}_mapping_{backup_timestamp}.csv"
        backup_path = self.backup_dir / backup_filename
        
        if not backup_path.exists():
            logger.error(f"Backup file not found: {backup_path}")
            return False
        
        file_map = {
            'player': self.player_file,
            'team': self.team_file,
            'manager': self.manager_file
        }
        
        target_file = file_map[entity_type]
        
        # Create backup of current file before restore (with special suffix to avoid conflicts)
        if target_file.exists():
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            pre_restore_backup_filename = f"{entity_type}_mapping_{timestamp}_pre_restore.csv"
            pre_restore_backup_path = self.backup_dir / pre_restore_backup_filename
            
            shutil.copy2(target_file, pre_restore_backup_path)
            logger.info(f"Created pre-restore backup: {pre_restore_backup_path}")
            
            # Create metadata for pre-restore backup
            metadata = {
                'original_file': str(target_file),
                'backup_time': timestamp,
                'file_size': target_file.stat().st_size,
                'record_count': self._count_records(target_file),
                'backup_type': 'pre_restore'
            }
            
            metadata_path = self.backup_dir / f"{entity_type}_mapping_{timestamp}_pre_restore.json"
            with open(metadata_path, 'w') as f:
                json.dump(metadata, f, indent=2)
        
        # Restore from backup
        shutil.copy2(backup_path, target_file)
        logger.info(f"Restored {entity_type} mapping from backup: {backup_timestamp}")
        
        return True
    
    def list_backups(self, entity_type: Optional[str] = None) -> List[Dict]:
        """List available backups with metadata."""
        backups = []
        
        pattern = f"{entity_type}_mapping_*.csv" if entity_type else "*_mapping_*.csv"
        
        for backup_file in self.backup_dir.glob(pattern):
            if backup_file.suffix == '.csv':
                # Extract timestamp from filename
                parts = backup_file.stem.split('_')
                if len(parts) >= 3:
                    timestamp = '_'.join(parts[-2:])  # Last two parts are date_time
                    entity = '_'.join(parts[:-2])     # Everything before is entity type
                    
                    # Try to load metadata
                    metadata_file = self.backup_dir / f"{entity}_{timestamp}.json"
                    metadata = {}
                    if metadata_file.exists():
                        try:
                            with open(metadata_file, 'r') as f:
                                metadata = json.load(f)
                        except Exception as e:
                            logger.warning(f"Could not load metadata for {backup_file}: {e}")
                    
                    backups.append({
                        'entity_type': entity.replace('_mapping', ''),
                        'timestamp': timestamp,
                        'file_path': str(backup_file),
                        'file_size': backup_file.stat().st_size,
                        'metadata': metadata
                    })
        
        return sorted(backups, key=lambda x: x['timestamp'], reverse=True)
    
    def add_player_record(self, record: PlayerMappingRecord) -> bool:
        """Add a new player record to the mapping file."""
        # Validate record
        if not self._validate_player_record(record):
            return False
        
        # Check for duplicates
        if self._player_id_exists(record.master_player_id):
            logger.error(f"Player ID already exists: {record.master_player_id}")
            return False
        
        # Create backup before modification
        self.create_backup('player')
        
        # Add record
        try:
            self._append_to_csv(self.player_file, record.to_dict(), MasterIDSchema.PLAYER_COLUMNS)
            logger.info(f"Added player record: {record.master_player_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to add player record: {e}")
            return False
    
    def add_team_record(self, record: TeamMappingRecord) -> bool:
        """Add a new team record to the mapping file."""
        # Validate record
        if not self._validate_team_record(record):
            return False
        
        # Check for duplicates
        if self._team_id_exists(record.master_team_id):
            logger.error(f"Team ID already exists: {record.master_team_id}")
            return False
        
        # Create backup before modification
        self.create_backup('team')
        
        # Add record
        try:
            self._append_to_csv(self.team_file, record.to_dict(), MasterIDSchema.TEAM_COLUMNS)
            logger.info(f"Added team record: {record.master_team_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to add team record: {e}")
            return False
    
    def add_manager_record(self, record: ManagerMappingRecord) -> bool:
        """Add a new manager record to the mapping file."""
        # Validate record
        if not self._validate_manager_record(record):
            return False
        
        # Check for duplicates
        if self._manager_id_exists(record.master_manager_id):
            logger.error(f"Manager ID already exists: {record.master_manager_id}")
            return False
        
        # Create backup before modification
        self.create_backup('manager')
        
        # Add record
        try:
            self._append_to_csv(self.manager_file, record.to_dict(), MasterIDSchema.MANAGER_COLUMNS)
            logger.info(f"Added manager record: {record.master_manager_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to add manager record: {e}")
            return False
    
    def update_player_record(self, record: PlayerMappingRecord) -> bool:
        """Update an existing player record."""
        if not self._validate_player_record(record):
            return False
        
        if not self._player_id_exists(record.master_player_id):
            logger.error(f"Player ID does not exist: {record.master_player_id}")
            return False
        
        # Create backup before modification
        self.create_backup('player')
        
        # Update record
        try:
            self._update_csv_record(self.player_file, 'master_player_id', 
                                  record.master_player_id, record.to_dict(), 
                                  MasterIDSchema.PLAYER_COLUMNS)
            logger.info(f"Updated player record: {record.master_player_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to update player record: {e}")
            return False
    
    def update_team_record(self, record: TeamMappingRecord) -> bool:
        """Update an existing team record."""
        if not self._validate_team_record(record):
            return False
        
        if not self._team_id_exists(record.master_team_id):
            logger.error(f"Team ID does not exist: {record.master_team_id}")
            return False
        
        # Create backup before modification
        self.create_backup('team')
        
        # Update record
        try:
            self._update_csv_record(self.team_file, 'master_team_id', 
                                  record.master_team_id, record.to_dict(), 
                                  MasterIDSchema.TEAM_COLUMNS)
            logger.info(f"Updated team record: {record.master_team_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to update team record: {e}")
            return False
    
    def update_manager_record(self, record: ManagerMappingRecord) -> bool:
        """Update an existing manager record."""
        if not self._validate_manager_record(record):
            return False
        
        if not self._manager_id_exists(record.master_manager_id):
            logger.error(f"Manager ID does not exist: {record.master_manager_id}")
            return False
        
        # Create backup before modification
        self.create_backup('manager')
        
        # Update record
        try:
            self._update_csv_record(self.manager_file, 'master_manager_id', 
                                  record.master_manager_id, record.to_dict(), 
                                  MasterIDSchema.MANAGER_COLUMNS)
            logger.info(f"Updated manager record: {record.master_manager_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to update manager record: {e}")
            return False
    
    def delete_player_record(self, master_id: str) -> bool:
        """Delete a player record."""
        if not self._player_id_exists(master_id):
            logger.error(f"Player ID does not exist: {master_id}")
            return False
        
        # Create backup before modification
        self.create_backup('player')
        
        try:
            self._delete_csv_record(self.player_file, 'master_player_id', master_id, 
                                  MasterIDSchema.PLAYER_COLUMNS)
            logger.info(f"Deleted player record: {master_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete player record: {e}")
            return False
    
    def delete_team_record(self, master_id: str) -> bool:
        """Delete a team record."""
        if not self._team_id_exists(master_id):
            logger.error(f"Team ID does not exist: {master_id}")
            return False
        
        # Create backup before modification
        self.create_backup('team')
        
        try:
            self._delete_csv_record(self.team_file, 'master_team_id', master_id, 
                                  MasterIDSchema.TEAM_COLUMNS)
            logger.info(f"Deleted team record: {master_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete team record: {e}")
            return False
    
    def delete_manager_record(self, master_id: str) -> bool:
        """Delete a manager record."""
        if not self._manager_id_exists(master_id):
            logger.error(f"Manager ID does not exist: {master_id}")
            return False
        
        # Create backup before modification
        self.create_backup('manager')
        
        try:
            self._delete_csv_record(self.manager_file, 'master_manager_id', master_id, 
                                  MasterIDSchema.MANAGER_COLUMNS)
            logger.info(f"Deleted manager record: {master_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete manager record: {e}")
            return False
    
    def validate_all_mappings(self) -> Dict[str, List[str]]:
        """Validate all mapping files and return errors by entity type."""
        validation_results = {
            'player': [],
            'team': [],
            'manager': []
        }
        
        # Validate player mappings
        if self.player_file.exists():
            validation_results['player'] = self._validate_player_file()
        
        # Validate team mappings
        if self.team_file.exists():
            validation_results['team'] = self._validate_team_file()
        
        # Validate manager mappings
        if self.manager_file.exists():
            validation_results['manager'] = self._validate_manager_file()
        
        return validation_results
    
    def detect_duplicates(self) -> Dict[str, List[Dict]]:
        """Detect duplicate entries across all mapping files."""
        duplicates = {
            'player': [],
            'team': [],
            'manager': []
        }
        
        # Check player duplicates
        duplicates['player'] = self._detect_player_duplicates()
        
        # Check team duplicates
        duplicates['team'] = self._detect_team_duplicates()
        
        # Check manager duplicates
        duplicates['manager'] = self._detect_manager_duplicates()
        
        return duplicates
    
    def _validate_player_record(self, record: PlayerMappingRecord) -> bool:
        """Validate a single player record."""
        try:
            # This will raise ValueError if invalid
            record.__post_init__()
            return True
        except ValueError as e:
            logger.error(f"Player record validation failed: {e}")
            return False
    
    def _validate_team_record(self, record: TeamMappingRecord) -> bool:
        """Validate a single team record."""
        try:
            # This will raise ValueError if invalid
            record.__post_init__()
            return True
        except ValueError as e:
            logger.error(f"Team record validation failed: {e}")
            return False
    
    def _validate_manager_record(self, record: ManagerMappingRecord) -> bool:
        """Validate a single manager record."""
        try:
            # This will raise ValueError if invalid
            record.__post_init__()
            return True
        except ValueError as e:
            logger.error(f"Manager record validation failed: {e}")
            return False
    
    def _validate_player_file(self) -> List[str]:
        """Validate entire player mapping file."""
        errors = []
        
        try:
            with open(self.player_file, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                
                # Check columns
                column_errors = MasterIDSchema.validate_csv_columns(reader.fieldnames, 'player')
                errors.extend(column_errors)
                
                # Check each record
                for row_num, row in enumerate(reader, start=2):  # Start at 2 (header is row 1)
                    try:
                        PlayerMappingRecord(
                            master_player_id=row['master_player_id'],
                            canonical_name=row['canonical_name'],
                            position=row['position'],
                            real_team_code=row['real_team_code']
                        )
                    except Exception as e:
                        errors.append(f"Row {row_num}: {e}")
        
        except Exception as e:
            errors.append(f"File reading error: {e}")
        
        return errors
    
    def _validate_team_file(self) -> List[str]:
        """Validate entire team mapping file."""
        errors = []
        
        try:
            with open(self.team_file, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                
                # Check columns
                column_errors = MasterIDSchema.validate_csv_columns(reader.fieldnames, 'team')
                errors.extend(column_errors)
                
                # Check each record
                for row_num, row in enumerate(reader, start=2):
                    try:
                        TeamMappingRecord(
                            master_team_id=row['master_team_id'],
                            canonical_name=row['canonical_name'],
                            canonical_code=row['canonical_code'],
                            league=row['league']
                        )
                    except Exception as e:
                        errors.append(f"Row {row_num}: {e}")
        
        except Exception as e:
            errors.append(f"File reading error: {e}")
        
        return errors
    
    def _validate_manager_file(self) -> List[str]:
        """Validate entire manager mapping file."""
        errors = []
        
        try:
            with open(self.manager_file, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                
                # Check columns
                column_errors = MasterIDSchema.validate_csv_columns(reader.fieldnames, 'manager')
                errors.extend(column_errors)
                
                # Check each record
                for row_num, row in enumerate(reader, start=2):
                    try:
                        ManagerMappingRecord(
                            master_manager_id=row['master_manager_id'],
                            canonical_name=row['canonical_name']
                        )
                    except Exception as e:
                        errors.append(f"Row {row_num}: {e}")
        
        except Exception as e:
            errors.append(f"File reading error: {e}")
        
        return errors
    
    def _detect_player_duplicates(self) -> List[Dict]:
        """Detect duplicate player entries."""
        duplicates = []
        
        if not self.player_file.exists():
            return duplicates
        
        seen_ids = set()
        seen_names = {}
        
        try:
            with open(self.player_file, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                
                for row_num, row in enumerate(reader, start=2):
                    master_id = row['master_player_id']
                    canonical_name = row['canonical_name'].lower()
                    
                    # Check duplicate IDs
                    if master_id in seen_ids:
                        duplicates.append({
                            'type': 'duplicate_id',
                            'master_id': master_id,
                            'row': row_num,
                            'message': f"Duplicate player ID: {master_id}"
                        })
                    else:
                        seen_ids.add(master_id)
                    
                    # Check duplicate names
                    if canonical_name in seen_names:
                        duplicates.append({
                            'type': 'duplicate_name',
                            'master_id': master_id,
                            'row': row_num,
                            'other_row': seen_names[canonical_name],
                            'message': f"Duplicate player name: {row['canonical_name']}"
                        })
                    else:
                        seen_names[canonical_name] = row_num
        
        except Exception as e:
            logger.error(f"Error detecting player duplicates: {e}")
        
        return duplicates
    
    def _detect_team_duplicates(self) -> List[Dict]:
        """Detect duplicate team entries."""
        duplicates = []
        
        if not self.team_file.exists():
            return duplicates
        
        seen_ids = set()
        seen_names = {}
        seen_codes = {}
        
        try:
            with open(self.team_file, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                
                for row_num, row in enumerate(reader, start=2):
                    master_id = row['master_team_id']
                    canonical_name = row['canonical_name'].lower()
                    canonical_code = row['canonical_code'].upper()
                    
                    # Check duplicate IDs
                    if master_id in seen_ids:
                        duplicates.append({
                            'type': 'duplicate_id',
                            'master_id': master_id,
                            'row': row_num,
                            'message': f"Duplicate team ID: {master_id}"
                        })
                    else:
                        seen_ids.add(master_id)
                    
                    # Check duplicate names
                    if canonical_name in seen_names:
                        duplicates.append({
                            'type': 'duplicate_name',
                            'master_id': master_id,
                            'row': row_num,
                            'other_row': seen_names[canonical_name],
                            'message': f"Duplicate team name: {row['canonical_name']}"
                        })
                    else:
                        seen_names[canonical_name] = row_num
                    
                    # Check duplicate codes
                    if canonical_code in seen_codes:
                        duplicates.append({
                            'type': 'duplicate_code',
                            'master_id': master_id,
                            'row': row_num,
                            'other_row': seen_codes[canonical_code],
                            'message': f"Duplicate team code: {canonical_code}"
                        })
                    else:
                        seen_codes[canonical_code] = row_num
        
        except Exception as e:
            logger.error(f"Error detecting team duplicates: {e}")
        
        return duplicates
    
    def _detect_manager_duplicates(self) -> List[Dict]:
        """Detect duplicate manager entries."""
        duplicates = []
        
        if not self.manager_file.exists():
            return duplicates
        
        seen_ids = set()
        seen_names = {}
        
        try:
            with open(self.manager_file, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                
                for row_num, row in enumerate(reader, start=2):
                    master_id = row['master_manager_id']
                    canonical_name = row['canonical_name'].lower()
                    
                    # Check duplicate IDs
                    if master_id in seen_ids:
                        duplicates.append({
                            'type': 'duplicate_id',
                            'master_id': master_id,
                            'row': row_num,
                            'message': f"Duplicate manager ID: {master_id}"
                        })
                    else:
                        seen_ids.add(master_id)
                    
                    # Check duplicate names
                    if canonical_name in seen_names:
                        duplicates.append({
                            'type': 'duplicate_name',
                            'master_id': master_id,
                            'row': row_num,
                            'other_row': seen_names[canonical_name],
                            'message': f"Duplicate manager name: {row['canonical_name']}"
                        })
                    else:
                        seen_names[canonical_name] = row_num
        
        except Exception as e:
            logger.error(f"Error detecting manager duplicates: {e}")
        
        return duplicates
    
    def _player_id_exists(self, master_id: str) -> bool:
        """Check if player ID exists in mapping file."""
        if not self.player_file.exists():
            return False
        
        try:
            with open(self.player_file, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    if row['master_player_id'] == master_id:
                        return True
        except Exception as e:
            logger.error(f"Error checking player ID existence: {e}")
        
        return False
    
    def _team_id_exists(self, master_id: str) -> bool:
        """Check if team ID exists in mapping file."""
        if not self.team_file.exists():
            return False
        
        try:
            with open(self.team_file, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    if row['master_team_id'] == master_id:
                        return True
        except Exception as e:
            logger.error(f"Error checking team ID existence: {e}")
        
        return False
    
    def _manager_id_exists(self, master_id: str) -> bool:
        """Check if manager ID exists in mapping file."""
        if not self.manager_file.exists():
            return False
        
        try:
            with open(self.manager_file, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    if row['master_manager_id'] == master_id:
                        return True
        except Exception as e:
            logger.error(f"Error checking manager ID existence: {e}")
        
        return False
    
    def _count_records(self, file_path: Path) -> int:
        """Count records in a CSV file."""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                reader = csv.reader(f)
                next(reader)  # Skip header
                return sum(1 for _ in reader)
        except Exception:
            return 0
    
    def _append_to_csv(self, file_path: Path, record_dict: Dict, columns: List[str]):
        """Append a record to CSV file."""
        file_exists = file_path.exists()
        
        with open(file_path, 'a', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            
            if not file_exists:
                writer.writeheader()
            
            writer.writerow(record_dict)
    
    def _update_csv_record(self, file_path: Path, id_column: str, id_value: str, 
                          record_dict: Dict, columns: List[str]):
        """Update a record in CSV file."""
        if not file_path.exists():
            raise FileNotFoundError(f"File does not exist: {file_path}")
        
        # Read all records
        records = []
        with open(file_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row[id_column] == id_value:
                    records.append(record_dict)  # Replace with updated record
                else:
                    records.append(row)
        
        # Write back all records
        with open(file_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            writer.writerows(records)
    
    def _delete_csv_record(self, file_path: Path, id_column: str, id_value: str, columns: List[str]):
        """Delete a record from CSV file."""
        if not file_path.exists():
            raise FileNotFoundError(f"File does not exist: {file_path}")
        
        # Read all records except the one to delete
        records = []
        with open(file_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row[id_column] != id_value:
                    records.append(row)
        
        # Write back remaining records
        with open(file_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            writer.writerows(records)