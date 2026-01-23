"""State management for PoliSpace agent workflow."""
from typing import TypedDict, List, Dict, Any, Optional
from datetime import datetime


class EmergencyState(TypedDict, total=False):
    """
    State schema for emergency response workflow.
    Passed between agents in the LangGraph workflow.
    """
    # Case Identification
    case_id: str
    timestamp: str
    call_started_at: Optional[str]
    call_ended_at: Optional[str]
    
    # Call Information
    call_transcript: str
    caller_info: Dict[str, Any]
    location: Optional[str]
    emergency_type: Optional[str]
    call_status: str  # "idle", "active", "ended"
    audio_context: Optional[Dict[str, Any]]  # Voice tone, background sounds, urgency indicators
    
    # Extracted Information
    situation_summary: str
    urgency_level: str  # critical, high, medium, low
    required_resources: List[str]
    
    # Context from KB
    similar_cases: List[Dict[str, Any]]
    relevant_protocols: List[Dict[str, Any]]
    
    # Actions Taken
    actions_taken: List[Dict[str, Any]]
    resources_allocated: List[Dict[str, Any]]
    authorities_alerted: List[str]
    recent_allocations: List[Dict[str, Any]]  # New: track what was just allocated
    
    # Investigation
    evidence_collected: List[Dict[str, Any]]
    investigation_updates: List[Dict[str, Any]]
    
    # Workflow Control
    current_agent: str
    next_agent: Optional[str]
    workflow_complete: bool
    thinking_dispatch_fired: bool  # Durable latch to prevent duplicate thinking LLM triggers (API level)
    thinking_llm_process_started: bool  # Process-level latch for multiprocess thinking LLM
    metadata_extraction_complete: bool  # Flag to prevent re-extraction after initial metadata gathering
    
    # Messages for chat
    messages: List[Dict[str, str]]
    
    # Role-based summaries
    summaries: Dict[str, str]


class CaseStatus:
    """Case status constants."""
    NEW = "new"
    IN_PROGRESS = "in_progress"
    INVESTIGATING = "investigating"
    RESOLVED = "resolved"
    CLOSED = "closed"


class EmergencyType:
    """Emergency type constants."""
    MEDICAL = "medical"
    FIRE = "fire"
    CRIME = "crime"
    ACCIDENT = "accident"
    NATURAL_DISASTER = "natural_disaster"
    TERRORISM = "terrorism"
    OTHER = "other"


class UrgencyLevel:
    """Urgency level constants."""
    CRITICAL = "critical"  # Life-threatening, immediate response
    HIGH = "high"  # Serious situation, rapid response needed
    MEDIUM = "medium"  # Important but not life-threatening
    LOW = "low"  # Non-emergency situation


class ResourceType:
    """Resource type constants."""
    POLICE = "police"
    AMBULANCE = "ambulance"
    FIRE_TRUCK = "fire_truck"
    SWAT = "swat"
    BOMB_SQUAD = "bomb_squad"
    K9_UNIT = "k9_unit"
    HELICOPTER = "helicopter"


class Role:
    """User role constants for role-based access."""
    SUPERINTENDENT = "superintendent"
    DETECTIVE = "detective"
    CONSTABLE = "constable"
    DISPATCHER = "dispatcher"
    PUBLIC_RELATIONS = "public_relations"
    FORENSICS = "forensics"
