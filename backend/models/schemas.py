"""Pydantic models for PoliSpace FastAPI Backend."""
from typing import List, Dict, Any, Optional, Literal
from pydantic import BaseModel, Field
from datetime import datetime
from enum import Enum


# Enums
class EmergencyType(str, Enum):
    """Emergency type enum."""
    MEDICAL = "medical"
    FIRE = "fire"
    CRIME = "crime"
    ACCIDENT = "accident"
    TERRORISM = "terrorism"
    NATURAL_DISASTER = "natural_disaster"


class UrgencyLevel(str, Enum):
    """Urgency level enum."""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class CallStatus(str, Enum):
    """Call status enum."""
    IDLE = "idle"
    ACTIVE = "active"
    ENDED = "ended"


class Role(str, Enum):
    """Role enum for summaries."""
    DISPATCHER = "DISPATCHER"
    SUPERINTENDENT = "SUPERINTENDENT"
    DETECTIVE = "DETECTIVE"
    CONSTABLE = "CONSTABLE"
    PUBLIC_RELATIONS = "PUBLIC_RELATIONS"


class EvidenceType(str, Enum):
    """Evidence type enum."""
    TEXT = "text"
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"
    DOCUMENT = "document"
    CALL_TRANSCRIPT = "call_transcript"


class ResourceType(str, Enum):
    """Resource type enum."""
    POLICE = "police"
    AMBULANCE = "ambulance"
    FIRE_TRUCK = "fire_truck"
    SWAT = "swat"
    BOMB_SQUAD = "bomb_squad"
    K9_UNIT = "k9_unit"
    HELICOPTER = "helicopter"


class AlertSeverity(str, Enum):
    """Alert severity enum."""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


# Request Models
class NewCaseRequest(BaseModel):
    """Request to create a new case."""
    pass  # No body needed, case is auto-created


class StartCallRequest(BaseModel):
    """Request to start an emergency call."""
    pass  # No body needed, call is auto-initialized


class SendMessageRequest(BaseModel):
    """Request to send a message during a call."""
    message: str = Field(..., description="User message content", min_length=1)


class EndCallRequest(BaseModel):
    """Request to end a call."""
    pass  # No body needed


class SubmitEvidenceRequest(BaseModel):
    """Request to submit evidence (without file)."""
    evidence_type: EvidenceType = Field(..., description="Type of evidence")
    description: str = Field(..., description="Evidence description", min_length=1)


class SearchSimilarCasesRequest(BaseModel):
    """Request to search for similar cases."""
    use_sinkhorn: bool = Field(True, description="Use Sinkhorn algorithm for multi-evidence matching")
    top_k: int = Field(5, ge=1, le=10, description="Number of results to return")
    filters: Optional[Dict[str, str]] = Field(None, description="Optional filters (emergency_type, urgency_level)")


class VoiceTranscriptEntryRequest(BaseModel):
    """Single voice transcript entry."""
    speaker: str = Field(..., description="Speaker: 'user' or 'model'")
    text: str = Field(..., description="Transcript text")
    isComplete: bool = Field(True, description="Whether this turn is complete")


class VoiceAudioContextRequest(BaseModel):
    """Audio context detected during voice call."""
    emotionalTone: Optional[str] = Field(None, description="Detected emotional tone")
    backgroundSounds: Optional[List[str]] = Field(None, description="Detected background sounds")
    urgencyIndicators: Optional[List[str]] = Field(None, description="Urgency indicators detected")


class VoiceTranscriptRequest(BaseModel):
    """Request to submit voice transcript from live agent."""
    case_id: str = Field(..., description="Case identifier")
    location: Optional[str] = Field(None, description="Emergency location extracted from voice")
    emergency_type: Optional[str] = Field(None, description="Emergency type extracted from voice")
    transcript: List[VoiceTranscriptEntryRequest] = Field(..., description="Voice transcript entries")
    audio_context: VoiceAudioContextRequest = Field(..., description="Audio context information")
    timestamp: str = Field(..., description="Timestamp of dispatch trigger")
    trigger_dispatch: bool = Field(False, description="True when enough info gathered to trigger thinking LLM during call")
    end_call: bool = Field(False, description="True when voice session ends to trigger full workflow and store embeddings")


# Response Models
class MessageResponse(BaseModel):
    """Message in chat transcript."""
    role: str = Field(..., description="Role: user or assistant")
    content: str = Field(..., description="Message content")


class ResourceResponse(BaseModel):
    """Resource allocation response."""
    unit_id: str = Field(..., description="Unit identifier")
    type: ResourceType = Field(..., description="Resource type")
    status: str = Field(..., description="Resource status")
    eta: str = Field(..., description="Estimated time of arrival")
    destination: str = Field(..., description="Destination location")
    allocated_at: str = Field(..., description="Allocation timestamp")


class ActionResponse(BaseModel):
    """Action taken response."""
    agent: str = Field(..., description="Agent that took the action")
    action: str = Field(..., description="Action description")
    timestamp: str = Field(..., description="Action timestamp")


class AlertResponse(BaseModel):
    """Alert response."""
    type: str = Field(..., description="Alert type")
    severity: AlertSeverity = Field(..., description="Alert severity")
    message: str = Field(..., description="Alert message")


class InvestigationUpdateResponse(BaseModel):
    """Investigation update response."""
    investigator: str = Field(..., description="Investigator name")
    findings: str = Field(..., description="Investigation findings")
    timestamp: str = Field(..., description="Update timestamp")
    confidence: Optional[float] = Field(None, description="Confidence score")


class EvidenceResponse(BaseModel):
    """Evidence response."""
    evidence_id: Optional[str] = Field(None, description="Evidence ID")
    type: str = Field(..., description="Evidence type")
    description: str = Field(..., description="Evidence description")
    timestamp: str = Field(..., description="Evidence timestamp")
    file_name: Optional[str] = Field(None, description="File name if uploaded")
    from_neo4j: bool = Field(False, description="Whether from Neo4j or state")


class CaseInfoResponse(BaseModel):
    """Brief case information response."""
    case_id: str = Field(..., description="Case identifier")
    emergency_type: Optional[str] = Field(None, description="Emergency type")
    urgency_level: Optional[str] = Field(None, description="Urgency level")
    location: Optional[str] = Field(None, description="Location")
    created_at: Optional[str] = Field(None, description="Creation timestamp")


class CaseListResponse(BaseModel):
    """List of cases response."""
    cases: List[CaseInfoResponse] = Field(..., description="List of cases")
    total: int = Field(..., description="Total number of cases")


class EmergencyStateResponse(BaseModel):
    """Complete emergency state response."""
    case_id: str = Field(..., description="Case identifier")
    messages: List[MessageResponse] = Field(default_factory=list, description="Chat messages")
    emergency_type: Optional[str] = Field(None, description="Emergency type")
    urgency_level: Optional[str] = Field(None, description="Urgency level")
    location: Optional[str] = Field(None, description="Location")
    call_status: CallStatus = Field(CallStatus.IDLE, description="Call status")
    call_transcript: Optional[str] = Field(None, description="Full call transcript")
    resources_allocated: List[ResourceResponse] = Field(default_factory=list, description="Allocated resources")
    authorities_alerted: List[str] = Field(default_factory=list, description="Notified authorities")
    actions_taken: List[ActionResponse] = Field(default_factory=list, description="Actions taken")
    evidence_collected: List[EvidenceResponse] = Field(default_factory=list, description="Evidence collected")
    investigation_updates: List[InvestigationUpdateResponse] = Field(default_factory=list, description="Investigation updates")
    alerts: List[AlertResponse] = Field(default_factory=list, description="Alerts")
    summaries: Dict[str, str] = Field(default_factory=dict, description="Role-based summaries")
    similar_cases: List[Dict[str, Any]] = Field(default_factory=list, description="Similar cases")
    created_at: Optional[str] = Field(None, description="Creation timestamp")
    updated_at: Optional[str] = Field(None, description="Last update timestamp")


class SummaryResponse(BaseModel):
    """Role-based summary response."""
    role: Role = Field(..., description="Role for which summary is generated")
    summary: str = Field(..., description="Summary text")


class SimilarCaseResponse(BaseModel):
    """Similar case response."""
    id: str = Field(..., description="Case ID")
    score: float = Field(..., description="Similarity score")
    metadata: Dict[str, Any] = Field(..., description="Case metadata")


class SimilarCasesResponse(BaseModel):
    """List of similar cases response."""
    cases: List[SimilarCaseResponse] = Field(..., description="Similar cases")
    query_case_id: str = Field(..., description="Query case ID")


class GraphNodeResponse(BaseModel):
    """Knowledge graph node response."""
    id: str = Field(..., description="Node ID")
    label: str = Field(..., description="Node label")
    type: str = Field(..., description="Node type (entity/case/evidence)")


class GraphEdgeResponse(BaseModel):
    """Knowledge graph edge response."""
    from_: str = Field(..., alias="from", description="Source node ID")
    to: str = Field(..., description="Target node ID")
    type: str = Field(..., description="Relationship type")


class KnowledgeGraphResponse(BaseModel):
    """Knowledge graph response."""
    nodes: List[GraphNodeResponse] = Field(..., description="Graph nodes")
    edges: List[GraphEdgeResponse] = Field(..., description="Graph edges")


class EvidenceFileResponse(BaseModel):
    """Evidence file metadata response."""
    evidence_id: str = Field(..., description="Evidence ID")
    file_name: str = Field(..., description="File name")
    mime_type: str = Field(..., description="MIME type")
    size: Optional[int] = Field(None, description="File size in bytes")


class SearchResultCaseResponse(BaseModel):
    """Single case in search results with additional context."""
    case: SimilarCaseResponse = Field(..., description="Case information")
    evidence: List[EvidenceResponse] = Field(..., description="Evidence for this case")
    graph_context: Optional[KnowledgeGraphResponse] = Field(None, description="Knowledge graph context")


class SearchSimilarCasesResponse(BaseModel):
    """Search similar cases response with full context."""
    query_case_id: str = Field(..., description="Query case ID")
    results: List[SearchResultCaseResponse] = Field(..., description="Search results with context")
    search_method: str = Field(..., description="Search method used (sinkhorn/traditional)")


# WebSocket Message Models
class WSMessage(BaseModel):
    """WebSocket message."""
    type: str = Field(..., description="Message type")
    data: Dict[str, Any] = Field(..., description="Message data")


class WSResourceUpdate(BaseModel):
    """WebSocket resource update."""
    type: Literal["resource_update"] = "resource_update"
    resource: ResourceResponse = Field(..., description="Updated resource")


class WSAuthorityUpdate(BaseModel):
    """WebSocket authority update."""
    type: Literal["authority_update"] = "authority_update"
    authority: str = Field(..., description="Notified authority")


class WSLLMThinking(BaseModel):
    """WebSocket LLM thinking indicator."""
    type: Literal["llm_thinking"] = "llm_thinking"
    status: bool = Field(..., description="True if thinking, False if done")


class WSMessageUpdate(BaseModel):
    """WebSocket message update."""
    type: Literal["message_update"] = "message_update"
    message: MessageResponse = Field(..., description="New message")


class WSAgentProgress(BaseModel):
    """WebSocket message for agent processing progress."""
    type: Literal["agent_progress"] = "agent_progress"
    status: Literal["started", "in_progress", "completed", "error"] = Field(..., description="Progress status")
    stage: Literal["processing_transcript", "analyzing_transcript", "running_investigation", "done", "failed"] = Field(..., description="Current processing stage")
    message: Optional[str] = Field(None, description="Human-readable progress message")


class WSMetadataStatus(BaseModel):
    """WebSocket metadata status update."""
    type: Literal["metadata_status"] = "metadata_status"
    sufficient: bool = Field(..., description="True if metadata is sufficient")
    reasons: List[str] = Field(default_factory=list, description="List of reasons if insufficient")


class WSLocationUpdate(BaseModel):
    """WebSocket location update with confidence."""
    type: Literal["location_update"] = "location_update"
    location: str = Field(..., description="Location string")
    confidence: float = Field(..., description="Location confidence score")
    latitude: Optional[float] = Field(None, description="Latitude coordinate")
    longitude: Optional[float] = Field(None, description="Longitude coordinate")


class WSSummaryUpdate(BaseModel):
    """WebSocket summary update."""
    type: Literal["summary_update"] = "summary_update"
    role: str = Field(..., description="Role for the summary")
    summary: str = Field(..., description="Summary text")


class WSInvestigationUpdate(BaseModel):
    """WebSocket investigation update."""
    type: Literal["investigation_update"] = "investigation_update"
    investigator: str = Field(..., description="Investigator name")
    findings: str = Field(..., description="Investigation findings")
    confidence: Optional[float] = Field(None, description="Confidence score")
    timestamp: str = Field(..., description="Timestamp of the update")


# Error Response Models
class ErrorResponse(BaseModel):
    """Error response."""
    detail: str = Field(..., description="Error message")
    error_code: Optional[str] = Field(None, description="Error code")


class HealthResponse(BaseModel):
    """Health check response."""
    status: str = Field(..., description="Service status")
    version: str = Field(..., description="API version")
    timestamp: str = Field(..., description="Current timestamp")


# Location Map Models
class BoundingBoxResponse(BaseModel):
    """Bounding box coordinates for the map area."""
    south: float = Field(..., description="Southern latitude boundary")
    north: float = Field(..., description="Northern latitude boundary")
    west: float = Field(..., description="Western longitude boundary")
    east: float = Field(..., description="Eastern longitude boundary")


class LocationResponse(BaseModel):
    """Location response with coordinates."""
    location_id: str = Field(..., description="Location identifier")
    name: str = Field(..., description="Location name")
    latitude: Optional[float] = Field(None, description="Latitude coordinate")
    longitude: Optional[float] = Field(None, description="Longitude coordinate")
    category: Optional[str] = Field(None, description="Location category (pois, buildings, streets, etc.)")
    description: Optional[str] = Field(None, description="Location description")
    amenity: Optional[str] = Field(None, description="Amenity type")
    confidence: Optional[float] = Field(None, description="Confidence score for similarity search")


class MapResourceResponse(BaseModel):
    """Resource with coordinates for map display."""
    resource_id: str = Field(..., description="Resource identifier")
    unit_id: str = Field(..., description="Unit identifier")
    resource_type: str = Field(..., description="Resource type (police, ambulance, etc.)")
    status: str = Field(..., description="Resource status")
    latitude: float = Field(..., description="Latitude coordinate")
    longitude: float = Field(..., description="Longitude coordinate")
    location: str = Field(..., description="Location name/description")
    capacity: int = Field(..., description="Unit capacity")


class SimilarLocationResponse(BaseModel):
    """Similar location from vector search with confidence."""
    location_id: str = Field(..., description="Location identifier")
    name: str = Field(..., description="Location name")
    latitude: Optional[float] = Field(None, description="Latitude coordinate")
    longitude: Optional[float] = Field(None, description="Longitude coordinate")
    category: Optional[str] = Field(None, description="Location category")
    description: Optional[str] = Field(None, description="Location description")
    confidence: float = Field(..., description="Similarity confidence score (0-1)")
    full_description: Optional[str] = Field(None, description="Full location description")


class LocationSearchRequest(BaseModel):
    """Request to search for similar locations."""
    query: str = Field(..., description="Location description query (e.g., 'near coffee shop, cycle stand')")
    top_k: int = Field(5, ge=1, le=20, description="Number of results to return")


class LocationSearchResponse(BaseModel):
    """Response with similar locations from vector search."""
    query: str = Field(..., description="Original search query")
    locations: List[SimilarLocationResponse] = Field(..., description="Similar locations with confidence scores")


class MapDataResponse(BaseModel):
    """Complete map data with bounding box, locations, and resources."""
    bounding_box: BoundingBoxResponse = Field(..., description="Map bounding box")
    locations: List[LocationResponse] = Field(..., description="All seeded locations")
    resources: List[MapResourceResponse] = Field(..., description="All resources with coordinates")
