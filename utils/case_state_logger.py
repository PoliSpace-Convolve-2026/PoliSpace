"""
Case State Logger - File-based logging for inter-process communication.

This module provides utilities for writing and reading case state updates
to/from local files. This enables communication between background processes
(thinking LLM, post-call workflow) and the main FastAPI process.

The file-based approach ensures:
1. Background processes can persist their results
2. Frontend can quickly retrieve the latest updates
3. State is durable across process boundaries
"""
import os
import json
import logging
import fcntl
from typing import Dict, Any, Optional, List
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

# Base directory for case state files
CASE_STATE_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data",
    "case_states"
)


def ensure_case_state_dir():
    """Ensure the case state directory exists."""
    os.makedirs(CASE_STATE_DIR, exist_ok=True)


def get_case_state_path(case_id: str) -> str:
    """Get the file path for a case state file."""
    ensure_case_state_dir()
    return os.path.join(CASE_STATE_DIR, f"{case_id}.json")


def write_case_state_update(
    case_id: str,
    update_type: str,
    data: Dict[str, Any],
    merge: bool = True
) -> bool:
    """
    Write a case state update to the local file.
    
    This function is called from background processes (thinking LLM, post-call workflow)
    to persist their results so the frontend can read them.
    
    Args:
        case_id: Case identifier
        update_type: Type of update (e.g., "resources_allocated", "summaries", "investigation")
        data: Data to write
        merge: If True, merge with existing data; if False, overwrite
        
    Returns:
        True if successful, False otherwise
    """
    try:
        file_path = get_case_state_path(case_id)
        
        # Read existing state with file locking
        existing_state = {}
        if os.path.exists(file_path):
            try:
                with open(file_path, 'r') as f:
                    fcntl.flock(f.fileno(), fcntl.LOCK_SH)
                    try:
                        existing_state = json.load(f)
                    finally:
                        fcntl.flock(f.fileno(), fcntl.LOCK_UN)
            except (json.JSONDecodeError, IOError) as e:
                logger.warning(f"Error reading existing state for case {case_id}: {e}")
                existing_state = {}
        
        # Prepare the update
        if merge:
            # Merge the update with existing data
            if update_type == "resources_allocated":
                # Append to existing resources
                existing_resources = existing_state.get("resources_allocated", [])
                new_resources = data.get("resources_allocated", [])
                # Avoid duplicates by resource_id
                existing_ids = {r.get("resource_id") for r in existing_resources}
                for resource in new_resources:
                    if resource.get("resource_id") not in existing_ids:
                        existing_resources.append(resource)
                existing_state["resources_allocated"] = existing_resources
            elif update_type == "authorities_alerted":
                # Extend authorities list
                existing_authorities = set(existing_state.get("authorities_alerted", []))
                new_authorities = data.get("authorities_alerted", [])
                existing_authorities.update(new_authorities)
                existing_state["authorities_alerted"] = list(existing_authorities)
            elif update_type == "investigation_updates":
                # Append to existing updates
                existing_updates = existing_state.get("investigation_updates", [])
                new_updates = data.get("investigation_updates", [])
                existing_updates.extend(new_updates)
                existing_state["investigation_updates"] = existing_updates
            elif update_type == "summaries":
                # Merge summaries dict
                existing_summaries = existing_state.get("summaries", {})
                new_summaries = data.get("summaries", {})
                existing_summaries.update(new_summaries)
                existing_state["summaries"] = existing_summaries
            elif update_type == "full_state":
                # Full state update - merge all fields
                for key, value in data.items():
                    if isinstance(value, list) and isinstance(existing_state.get(key), list):
                        # For lists, extend without duplicates where possible
                        if key == "resources_allocated":
                            existing_ids = {r.get("resource_id") for r in existing_state.get(key, [])}
                            for item in value:
                                if item.get("resource_id") not in existing_ids:
                                    existing_state.setdefault(key, []).append(item)
                        else:
                            existing_state.setdefault(key, []).extend(value)
                    elif isinstance(value, dict) and isinstance(existing_state.get(key), dict):
                        # For dicts, merge
                        existing_state.setdefault(key, {}).update(value)
                    else:
                        # For other types, overwrite
                        existing_state[key] = value
            else:
                # Generic update
                existing_state[update_type] = data.get(update_type, data)
        else:
            # Overwrite mode
            existing_state = data
        
        # Add metadata
        existing_state["case_id"] = case_id
        existing_state["last_updated"] = datetime.now().isoformat()
        existing_state["update_type"] = update_type
        
        # Write with file locking
        with open(file_path, 'w') as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            try:
                json.dump(existing_state, f, indent=2, default=str)
            finally:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        
        logger.info(f"✓ Written case state update [{update_type}] for case {case_id}")
        return True
        
    except Exception as e:
        logger.error(f"Error writing case state for {case_id}: {e}", exc_info=True)
        return False


def read_case_state_updates(case_id: str) -> Optional[Dict[str, Any]]:
    """
    Read case state updates from the local file.
    
    This function is called from the main FastAPI process to read updates
    written by background processes.
    
    Args:
        case_id: Case identifier
        
    Returns:
        Dictionary with case state updates, or None if no file exists
    """
    try:
        file_path = get_case_state_path(case_id)
        
        if not os.path.exists(file_path):
            return None
        
        with open(file_path, 'r') as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_SH)
            try:
                state = json.load(f)
            finally:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        
        return state
        
    except (json.JSONDecodeError, IOError) as e:
        logger.error(f"Error reading case state for {case_id}: {e}")
        return None


def merge_file_state_with_memory_state(
    memory_state: Dict[str, Any],
    file_state: Optional[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Merge file-based state updates into the in-memory state.
    
    This ensures the frontend gets the complete state including updates
    from background processes.
    
    Args:
        memory_state: In-memory state from active_states
        file_state: State read from file (may be None)
        
    Returns:
        Merged state dictionary
    """
    if not file_state:
        return memory_state
    
    merged = dict(memory_state)
    
    # Merge resources_allocated
    if "resources_allocated" in file_state:
        memory_resources = merged.get("resources_allocated", [])
        file_resources = file_state.get("resources_allocated", [])
        # Filter out None values from resource_ids for proper deduplication
        memory_ids = {r.get("resource_id") for r in memory_resources if r.get("resource_id")}
        memory_unit_ids = {r.get("unit_id") for r in memory_resources if r.get("unit_id")}
        for resource in file_resources:
            resource_id = resource.get("resource_id")
            unit_id = resource.get("unit_id")
            # Use resource_id for deduplication if available, otherwise use unit_id
            if resource_id and resource_id not in memory_ids:
                memory_resources.append(resource)
                memory_ids.add(resource_id)
            elif not resource_id and unit_id and unit_id not in memory_unit_ids:
                memory_resources.append(resource)
                memory_unit_ids.add(unit_id)
        merged["resources_allocated"] = memory_resources
    
    # Merge authorities_alerted
    if "authorities_alerted" in file_state:
        memory_authorities = set(merged.get("authorities_alerted", []))
        file_authorities = file_state.get("authorities_alerted", [])
        memory_authorities.update(file_authorities)
        merged["authorities_alerted"] = list(memory_authorities)
    
    # Merge investigation_updates
    if "investigation_updates" in file_state:
        memory_updates = merged.get("investigation_updates", [])
        file_updates = file_state.get("investigation_updates", [])
        # Filter out None timestamps for proper deduplication
        memory_timestamps = {u.get("timestamp") for u in memory_updates if u.get("timestamp")}
        memory_investigators = {u.get("investigator") for u in memory_updates if u.get("investigator")}
        for update in file_updates:
            timestamp = update.get("timestamp")
            investigator = update.get("investigator")
            # Use timestamp for deduplication if available, otherwise use investigator
            if timestamp and timestamp not in memory_timestamps:
                memory_updates.append(update)
                memory_timestamps.add(timestamp)
            elif not timestamp and investigator and investigator not in memory_investigators:
                memory_updates.append(update)
                memory_investigators.add(investigator)
        merged["investigation_updates"] = memory_updates
    
    # Merge summaries (file takes precedence for existing keys)
    if "summaries" in file_state:
        memory_summaries = merged.get("summaries", {})
        file_summaries = file_state.get("summaries", {})
        memory_summaries.update(file_summaries)
        merged["summaries"] = memory_summaries
    
    # Update workflow_complete flag
    if file_state.get("workflow_complete"):
        merged["workflow_complete"] = True
    
    # Update other simple fields if they exist in file but not in memory
    simple_fields = ["emergency_type", "urgency_level", "location", "call_transcript"]
    for field in simple_fields:
        if field in file_state and not merged.get(field):
            merged[field] = file_state[field]
    
    return merged


def delete_case_state_file(case_id: str) -> bool:
    """
    Delete the case state file.
    
    Args:
        case_id: Case identifier
        
    Returns:
        True if successful or file didn't exist, False on error
    """
    try:
        file_path = get_case_state_path(case_id)
        if os.path.exists(file_path):
            os.remove(file_path)
            logger.info(f"Deleted case state file for case {case_id}")
        return True
    except Exception as e:
        logger.error(f"Error deleting case state file for {case_id}: {e}")
        return False


def list_case_state_files() -> List[str]:
    """
    List all case IDs that have state files.
    
    Returns:
        List of case IDs
    """
    try:
        ensure_case_state_dir()
        files = os.listdir(CASE_STATE_DIR)
        case_ids = [f.replace(".json", "") for f in files if f.endswith(".json")]
        return case_ids
    except Exception as e:
        logger.error(f"Error listing case state files: {e}")
        return []
