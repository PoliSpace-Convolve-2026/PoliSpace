"""
FastAPI main application for PoliSpace backend.

This module provides a production-ready REST API with 25+ endpoints for emergency
case management, real-time communication, evidence handling, and knowledge graph queries.
"""

import sys
import os
import logging
from typing import List, Optional, Dict, Any
from datetime import datetime
from pathlib import Path
import asyncio
from collections import defaultdict
from contextlib import asynccontextmanager
from multiprocessing import Process

from fastapi import FastAPI, HTTPException, UploadFile, File, Form, WebSocket, WebSocketDisconnect, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.encoders import jsonable_encoder
import uvicorn

# Add parent directory to path for imports
parent_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, parent_dir)

from backend.models.schemas import (
    # Request models
    NewCaseRequest,
    StartCallRequest,
    SendMessageRequest,
    EndCallRequest,
    SubmitEvidenceRequest,
    SearchSimilarCasesRequest,
    VoiceTranscriptRequest,
    # Response models
    EmergencyStateResponse,
    CaseInfoResponse,
    CaseListResponse,
    MessageResponse,
    ResourceResponse,
    ActionResponse,
    AlertResponse,
    InvestigationUpdateResponse,
    EvidenceResponse,
    SummaryResponse,
    SimilarCasesResponse,
    SimilarCaseResponse,
    SearchSimilarCasesResponse,
    SearchResultCaseResponse,
    KnowledgeGraphResponse,
    GraphNodeResponse,
    GraphEdgeResponse,
    EvidenceFileResponse,
    HealthResponse,
    ErrorResponse,
    # Location Map models
    BoundingBoxResponse,
    LocationResponse,
    MapResourceResponse,
    SimilarLocationResponse,
    LocationSearchRequest,
    LocationSearchResponse,
    MapDataResponse,
    # Enums
    Role,
    EmergencyType,
    UrgencyLevel,
    CallStatus,
    EvidenceType,
    ResourceType,
    AlertSeverity,
    # WebSocket models
    WSMessage,
    WSResourceUpdate,
    WSAuthorityUpdate,
    WSLLMThinking,
    WSMessageUpdate,
    WSAgentProgress,
)
from backend.services.cosmic_service import get_service, PoliSpaceService

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Resource release delay (2.5 minutes by default, can be overridden for testing)
RESOURCE_RELEASE_DELAY_SECONDS = int(os.environ.get("RESOURCE_RELEASE_DELAY_SECONDS", "150"))

# Metadata sufficiency thresholds
MIN_TRANSCRIPT_SEGMENTS = int(os.environ.get("MIN_TRANSCRIPT_SEGMENTS", "3"))
MIN_TRANSCRIPT_CHARS = int(os.environ.get("MIN_TRANSCRIPT_CHARS", "50"))
MIN_LOCATION_CONFIDENCE = float(os.environ.get("MIN_LOCATION_CONFIDENCE", "0.7"))
ALLOWED_EMERGENCY_TYPES = ["medical", "fire", "crime", "accident", "natural_disaster", "terrorism"]

# Service instance
service: Optional[PoliSpaceService] = None

# Background task tracking to prevent garbage collection
background_tasks: set = set()


def create_background_task(coro):
    """
    Create a background task with proper lifecycle management.
    
    Tracks the task to prevent garbage collection and automatically
    removes it from the set when complete.
    
    Args:
        coro: Coroutine to run in background
        
    Returns:
        The created task
    """
    task = asyncio.create_task(coro)
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)
    return task


def validate_metadata_sufficiency(state: Dict[str, Any], transcript_entries: List[Any]) -> tuple[bool, List[str]]:
    """
    Validate if metadata is sufficient to trigger the thinking LLM.
    
    Metadata is sufficient when:
    - location is present and passes validation
    - location_confidence >= threshold (if available)
    - emergency_type is present and in allowed enum
    - audio_context is present (structured) OR can be derived
    - transcript has enough content (min segments or min characters)
    
    Args:
        state: Case state dictionary
        transcript_entries: List of transcript entries
        
    Returns:
        Tuple of (is_sufficient: bool, reasons: List[str])
    """
    reasons = []
    
    # Check location
    location = state.get("location")
    if not location or location.strip() == "":
        reasons.append("location_missing")
    else:
        # Check location confidence if available
        location_confidence = state.get("location_confidence")
        if location_confidence is not None and location_confidence < MIN_LOCATION_CONFIDENCE:
            reasons.append(f"location_confidence_too_low_{location_confidence:.2f}<{MIN_LOCATION_CONFIDENCE}")
    
    # Check emergency_type
    emergency_type = state.get("emergency_type")
    if not emergency_type:
        reasons.append("emergency_type_missing")
    elif emergency_type not in ALLOWED_EMERGENCY_TYPES and emergency_type != "other":
        reasons.append(f"emergency_type_invalid_{emergency_type}")
    
    # Check audio_context (can be empty dict as default)
    audio_context = state.get("audio_context")
    if audio_context is None:
        # Set default empty audio context
        state["audio_context"] = {}
    
    # Check transcript sufficiency
    if len(transcript_entries) < MIN_TRANSCRIPT_SEGMENTS:
        reasons.append(f"transcript_too_short_{len(transcript_entries)}<{MIN_TRANSCRIPT_SEGMENTS}_segments")
    
    # Check transcript character count
    total_chars = sum(len(entry.get("text", "")) for entry in transcript_entries if isinstance(entry, dict))
    if total_chars < MIN_TRANSCRIPT_CHARS:
        reasons.append(f"transcript_too_short_{total_chars}<{MIN_TRANSCRIPT_CHARS}_chars")
    
    is_sufficient = len(reasons) == 0
    return is_sufficient, reasons


def check_and_fire_trigger_latch(case_id: str, svc: PoliSpaceService) -> bool:
    """
    Check if the trigger latch for a case has been fired, and fire it if not.
    
    This implements the TriggerLatch pattern using durable state to ensure the 
    thinking LLM is only triggered once per case during a voice call session.
    Works across restarts and multi-replica deployments.
    
    Note: Currently uses in-memory state via PoliSpaceService.active_states.
    Modifications to state dictionary persist because Python dictionaries are 
    mutable references. For production with multiple replicas, this should be
    backed by Redis or similar distributed store.
    
    Args:
        case_id: Case identifier
        svc: Service instance to access durable state
        
    Returns:
        True if this is the first fire (should trigger thinking LLM), 
        False if already fired (skip thinking LLM)
    """
    state = svc.get_case_state(case_id)
    if not state:
        return False
    
    if state.get("thinking_dispatch_fired", False):
        return False  # Already fired, skip
    
    # Mark as fired in state (persists via mutable dict reference in active_states)
    state["thinking_dispatch_fired"] = True
    return True  # First fire, proceed


def reset_trigger_latch(case_id: str, svc: PoliSpaceService) -> None:
    """
    Reset the trigger latch for a case.
    
    Call this when a call ends to allow the latch to fire again
    for a new call session. Also resets the process-level latch.
    
    Args:
        case_id: Case identifier
        svc: Service instance to access durable state
    """
    state = svc.get_case_state(case_id)
    if state:
        if "thinking_dispatch_fired" in state:
            state["thinking_dispatch_fired"] = False
        if "thinking_llm_process_started" in state:
            state["thinking_llm_process_started"] = False
        if "metadata_extraction_complete" in state:
            state["metadata_extraction_complete"] = False


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup and shutdown events."""
    # Startup
    global service
    try:
        service = get_service()
        logger.info("PoliSpace service initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize service: {e}")
        raise
    
    yield
    
    # Shutdown
    logger.info("PoliSpace service shutting down")


# Initialize FastAPI app
app = FastAPI(
    title="PoliSpace API",
    description="Advanced Emergency Response System with AI-powered dispatch and case management",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# WebSocket connection manager
class ConnectionManager:
    """Manage WebSocket connections for real-time updates."""
    
    def __init__(self):
        self.active_connections: Dict[str, List[WebSocket]] = defaultdict(list)
    
    async def connect(self, websocket: WebSocket, case_id: str):
        """Accept and register a WebSocket connection."""
        await websocket.accept()
        self.active_connections[case_id].append(websocket)
        logger.info(f"WebSocket connected for case {case_id}")
    
    def disconnect(self, websocket: WebSocket, case_id: str):
        """Remove a WebSocket connection."""
        if case_id in self.active_connections:
            self.active_connections[case_id].remove(websocket)
            logger.info(f"WebSocket disconnected for case {case_id}")
    
    async def send_message(self, message: Dict[str, Any], case_id: str):
        """Send message to all connections for a case."""
        if case_id in self.active_connections:
            disconnected = []
            for connection in self.active_connections[case_id]:
                try:
                    await connection.send_json(message)
                except Exception as e:
                    logger.error(f"Error sending message: {e}")
                    disconnected.append(connection)
            
            # Clean up disconnected connections
            for conn in disconnected:
                self.disconnect(conn, case_id)
    
    async def broadcast(self, message: Dict[str, Any]):
        """Broadcast message to all connections."""
        for case_id in self.active_connections:
            await self.send_message(message, case_id)


manager = ConnectionManager()


# Helper functions
def get_service_instance() -> PoliSpaceService:
    """Get service instance with error handling."""
    if service is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service not initialized"
        )
    return service


def convert_state_to_response(state: Dict[str, Any]) -> EmergencyStateResponse:
    """Convert EmergencyState dict to response model."""

    def _normalize_evidence(ev: Dict[str, Any]) -> EvidenceResponse:
        """Ensure evidence payload has required fields and sensible defaults."""
        if ev is None:
            ev = {}
        data = dict(ev)
        data.setdefault("type", data.get("evidence_type", "unknown"))
        data.setdefault("description", data.get("summary", ""))
        data.setdefault("timestamp", data.get("created_at", datetime.utcnow().isoformat()))
        if "file_name" not in data and "file_path" in data:
            data["file_name"] = data.get("file_path")
        return EvidenceResponse(**data)

    return EmergencyStateResponse(
        case_id=state.get("case_id", ""),
        messages=[
            MessageResponse(role=msg.get("role", ""), content=msg.get("content", ""))
            for msg in state.get("messages", [])
        ],
        emergency_type=state.get("emergency_type"),
        urgency_level=state.get("urgency_level"),
        location=state.get("location"),
        call_status=CallStatus(state.get("call_status") or "idle"),
        call_transcript=state.get("call_transcript"),
        resources_allocated=[
            ResourceResponse(**res) for res in state.get("resources_allocated", [])
        ],
        authorities_alerted=state.get("authorities_alerted", []),
        actions_taken=[
            ActionResponse(**action) for action in state.get("actions_taken", [])
        ],
        evidence_collected=[
            _normalize_evidence(ev) for ev in state.get("evidence_collected", [])
        ],
        investigation_updates=[
            InvestigationUpdateResponse(**update)
            for update in state.get("investigation_updates", [])
        ],
        alerts=[AlertResponse(**alert) for alert in state.get("alerts", [])],
        summaries=state.get("summaries", {}),
        similar_cases=state.get("similar_cases", []),
        created_at=state.get("created_at"),
        updated_at=state.get("updated_at")
    )


# ============================================================================
# HEALTH CHECK
# ============================================================================

@app.get("/api/health", response_model=HealthResponse, tags=["System"])
async def health_check():
    """
    Health check endpoint.
    
    Returns service status, version, and current timestamp.
    """
    return HealthResponse(
        status="healthy",
        version="1.0.0",
        timestamp=datetime.utcnow().isoformat()
    )


# ============================================================================
# CASE MANAGEMENT ENDPOINTS
# ============================================================================

@app.post(
    "/api/cases/new",
    response_model=EmergencyStateResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Cases"],
    summary="Create a new emergency case"
)
async def create_new_case(request: NewCaseRequest = None):
    """
    Create a new emergency case.
    
    Initializes a new case with a unique ID and returns the initial state.
    """
    try:
        svc = get_service_instance()
        state = svc.create_new_case()
        logger.info(f"Created new case: {state.get('case_id')}")
        return convert_state_to_response(state)
    except Exception as e:
        logger.error(f"Error creating new case: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create new case: {str(e)}"
        )


@app.get(
    "/api/cases",
    response_model=CaseListResponse,
    tags=["Cases"],
    summary="List all cases"
)
async def list_cases(limit: int = Query(50, ge=1, le=100)):
    """
    List all cases.
    
    Returns a list of case metadata including ID, type, urgency, and location.
    
    Args:
        limit: Maximum number of cases to return (1-100)
    """
    try:
        svc = get_service_instance()
        cases = svc.list_cases(limit=limit)
        
        case_list = [
            CaseInfoResponse(
                case_id=case.get("case_id", ""),
                emergency_type=case.get("emergency_type"),
                urgency_level=case.get("urgency_level"),
                location=case.get("location"),
                created_at=case.get("created_at")
            )
            for case in cases
        ]
        
        return CaseListResponse(cases=case_list, total=len(case_list))
    except Exception as e:
        logger.error(f"Error listing cases: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list cases: {str(e)}"
        )


@app.get(
    "/api/cases/{case_id}/info",
    response_model=CaseInfoResponse,
    tags=["Cases"],
    summary="Get brief case information"
)
async def get_case_info(case_id: str):
    """
    Get brief case information.
    
    Returns case ID, emergency type, urgency level, and location.
    """
    try:
        svc = get_service_instance()
        case_info = svc.get_case_info(case_id)
        
        if not case_info:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Case {case_id} not found"
            )
        
        return CaseInfoResponse(**case_info)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting case info: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get case info: {str(e)}"
        )


@app.get(
    "/api/cases/{case_id}/state",
    response_model=EmergencyStateResponse,
    tags=["Cases"],
    summary="Get complete case state"
)
async def get_case_state(case_id: str):
    """
    Get complete case state.
    
    Returns all information about a case including messages, resources,
    evidence, and investigation updates.
    """
    try:
        svc = get_service_instance()
        state = svc.get_case_state(case_id)
        
        if not state:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Case {case_id} not found"
            )
        
        return convert_state_to_response(state)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting case state: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get case state: {str(e)}"
        )


@app.get(
    "/api/cases/{case_id}/summary",
    response_model=SummaryResponse,
    tags=["Cases"],
    summary="Get role-based case summary"
)
async def get_case_summary(case_id: str, role: Role = Query(..., description="Role for summary")):
    """
    Get role-based summary for a case.
    
    Generates a summary tailored to a specific role (Dispatcher, Superintendent, etc.)
    """
    try:
        svc = get_service_instance()
        summary = svc.get_case_summary(case_id, role.value)
        
        if summary is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Case {case_id} not found or summary not available"
            )
        
        return SummaryResponse(role=role, summary=summary)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting case summary: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get case summary: {str(e)}"
        )


@app.get(
    "/api/cases/{case_id}/similar",
    response_model=SimilarCasesResponse,
    tags=["Cases"],
    summary="Get similar cases"
)
async def get_similar_cases(case_id: str, limit: int = Query(3, ge=1, le=10)):
    """
    Get similar cases.
    
    Returns cases similar to the query case based on stored similarity scores.
    """
    try:
        svc = get_service_instance()
        similar = svc.get_similar_cases(case_id, limit=limit)
        
        cases = [
            SimilarCaseResponse(
                id=case.get("id", ""),
                score=case.get("score", 0.0),
                metadata=case.get("metadata", {})
            )
            for case in similar
        ]
        
        return SimilarCasesResponse(cases=cases, query_case_id=case_id)
    except Exception as e:
        logger.error(f"Error getting similar cases: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get similar cases: {str(e)}"
        )


# ============================================================================
# EMERGENCY CALL ENDPOINTS
# ============================================================================

@app.post(
    "/api/calls/{case_id}/start",
    response_model=EmergencyStateResponse,
    tags=["Calls"],
    summary="Start emergency call"
)
async def start_call(case_id: str, request: StartCallRequest = None):
    """
    Start an emergency call.
    
    Initializes the call with a greeting message and sets call status to active.
    """
    try:
        svc = get_service_instance()
        state = svc.start_call(case_id)
        
        # Notify WebSocket clients
        await manager.send_message(
            {"type": "call_started", "case_id": case_id},
            case_id
        )
        
        logger.info(f"Started call for case {case_id}")
        return convert_state_to_response(state)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error starting call: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to start call: {str(e)}"
        )


@app.post(
    "/api/calls/{case_id}/message",
    response_model=EmergencyStateResponse,
    tags=["Calls"],
    summary="Send message during call"
)
async def send_message(case_id: str, request: SendMessageRequest):
    """
    Send a message during an emergency call.
    
    Processes the message through the AI workflow, which may allocate resources,
    notify authorities, and update the case state.
    """
    try:
        svc = get_service_instance()
        
        # Notify WebSocket clients that LLM is thinking
        await manager.send_message(
            {"type": "llm_thinking", "status": True},
            case_id
        )
        
        state = svc.send_message(case_id, request.message)
        
        # Notify WebSocket clients that LLM is done
        await manager.send_message(
            {"type": "llm_thinking", "status": False},
            case_id
        )
        
        # Send updates for new resources
        for resource in state.get("resources_allocated", [])[-1:]:  # Last added
            await manager.send_message(
                {"type": "resource_update", "resource": resource},
                case_id
            )
        
        # Send updates for new authorities
        authorities = state.get("authorities_alerted", [])
        if authorities:
            await manager.send_message(
                {"type": "authority_update", "authority": authorities[-1]},
                case_id
            )
        
        # Send message update
        messages = state.get("messages", [])
        if messages:
            await manager.send_message(
                {"type": "message_update", "message": messages[-1]},
                case_id
            )
        
        logger.info(f"Processed message for case {case_id}")
        return convert_state_to_response(state)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error sending message: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to send message: {str(e)}"
        )


async def delayed_resource_release(case_id: str, delay_seconds: int):
    """
    Background task to release resources after a delay.
    
    Args:
        case_id: Case identifier
        delay_seconds: Delay in seconds before releasing resources
    """
    try:
        await asyncio.sleep(delay_seconds)
        svc = get_service_instance()
        released_count = svc.kb.release_resources_for_case(case_id)
        
        if released_count > 0:
            logger.info(f"Auto-released {released_count} resources for case {case_id} after {delay_seconds}s delay")
            # Notify WebSocket clients about resource release
            await manager.send_message(
                {
                    "type": "resource_released",
                    "case_id": case_id,
                    "count": released_count,
                    "reason": "automatic_lease_expiry"
                },
                case_id
            )
    except Exception as e:
        logger.error(f"Error in delayed resource release for case {case_id}: {e}")


async def process_evidence_investigation_background(
    case_id: str,
    svc: PoliSpaceService,
    evidence_type: str,
    description: str,
    file_path: Optional[str]
):
    """
    Background task to process evidence investigation without blocking the event loop.
    
    This function:
    1. Runs the investigator module with new evidence
    2. Optionally runs summary agent if needed
    3. Sends WebSocket progress updates
    
    Args:
        case_id: Case identifier
        svc: PoliSpaceService instance
        evidence_type: Type of evidence
        description: Evidence description
        file_path: Optional file path
    """
    try:
        # Send progress update
        await manager.send_message(
            {
                "type": "agent_progress",
                "status": "in_progress",
                "stage": "investigating_evidence",
                "message": "Investigating new evidence..."
            },
            case_id
        )
        
        # Run investigation in executor to avoid blocking event loop
        loop = asyncio.get_event_loop()
        state = await loop.run_in_executor(
            None,
            svc.submit_evidence,
            case_id,
            evidence_type,
            description,
            file_path
        )
        
        # Send completion
        await manager.send_message(
            {
                "type": "agent_progress",
                "status": "completed",
                "stage": "investigating_evidence",
                "message": "Evidence investigation completed"
            },
            case_id
        )
        
        # Send investigation updates
        investigation_updates = state.get("investigation_updates", [])
        if investigation_updates:
            for update in investigation_updates[-3:]:  # Send last 3 updates
                await manager.send_message(
                    {"type": "investigation_update", "update": update},
                    case_id
                )
        
        logger.info(f"Background evidence investigation completed for case {case_id}")
        
    except Exception as e:
        error_id = f"ERR_EVIDENCE_INVESTIGATION_BG_{case_id[:8]}"
        logger.error(
            f"[{error_id}] Error in background evidence investigation for case {case_id}: {e}",
            exc_info=True,
            extra={
                "error_id": error_id,
                "case_id": case_id,
                "error_type": type(e).__name__,
                "error_context": "background_evidence_investigation",
                "evidence_type": evidence_type
            }
        )
        # Send error progress update
        await manager.send_message(
            {
                "type": "agent_progress",
                "status": "error",
                "stage": "investigating_evidence",
                "message": f"Error investigating evidence: {str(e)} (Error ID: {error_id})"
            },
            case_id
        )


async def process_trigger_dispatch_background(
    case_id: str,
    svc: PoliSpaceService,
    combined_message: str
):
    """
    Background task to process trigger dispatch without blocking the event loop.
    
    This function runs the thinking LLM in the background and sends WebSocket updates
    to keep the frontend informed. This allows the API to return immediately while
    processing continues in the background.
    
    Args:
        case_id: Case identifier
        svc: PoliSpaceService instance
        combined_message: Message with transcript and context for thinking LLM
    """
    try:
        # Send progress update
        await manager.send_message(
            {
                "type": "agent_progress",
                "status": "in_progress",
                "stage": "thinking_llm",
                "message": "Analyzing emergency and allocating resources..."
            },
            case_id
        )
        
        # Run blocking send_message operation in executor to avoid blocking event loop
        # This is where the thinking LLM runs in the emergency_call_agent
        loop = asyncio.get_event_loop()
        state = await loop.run_in_executor(None, svc.send_message, case_id, combined_message)
        
        # Notify WebSocket clients that LLM is done
        await manager.send_message(
            {"type": "llm_thinking", "status": False},
            case_id
        )
        
        # Send progress completion
        await manager.send_message(
            {
                "type": "agent_progress",
                "status": "completed",
                "stage": "thinking_llm",
                "message": "Resources allocated successfully"
            },
            case_id
        )
        
        # Send updates for new resources
        for resource in state.get("resources_allocated", [])[-3:]:  # Send last 3 resources
            await manager.send_message(
                {"type": "resource_update", "resource": resource},
                case_id
            )
        
        # Send updates for new authorities
        authorities = state.get("authorities_alerted", [])
        if authorities:
            for authority in authorities[-3:]:  # Send last 3 authorities
                await manager.send_message(
                    {"type": "authority_update", "authority": authority},
                    case_id
                )
        
        # Send message update
        messages = state.get("messages", [])
        if messages:
            await manager.send_message(
                {"type": "message_update", "message": messages[-1]},
                case_id
            )
        
        # Send location update if location confidence is available
        if state.get("location_confidence") is not None:
            await manager.send_message(
                {
                    "type": "location_update",
                    "location": state.get("location_match") or state.get("location", ""),
                    "confidence": state.get("location_confidence", 0.0),
                    "latitude": state.get("caller_latitude"),
                    "longitude": state.get("caller_longitude")
                },
                case_id
            )
        
        logger.info(f"Background trigger dispatch processing completed successfully for case {case_id}")
        
    except Exception as e:
        error_id = f"ERR_TRIGGER_DISPATCH_BG_{case_id[:8]}"
        logger.error(
            f"[{error_id}] Error in background trigger dispatch processing for case {case_id}: {e}", 
            exc_info=True,
            extra={
                "error_id": error_id,
                "case_id": case_id,
                "error_type": type(e).__name__,
                "error_context": "background_trigger_dispatch",
                "has_state": svc.get_case_state(case_id) is not None if svc else False
            }
        )
        # Send error progress update
        await manager.send_message(
            {
                "type": "agent_progress",
                "status": "error",
                "stage": "thinking_llm",
                "message": f"Error processing emergency: {str(e)} (Error ID: {error_id})"
            },
            case_id
        )
        # Still send LLM thinking done to unblock UI
        await manager.send_message(
            {"type": "llm_thinking", "status": False},
            case_id
        )


async def process_voice_call_end_background(
    case_id: str,
    svc: PoliSpaceService,
    final_message: str,
    request_location: Optional[str],
    request_emergency_type: Optional[str]
):
    """
    Background task to process voice call end without blocking the event loop.
    
    This function:
    1. Ends the call (lightweight operation)
    2. Launches a SEPARATE PROCESS for the heavy workflow
    3. Sends WebSocket progress updates from main process
    
    The heavy workflow (trigger → alert → investigate → summarize) runs in a 
    completely separate process to avoid blocking the FastAPI backend.
    
    Args:
        case_id: Case identifier
        svc: PoliSpaceService instance
        final_message: Final transcript message
        request_location: Location from the request
        request_emergency_type: Emergency type from the request
    """
    try:
        # Send initial progress update
        await manager.send_message(
            {
                "type": "agent_progress",
                "status": "started",
                "stage": "processing_transcript",
                "message": "Starting emergency call processing..."
            },
            case_id
        )
        
        # Stage 1: Analyzing transcript (quick operation)
        await manager.send_message(
            {
                "type": "agent_progress",
                "status": "in_progress",
                "stage": "analyzing_transcript",
                "message": "Analyzing call transcript..."
            },
            case_id
        )
        
        # Process the final message to update transcript (fast)
        loop = asyncio.get_event_loop()
        state = await loop.run_in_executor(None, svc.send_message, case_id, final_message)
        
        # End the call (lightweight operation)
        state = await loop.run_in_executor(None, svc.end_call, case_id)
        
        # Stage 2: Launch SEPARATE PROCESS for heavy workflow
        await manager.send_message(
            {
                "type": "agent_progress",
                "status": "in_progress",
                "stage": "running_investigation",
                "message": "Running investigation workflow in background..."
            },
            case_id
        )
        
        # Start the post-call workflow in a separate process
        # This runs trigger → alert → investigate → summarize completely isolated
        # Process is daemonized for automatic cleanup when main process exits
        # Note: For production, consider using a process pool for better resource management
        process = Process(
            target=_post_call_workflow_worker,
            args=(case_id, dict(state)),
            name=f"PostCallWorkflow-{case_id[:8]}"
        )
        process.daemon = True
        process.start()
        
        logger.info(f"✓ Started post-call workflow process (PID: {process.pid}) for case {case_id}")
        
        # Send immediate completion - the workflow continues in background
        await manager.send_message(
            {
                "type": "agent_progress",
                "status": "completed",
                "stage": "done",
                "message": "Emergency call processing initiated - workflow running in background"
            },
            case_id
        )
        
        # Send LLM thinking done
        await manager.send_message(
            {"type": "llm_thinking", "status": False},
            case_id
        )
        
        # Send call ended notification
        await manager.send_message(
            {"type": "call_ended", "case_id": case_id},
            case_id
        )
        
        # Send message update
        messages = state.get("messages", [])
        if messages:
            await manager.send_message(
                {"type": "message_update", "message": messages[-1]},
                case_id
            )
        
        # Location update if available
        if state.get("location_confidence") is not None:
            await manager.send_message(
                {
                    "type": "location_update",
                    "location": state.get("location_match") or state.get("location", ""),
                    "confidence": state.get("location_confidence", 0.0),
                    "latitude": state.get("caller_latitude"),
                    "longitude": state.get("caller_longitude")
                },
                case_id
            )
        
        logger.info(f"Background call end processing completed - workflow continues in separate process for case {case_id}")
        
    except Exception as e:
        error_id = f"ERR_VOICE_CALL_END_BG_{case_id[:8]}"
        logger.error(
            f"[{error_id}] Error in background voice call processing for case {case_id}: {e}", 
            exc_info=True,
            extra={
                "error_id": error_id,
                "case_id": case_id,
                "error_type": type(e).__name__,
                "error_context": "background_voice_call_end",
                "request_location": request_location,
                "request_emergency_type": request_emergency_type,
                "has_state": svc.get_case_state(case_id) is not None if svc else False
            }
        )
        # Send error progress update
        await manager.send_message(
            {
                "type": "agent_progress",
                "status": "error",
                "stage": "processing_transcript",
                "message": f"Error processing call end: {str(e)} (Error ID: {error_id})"
            },
            case_id
        )
        # Still send LLM thinking done to unblock UI
        await manager.send_message(
            {"type": "llm_thinking", "status": False},
            case_id
        )


async def process_end_call_background(case_id: str, svc: PoliSpaceService):
    """
    Background task to process end call for text chat without blocking the event loop.
    
    This function runs the post-call workflow in a separate process:
    1. Launches a SEPARATE PROCESS for the heavy workflow
    2. Sends WebSocket progress updates from main process
    
    The heavy workflow (trigger → alert → investigate → summarize) runs in a 
    completely separate process to avoid blocking the FastAPI backend.
    
    Args:
        case_id: Case identifier
        svc: PoliSpaceService instance
    """
    try:
        # Send initial progress update
        await manager.send_message(
            {
                "type": "agent_progress",
                "status": "started",
                "stage": "processing_call_end",
                "message": "Processing call end and starting investigation..."
            },
            case_id
        )
        
        # Get current state
        state = svc.get_case_state(case_id)
        if not state:
            logger.error(f"Case {case_id} not found for end call processing")
            await manager.send_message(
                {"type": "llm_thinking", "status": False},
                case_id
            )
            return
        
        # Stage 1: Running investigation workflow
        await manager.send_message(
            {
                "type": "agent_progress",
                "status": "in_progress",
                "stage": "running_investigation",
                "message": "Running investigation workflow in background..."
            },
            case_id
        )
        
        # Start the post-call workflow in a separate process
        # This runs trigger → alert → investigate → summarize completely isolated
        # Process is daemonized for automatic cleanup when main process exits
        # Note: For production, consider using a process pool for better resource management
        process = Process(
            target=_post_call_workflow_worker,
            args=(case_id, dict(state)),
            name=f"PostCallWorkflow-{case_id[:8]}"
        )
        process.daemon = True
        process.start()
        
        logger.info(f"✓ Started post-call workflow process (PID: {process.pid}) for case {case_id}")
        
        # Send immediate completion - the workflow continues in background
        await manager.send_message(
            {
                "type": "agent_progress",
                "status": "completed",
                "stage": "done",
                "message": "Investigation workflow initiated - processing in background"
            },
            case_id
        )
        
        # Send LLM thinking done
        await manager.send_message(
            {"type": "llm_thinking", "status": False},
            case_id
        )
        
        # Send message update
        messages = state.get("messages", [])
        if messages:
            await manager.send_message(
                {"type": "message_update", "message": messages[-1]},
                case_id
            )
        
        # Location update if available
        if state.get("location_confidence") is not None:
            await manager.send_message(
                {
                    "type": "location_update",
                    "location": state.get("location_match") or state.get("location", ""),
                    "confidence": state.get("location_confidence", 0.0),
                    "latitude": state.get("caller_latitude"),
                    "longitude": state.get("caller_longitude")
                },
                case_id
            )
        
        logger.info(f"Background end call processing completed - workflow continues in separate process for case {case_id}")
        
    except Exception as e:
        error_id = f"ERR_END_CALL_BG_{case_id[:8]}"
        logger.error(
            f"[{error_id}] Error in background end call processing for case {case_id}: {e}", 
            exc_info=True,
            extra={
                "error_id": error_id,
                "case_id": case_id,
                "error_type": type(e).__name__,
                "error_context": "background_end_call",
                "has_state": svc.get_case_state(case_id) is not None if svc else False
            }
        )
        # Send error progress update
        await manager.send_message(
            {
                "type": "agent_progress",
                "status": "error",
                "stage": "processing_call_end",
                "message": f"Error processing call end: {str(e)} (Error ID: {error_id})"
            },
            case_id
        )
        # Still send LLM thinking done to unblock UI
        await manager.send_message(
            {"type": "llm_thinking", "status": False},
            case_id
        )


def _post_call_workflow_worker(case_id: str, state_dict: Dict[str, Any]):
    """
    Worker process for post-call workflow execution.
    
    This runs in a completely separate process from the main FastAPI backend.
    It performs the full workflow:
    1. Trigger agent
    2. Alert agent
    3. Investigation
    4. Summary generation
    5. Writes results to local files for frontend consumption
    
    Args:
        case_id: Case identifier
        state_dict: State dictionary
    """
    # Setup logging for subprocess
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - [POST-CALL-PROCESS] - %(name)s - %(levelname)s - %(message)s'
    )
    logger = logging.getLogger(__name__)
    
    logger.info(f"🔄 Post-call workflow process started for case {case_id}")
    
    try:
        # Import here to avoid issues in main process
        from agents.workflow import get_workflow
        from utils.case_state_logger import write_case_state_update
        
        # Get workflow instance
        workflow = get_workflow()
        
        # Run the post-call workflow
        # This includes: trigger → alert → investigate → summarize
        logger.info(f"🔄 Running full post-call workflow for case {case_id}")
        result_state = workflow.run_post_call_workflow(state_dict)
        
        logger.info(f"✅ Post-call workflow completed successfully for case {case_id}")
        logger.info(f"  - Resources allocated: {len(result_state.get('resources_allocated', []))}")
        logger.info(f"  - Authorities alerted: {len(result_state.get('authorities_alerted', []))}")
        logger.info(f"  - Investigations: {len(result_state.get('investigation_updates', []))}")
        logger.info(f"  - Summaries: {len(result_state.get('summaries', {}))}")
        
        # Write all results to local file for frontend consumption
        # This enables the frontend to retrieve the complete workflow results
        write_case_state_update(
            case_id=case_id,
            update_type="full_state",
            data={
                "resources_allocated": result_state.get("resources_allocated", []),
                "authorities_alerted": result_state.get("authorities_alerted", []),
                "investigation_updates": result_state.get("investigation_updates", []),
                "summaries": result_state.get("summaries", {}),
                "workflow_complete": result_state.get("workflow_complete", True),
                "emergency_type": result_state.get("emergency_type"),
                "urgency_level": result_state.get("urgency_level"),
                "location": result_state.get("location"),
                "call_transcript": result_state.get("call_transcript"),
                "similar_cases": result_state.get("similar_cases", []),
            }
        )
        logger.info(f"🔄 Written full workflow results to local file for case {case_id}")
        
    except Exception as e:
        logger.error(f"🔄 Error in post-call workflow process for case {case_id}: {e}", exc_info=True)
    finally:
        logger.info(f"🔄 Post-call workflow process exiting for case {case_id}")


# ============================================================================
# VOICE TRANSCRIPT ENDPOINT
# ============================================================================


@app.post(
    "/api/calls/{case_id}/end",
    response_model=EmergencyStateResponse,
    tags=["Calls"],
    summary="End emergency call"
)
async def end_call(case_id: str, request: EndCallRequest = None):
    """
    End an emergency call.
    
    NOTE: For voice calls using the live agent, prefer using the voice-transcript 
    endpoint with end_call=True, which handles full transcript storage and workflow processing.
    
    This endpoint is primarily for text chat or legacy integrations.
    Triggers the full workflow: alert authorities, investigate evidence, and generate summaries.
    Schedules automatic resource release after a delay.
    """
    try:
        svc = get_service_instance()
        
        # Mark call as ended (lightweight operation)
        state = svc.end_call(case_id)
        
        # Reset the trigger latch for this case to allow future calls
        reset_trigger_latch(case_id, svc)
        
        # Schedule delayed resource release (fire-and-forget background task with proper tracking)
        # Errors are logged within the task itself
        create_background_task(delayed_resource_release(case_id, RESOURCE_RELEASE_DELAY_SECONDS))
        logger.info(f"Scheduled resource release for case {case_id} in {RESOURCE_RELEASE_DELAY_SECONDS}s")
        
        # Notify WebSocket clients that LLM is processing
        await manager.send_message(
            {"type": "llm_thinking", "status": True},
            case_id
        )
        
        # Trigger post-call workflow in background (non-blocking)
        # This runs: thinking LLM → trigger → alert → investigate → summarize
        create_background_task(
            process_end_call_background(case_id, svc)
        )
        
        # Notify WebSocket clients that call ended
        await manager.send_message(
            {"type": "call_ended", "case_id": case_id},
            case_id
        )
        
        logger.info(f"Ended call for case {case_id} - post-call workflow started in background")
        return convert_state_to_response(state)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error ending call: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to end call: {str(e)}"
        )


@app.post(
    "/api/calls/{case_id}/voice-transcript",
    response_model=EmergencyStateResponse,
    tags=["Calls"],
    summary="Submit voice transcript from live agent"
)
async def submit_voice_transcript(case_id: str, request: VoiceTranscriptRequest):
    """
    Submit voice transcript from the live voice agent.
    
    This endpoint receives transcripts from the Gemini Live Audio agent at multiple points:
    1. Heartbeat updates (trigger_dispatch=False, end_call=False): Periodic transcript/audio_context updates
    2. trigger_dispatch=True: Triggers thinking LLM in background during active call (non-blocking)
    3. end_call=True: Stores transcript to embeddings and runs full workflow in background (non-blocking)
    
    All requests persist transcript and audio_context to state. Background processing runs based on flags.
    
    IMPORTANT: This endpoint returns immediately without waiting for LLM processing to complete,
    preventing frontend hangs. Processing status and results are communicated via WebSocket updates.
    """
    try:
        svc = get_service_instance()
        
        # Start the call if not already active
        state = svc.get_case_state(case_id)
        if not state:
            error_id = f"ERR_CASE_NOT_FOUND_{case_id[:8]}"
            logger.error(
                f"[{error_id}] Case not found for voice transcript: {case_id}",
                extra={
                    "error_id": error_id,
                    "case_id": case_id,
                    "error_type": "CaseNotFound",
                    "error_context": "voice_transcript_case_lookup",
                    "trigger_dispatch": request.trigger_dispatch,
                    "end_call": request.end_call
                }
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Case {case_id} not found (Error ID: {error_id})"
            )
        
        if state.get("call_status") == "idle":
            try:
                state = svc.start_call(case_id)
                logger.info(f"Started call for case {case_id} from voice transcript endpoint")
            except Exception as e:
                error_id = f"ERR_START_CALL_{case_id[:8]}"
                logger.error(
                    f"[{error_id}] Failed to start call for case {case_id}: {e}",
                    exc_info=True,
                    extra={
                        "error_id": error_id,
                        "case_id": case_id,
                        "error_type": type(e).__name__,
                        "error_context": "voice_transcript_start_call"
                    }
                )
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Failed to start call: {str(e)} (Error ID: {error_id})"
                )
        
        # ALWAYS persist audio context in state (for heartbeat, dispatch, and end_call)
        # Update through service to ensure persistence
        if "audio_context" not in state:
            state["audio_context"] = {}
        state["audio_context"] = {
            "emotionalTone": request.audio_context.emotionalTone,
            "backgroundSounds": request.audio_context.backgroundSounds or [],
            "urgencyIndicators": request.audio_context.urgencyIndicators or []
        }
        
        # ALWAYS persist location and emergency_type if provided (for heartbeat, dispatch, and end_call)
        if request.location:
            state["location"] = request.location
        if request.emergency_type:
            state["emergency_type"] = request.emergency_type
        
        # Build a combined message from the voice transcript
        # Include audio context as part of the message for the thinking LLM
        audio_context_parts = []
        if request.audio_context.emotionalTone:
            audio_context_parts.append(f"Emotional tone: {request.audio_context.emotionalTone}")
        if request.audio_context.backgroundSounds:
            audio_context_parts.append(f"Background sounds: {', '.join(request.audio_context.backgroundSounds)}")
        if request.audio_context.urgencyIndicators:
            audio_context_parts.append(f"Urgency indicators: {', '.join(request.audio_context.urgencyIndicators)}")
        
        audio_context_str = " | ".join(audio_context_parts) if audio_context_parts else "No additional audio context"
        
        # Format transcript for processing
        transcript_lines = []
        for entry in request.transcript:
            speaker = "Caller" if entry.speaker == "user" else "Dispatcher"
            transcript_lines.append(f"{speaker}: {entry.text}")
        
        transcript_text = "\n".join(transcript_lines)
        
        # ALWAYS persist transcript to state (for heartbeat, dispatch, and end_call)
        state["voice_transcript"] = transcript_text
        state["voice_transcript_entries"] = [
            {"speaker": entry.speaker, "text": entry.text, "isComplete": entry.isComplete}
            for entry in request.transcript
        ]
        
        # Determine request type for logging
        if request.end_call:
            request_type = "end_call"
        elif request.trigger_dispatch:
            request_type = "trigger_dispatch"
        else:
            # NOTE: This is now deprecated - no heartbeat updates should be sent
            # This branch is kept for backward compatibility but should not be used
            request_type = "heartbeat_deprecated"
        
        logger.info(
            f"Voice transcript update for case {case_id}: type={request_type}, "
            f"transcript_entries={len(request.transcript)}, "
            f"location={request.location or 'not specified'}, "
            f"emergency_type={request.emergency_type or 'not specified'}"
        )
        
        # Process based on flags:
        # - trigger_dispatch: Validate metadata, then trigger thinking LLM if sufficient
        # - end_call: End the call to store transcript to embeddings and run full workflow
        # - neither: DEPRECATED heartbeat update (should not be used)
        
        if request.trigger_dispatch:
            # Validate metadata sufficiency BEFORE allowing trigger
            transcript_entries_for_validation = [
                {"text": entry.text, "speaker": entry.speaker, "isComplete": entry.isComplete}
                for entry in request.transcript
            ]
            is_sufficient, reasons = validate_metadata_sufficiency(state, transcript_entries_for_validation)
            
            # Send metadata status to frontend via WebSocket
            await manager.send_message(
                {
                    "type": "metadata_status",
                    "sufficient": is_sufficient,
                    "reasons": reasons
                },
                case_id
            )
            
            if not is_sufficient:
                error_id = f"WARN_METADATA_INSUFFICIENT_{case_id[:8]}"
                logger.warning(
                    f"[{error_id}] Trigger dispatch for case {case_id} - METADATA INSUFFICIENT, "
                    f"reasons: {', '.join(reasons)}",
                    extra={
                        "error_id": error_id,
                        "case_id": case_id,
                        "error_type": "MetadataInsufficient",
                        "error_context": "metadata_validation",
                        "insufficient_reasons": reasons,
                        "location": request.location,
                        "emergency_type": request.emergency_type,
                        "transcript_entries": len(request.transcript)
                    }
                )
                # Return early without triggering thinking LLM
                return convert_state_to_response(state)
            
            # Metadata is sufficient, check trigger latch
            # Use TriggerLatch to ensure thinking LLM fires exactly once per call session
            # This is a server-side latch that works in conjunction with the frontend latch
            is_first_trigger = check_and_fire_trigger_latch(case_id, svc)
            
            if is_first_trigger:
                logger.info(f"Trigger dispatch for case {case_id} - FIRST trigger with SUFFICIENT metadata, starting thinking LLM")
                # Notify WebSocket clients that LLM is thinking
                await manager.send_message(
                    {"type": "llm_thinking", "status": True},
                    case_id
                )
                
                # Build the combined message with all context for thinking LLM
                combined_message = f"""[VOICE CALL - DISPATCH TRIGGERED]
Location: {request.location or 'Not specified'}
Emergency Type: {request.emergency_type or 'Not specified'}
Audio Context: {audio_context_str}

--- Voice Transcript (so far) ---
{transcript_text}
--- End Transcript ---

Please analyze this voice call transcript and take appropriate emergency response actions. The call is still active."""
                
                # Start background processing (non-blocking)
                # This allows the endpoint to return immediately while processing continues
                # The thinking LLM will run in a background thread via emergency_call_agent
                # Task is tracked to prevent garbage collection
                create_background_task(
                    process_trigger_dispatch_background(
                        case_id,
                        svc,
                        combined_message
                    )
                )
                
                logger.info(f"Started background processing for dispatch trigger - case {case_id}")
            else:
                # Latch already fired - this is a subsequent trigger_dispatch call
                # The transcript is already persisted in state (done above), so we just skip the thinking LLM
                # This is the intended behavior: thinking LLM fires exactly once, subsequent calls just update transcript
                logger.info(
                    f"Trigger dispatch for case {case_id} - latch already fired, "
                    f"transcript persisted ({len(request.transcript)} entries) but thinking LLM not re-triggered"
                )
        
        if request.end_call:
            logger.info(f"End call for case {case_id} - Call Finalizer")
            
            # Reset the trigger latch for this case to allow future calls
            reset_trigger_latch(case_id, svc)
            
            # Notify WebSocket clients that LLM is processing final transcript
            await manager.send_message(
                {"type": "llm_thinking", "status": True},
                case_id
            )
            
            # Build final message with complete transcript and audio context
            final_message = f"""[VOICE CALL ENDED - FINAL TRANSCRIPT]
Location: {request.location or 'Not specified'}
Emergency Type: {request.emergency_type or 'Not specified'}
Audio Context: {audio_context_str}

--- Complete Voice Transcript ---
{transcript_text}
--- End Transcript ---

This is the complete call transcript. Store this in evidence and run the full investigation workflow."""
            
            # Start background processing (non-blocking)
            # This allows the endpoint to return immediately while processing continues
            # Task is tracked to prevent garbage collection
            create_background_task(
                process_voice_call_end_background(
                    case_id,
                    svc,
                    final_message,
                    request.location,
                    request.emergency_type
                )
            )
            
            logger.info(f"Started background processing for voice call end - case {case_id}")
        
        # For deprecated heartbeat requests (no flags set), log warning
        if not request.trigger_dispatch and not request.end_call:
            logger.warning(
                f"DEPRECATED heartbeat update for case {case_id}: "
                f"transcript persisted ({len(request.transcript)} entries). "
                f"Frontend should not send heartbeat updates."
            )
        
        # Send message update for non-end-call transcripts
        if not request.end_call:
            messages = state.get("messages", [])
            if messages:
                await manager.send_message(
                    {"type": "message_update", "message": messages[-1]},
                    case_id
                )
        
        # Note: When end_call=True, we return the current state immediately while processing continues in background.
        # The updated state will be sent to clients via WebSocket messages (message_update, resource_update, etc.)
        # For heartbeat requests, transcript/audio_context are already persisted in state above
        return convert_state_to_response(state)
    except HTTPException:
        raise
    except ValueError as e:
        error_id = f"ERR_VOICE_TRANSCRIPT_NOTFOUND_{case_id[:8]}"
        logger.error(
            f"[{error_id}] Case not found for voice transcript: {case_id}", 
            exc_info=True,
            extra={
                "error_id": error_id,
                "case_id": case_id,
                "error_type": "CaseNotFound",
                "error_context": "voice_transcript_submission"
            }
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{str(e)} (Error ID: {error_id})"
        )
    except Exception as e:
        error_id = f"ERR_VOICE_TRANSCRIPT_{case_id[:8]}"
        logger.error(
            f"[{error_id}] Error processing voice transcript for case {case_id}: {e}", 
            exc_info=True,
            extra={
                "error_id": error_id,
                "case_id": case_id,
                "error_type": type(e).__name__,
                "error_context": "voice_transcript_submission",
                "transcript_entries": len(request.transcript) if request else 0,
                "trigger_dispatch": request.trigger_dispatch if request else False,
                "end_call": request.end_call if request else False
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process voice transcript: {str(e)} (Error ID: {error_id})"
        )


@app.get(
    "/api/calls/{case_id}/messages",
    response_model=List[MessageResponse],
    tags=["Calls"],
    summary="Get call transcript"
)
async def get_messages(case_id: str):
    """
    Get call transcript messages.
    
    Returns all messages exchanged during the emergency call.
    """
    try:
        svc = get_service_instance()
        messages = svc.get_messages(case_id)
        
        return [
            MessageResponse(role=msg.get("role", ""), content=msg.get("content", ""))
            for msg in messages
        ]
    except Exception as e:
        logger.error(f"Error getting messages: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get messages: {str(e)}"
        )


@app.get(
    "/api/calls/{case_id}/resources",
    response_model=List[ResourceResponse],
    tags=["Calls"],
    summary="Get dispatched resources"
)
async def get_resources(case_id: str):
    """
    Get dispatched resources.
    
    Returns all resources allocated during the emergency call.
    """
    try:
        svc = get_service_instance()
        resources = svc.get_resources(case_id)
        
        return [ResourceResponse(**res) for res in resources]
    except Exception as e:
        logger.error(f"Error getting resources: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get resources: {str(e)}"
        )


@app.get(
    "/api/calls/{case_id}/authorities",
    response_model=List[str],
    tags=["Calls"],
    summary="Get notified authorities"
)
async def get_authorities(case_id: str):
    """
    Get notified authorities.
    
    Returns list of authorities that have been notified about this case.
    """
    try:
        svc = get_service_instance()
        authorities = svc.get_authorities(case_id)
        
        return authorities
    except Exception as e:
        logger.error(f"Error getting authorities: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get authorities: {str(e)}"
        )


@app.get(
    "/api/calls/{case_id}/workflow-logs",
    response_model=Dict[str, Any],
    tags=["Calls"],
    summary="Get workflow logs from background processes"
)
async def get_workflow_logs(case_id: str):
    """
    Get workflow logs written by background processes.
    
    This endpoint returns the state updates written to local files by:
    - Thinking LLM process (resources, authorities during call)
    - Post-call workflow process (summaries, investigations after call)
    
    The frontend can poll this endpoint to get real-time updates from background processes.
    """
    try:
        from utils.case_state_logger import read_case_state_updates
        
        file_state = read_case_state_updates(case_id)
        
        if file_state is None:
            return {
                "case_id": case_id,
                "has_updates": False,
                "resources_allocated": [],
                "authorities_alerted": [],
                "investigation_updates": [],
                "summaries": {},
                "workflow_complete": False,
                "last_updated": None
            }
        
        return {
            "case_id": case_id,
            "has_updates": True,
            "resources_allocated": file_state.get("resources_allocated", []),
            "authorities_alerted": file_state.get("authorities_alerted", []),
            "investigation_updates": file_state.get("investigation_updates", []),
            "summaries": file_state.get("summaries", {}),
            "workflow_complete": file_state.get("workflow_complete", False),
            "last_updated": file_state.get("last_updated")
        }
    except Exception as e:
        logger.error(f"Error getting workflow logs: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get workflow logs: {str(e)}"
        )


# ============================================================================
# EVIDENCE MANAGEMENT ENDPOINTS
# ============================================================================

@app.post(
    "/api/cases/{case_id}/evidence",
    response_model=EmergencyStateResponse,
    tags=["Evidence"],
    summary="Submit evidence"
)
async def submit_evidence(
    case_id: str,
    evidence_type: EvidenceType = Form(...),
    description: str = Form(...),
    file: Optional[UploadFile] = File(None)
):
    """
    Submit evidence for a case.
    
    Supports both text evidence and file uploads (images, audio, video, documents).
    Files are stored in a temporary directory and indexed in the knowledge base.
    The investigation is re-run in a background thread to keep the API responsive.
    """
    try:
        svc = get_service_instance()
        
        file_path = None
        if file:
            # Create evidence directory
            evidence_dir = Path("data/evidence") / case_id
            evidence_dir.mkdir(parents=True, exist_ok=True)
            
            # Save file
            file_path = evidence_dir / file.filename
            with open(file_path, "wb") as f:
                content = await file.read()
                f.write(content)
            
            logger.info(f"Saved evidence file: {file_path}")
            file_path = str(file_path)
        
        # Add evidence to state (quick operation)
        state = svc.get_case_state(case_id)
        if not state:
            raise ValueError(f"Case {case_id} not found")
        
        # Store evidence metadata immediately
        evidence = {
            "type": evidence_type.value,
            "description": description,
            "file_path": file_path,
            "timestamp": datetime.now().isoformat()
        }
        
        if "evidence_collected" not in state:
            state["evidence_collected"] = []
        state["evidence_collected"].append(evidence)
        
        # Update state in service
        svc.active_states[case_id] = state
        
        # Notify WebSocket clients immediately
        await manager.send_message(
            {
                "type": "evidence_added",
                "evidence": {
                    "type": evidence_type.value,
                    "description": description,
                    "file_name": file.filename if file else None
                }
            },
            case_id
        )
        
        # Run investigation in background thread (non-blocking)
        create_background_task(
            process_evidence_investigation_background(
                case_id,
                svc,
                evidence_type.value,
                description,
                file_path
            )
        )
        
        logger.info(f"Submitted evidence for case {case_id} - investigation running in background")
        return convert_state_to_response(state)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error submitting evidence: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to submit evidence: {str(e)}"
        )


@app.get(
    "/api/cases/{case_id}/evidence",
    response_model=List[EvidenceResponse],
    tags=["Evidence"],
    summary="List evidence for case"
)
async def get_evidence_list(case_id: str):
    """
    List evidence for a case.
    
    Returns evidence from both Neo4j knowledge base and case state.
    """
    try:
        svc = get_service_instance()
        evidence_list = svc.get_evidence_list(case_id)

        def _normalize_evidence(ev: Dict[str, Any]) -> EvidenceResponse:
            data = dict(ev or {})
            data.setdefault("type", data.get("evidence_type", "unknown"))
            data.setdefault("description", data.get("summary", ""))
            data.setdefault("timestamp", data.get("timestamp", datetime.utcnow().isoformat()))
            if "file_name" not in data and "file_path" in data:
                data["file_name"] = data.get("file_path")
            return EvidenceResponse(**data)
        
        return [_normalize_evidence(ev) for ev in evidence_list]
    except Exception as e:
        logger.error(f"Error getting evidence list: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get evidence list: {str(e)}"
        )


@app.get(
    "/api/evidence/{evidence_id}",
    response_model=EvidenceFileResponse,
    tags=["Evidence"],
    summary="Get evidence metadata"
)
async def get_evidence_metadata(evidence_id: str):
    """
    Get evidence metadata.
    
    Returns file information without downloading the file.
    """
    try:
        svc = get_service_instance()
        result = svc.get_evidence_file(evidence_id)
        
        if not result:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Evidence {evidence_id} not found"
            )
        
        file_data, metadata = result
        
        return EvidenceFileResponse(
            evidence_id=evidence_id,
            file_name=metadata.get("file_name", "unknown"),
            mime_type=metadata.get("mime_type", "application/octet-stream"),
            size=len(file_data) if file_data else None
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting evidence metadata: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get evidence metadata: {str(e)}"
        )


@app.get(
    "/api/evidence/{evidence_id}/file",
    tags=["Evidence"],
    summary="Download evidence file"
)
async def download_evidence_file(evidence_id: str):
    """
    Download evidence file.
    
    Returns the actual file data with appropriate MIME type.
    """
    try:
        svc = get_service_instance()
        result = svc.get_evidence_file(evidence_id)
        
        if not result:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Evidence {evidence_id} not found"
            )
        
        file_data, metadata = result
        
        if not file_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"File data not available for evidence {evidence_id}"
            )
        
        mime_type = metadata.get("mime_type", "application/octet-stream")
        file_name = metadata.get("file_name", f"evidence_{evidence_id}")
        
        # Ensure file_data is bytes
        if isinstance(file_data, str):
            file_data = file_data.encode('utf-8')
        
        return StreamingResponse(
            iter([file_data]),
            media_type=mime_type,
            headers={
                "Content-Disposition": f'attachment; filename="{file_name}"',
                "Content-Length": str(len(file_data))
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error downloading evidence file: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to download evidence file: {str(e)}"
        )


# ============================================================================
# INVESTIGATION ENDPOINTS
# ============================================================================

@app.get(
    "/api/cases/{case_id}/investigation/updates",
    response_model=List[InvestigationUpdateResponse],
    tags=["Investigation"],
    summary="Get investigation updates"
)
async def get_investigation_updates(case_id: str):
    """
    Get investigation updates.
    
    Returns findings and analysis from the investigation agent.
    """
    try:
        svc = get_service_instance()
        updates = svc.get_investigation_updates(case_id)
        
        return [InvestigationUpdateResponse(**update) for update in updates]
    except Exception as e:
        logger.error(f"Error getting investigation updates: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get investigation updates: {str(e)}"
        )


# ============================================================================
# RESOURCES & ACTIONS ENDPOINTS
# ============================================================================

@app.get(
    "/api/cases/{case_id}/actions",
    response_model=List[ActionResponse],
    tags=["Actions"],
    summary="Get actions taken"
)
async def get_actions(case_id: str):
    """
    Get actions taken.
    
    Returns list of all actions taken by agents during case handling.
    """
    try:
        svc = get_service_instance()
        actions = svc.get_actions(case_id)
        
        return [ActionResponse(**action) for action in actions]
    except Exception as e:
        logger.error(f"Error getting actions: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get actions: {str(e)}"
        )


@app.get(
    "/api/cases/{case_id}/alerts",
    response_model=List[AlertResponse],
    tags=["Actions"],
    summary="Get case alerts"
)
async def get_alerts(case_id: str):
    """
    Get case alerts.
    
    Returns list of alerts generated during case handling.
    """
    try:
        svc = get_service_instance()
        alerts = svc.get_alerts(case_id)
        
        return [AlertResponse(**alert) for alert in alerts]
    except Exception as e:
        logger.error(f"Error getting alerts: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get alerts: {str(e)}"
        )


# ============================================================================
# KNOWLEDGE GRAPH ENDPOINTS
# ============================================================================

@app.get(
    "/api/graph/case/{case_id}",
    response_model=KnowledgeGraphResponse,
    tags=["Knowledge Graph"],
    summary="Get case knowledge graph"
)
async def get_case_knowledge_graph(case_id: str):
    """
    Get knowledge graph for a specific case.
    
    Returns nodes and edges representing entities, evidence, and relationships.
    """
    try:
        svc = get_service_instance()
        graph = svc.get_case_knowledge_graph(case_id)
        
        nodes = [
            GraphNodeResponse(
                id=node.get("id", ""),
                label=node.get("label", ""),
                type=node.get("type", "")
            )
            for node in graph.get("nodes", [])
        ]
        
        edges = [
            GraphEdgeResponse(
                **{"from": edge.get("from", ""), "to": edge.get("to", ""), "type": edge.get("type", "")}
            )
            for edge in graph.get("edges", [])
        ]
        
        return KnowledgeGraphResponse(nodes=nodes, edges=edges)
    except Exception as e:
        logger.error(f"Error getting case knowledge graph: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get case knowledge graph: {str(e)}"
        )


@app.get(
    "/api/graph/all",
    response_model=KnowledgeGraphResponse,
    tags=["Knowledge Graph"],
    summary="Get all cases knowledge graph"
)
async def get_all_knowledge_graph():
    """
    Get knowledge graph for all cases.
    
    Returns complete graph with all cases, entities, and relationships.
    """
    try:
        svc = get_service_instance()
        graph = svc.get_all_knowledge_graph()
        
        nodes = [
            GraphNodeResponse(
                id=node.get("id", ""),
                label=node.get("label", ""),
                type=node.get("type", "")
            )
            for node in graph.get("nodes", [])
        ]
        
        edges = [
            GraphEdgeResponse(
                **{"from": edge.get("from", ""), "to": edge.get("to", ""), "type": edge.get("type", "")}
            )
            for edge in graph.get("edges", [])
        ]
        
        return KnowledgeGraphResponse(nodes=nodes, edges=edges)
    except Exception as e:
        logger.error(f"Error getting all knowledge graph: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get all knowledge graph: {str(e)}"
        )


# ============================================================================
# SIMILAR CASE SEARCH ENDPOINTS
# ============================================================================

@app.post(
    "/api/cases/{case_id}/search/similar",
    response_model=SearchSimilarCasesResponse,
    tags=["Search"],
    summary="Search similar cases"
)
async def search_similar_cases(case_id: str, request: SearchSimilarCasesRequest):
    """
    Search for similar cases.
    
    Uses either Sinkhorn algorithm for multi-evidence matching or traditional
    single-embedding similarity search. Returns enriched results with evidence
    and knowledge graph context.
    """
    try:
        svc = get_service_instance()
        
        # Build filters
        filters = request.filters if request.filters else {}
        
        results = svc.search_similar_cases(
            case_id=case_id,
            use_sinkhorn=request.use_sinkhorn,
            top_k=request.top_k,
            filters=filters
        )
        
        # Convert to response model
        search_results = [
            SearchResultCaseResponse(
                case=SimilarCaseResponse(
                    id=result["case"]["id"],
                    score=result["case"]["score"],
                    metadata=result["case"]["metadata"]
                ),
                evidence=[EvidenceResponse(**ev) for ev in result["evidence"]],
                graph_context=KnowledgeGraphResponse(
                    nodes=[
                        GraphNodeResponse(
                            id=node.get("id", ""),
                            label=node.get("label", ""),
                            type=node.get("type", "")
                        )
                        for node in result["graph_context"].get("nodes", [])
                    ],
                    edges=[
                        GraphEdgeResponse(
                            **{
                                "from": edge.get("from", ""),
                                "to": edge.get("to", ""),
                                "type": edge.get("type", "")
                            }
                        )
                        for edge in result["graph_context"].get("edges", [])
                    ]
                ) if result.get("graph_context") else None
            )
            for result in results
        ]
        
        return SearchSimilarCasesResponse(
            query_case_id=case_id,
            results=search_results,
            search_method="sinkhorn" if request.use_sinkhorn else "traditional"
        )
    except Exception as e:
        logger.error(f"Error searching similar cases: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to search similar cases: {str(e)}"
        )


# ============================================================================
# LOCATION MAP ENDPOINTS
# ============================================================================

@app.get(
    "/api/map/data",
    response_model=MapDataResponse,
    tags=["Map"],
    summary="Get complete map data"
)
async def get_map_data(location_limit: int = Query(100, ge=1, le=500)):
    """
    Get complete map data including bounding box, locations, and resources.
    
    Returns bounding box coordinates for the Chelsea/Manhattan area,
    all seeded locations with coordinates, and all resources with coordinates.
    """
    try:
        svc = get_service_instance()
        data = svc.get_map_data(location_limit=location_limit)
        
        return MapDataResponse(
            bounding_box=BoundingBoxResponse(**data["bounding_box"]),
            locations=[LocationResponse(**loc) for loc in data["locations"]],
            resources=[MapResourceResponse(**res) for res in data["resources"]]
        )
    except Exception as e:
        logger.error(f"Error getting map data: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get map data: {str(e)}"
        )


@app.get(
    "/api/map/bounding-box",
    response_model=BoundingBoxResponse,
    tags=["Map"],
    summary="Get map bounding box"
)
async def get_bounding_box():
    """
    Get the bounding box coordinates for the map area.
    
    Returns the Chelsea, Manhattan area bounding box.
    """
    try:
        svc = get_service_instance()
        bbox = svc.get_bounding_box()
        return BoundingBoxResponse(**bbox)
    except Exception as e:
        logger.error(f"Error getting bounding box: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get bounding box: {str(e)}"
        )


@app.get(
    "/api/map/locations",
    response_model=List[LocationResponse],
    tags=["Map"],
    summary="Get all locations"
)
async def get_all_locations(limit: int = Query(100, ge=1, le=500)):
    """
    Get all seeded locations with coordinates.
    
    Returns locations from the OSM data that have been seeded into the system.
    """
    try:
        svc = get_service_instance()
        locations = svc.get_all_locations(limit=limit)
        return [LocationResponse(**loc) for loc in locations]
    except Exception as e:
        logger.error(f"Error getting locations: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get locations: {str(e)}"
        )


@app.get(
    "/api/map/resources",
    response_model=List[MapResourceResponse],
    tags=["Map"],
    summary="Get all resources with coordinates"
)
async def get_all_resources_with_coordinates():
    """
    Get all resources with their geographic coordinates.
    
    Returns resources like police units, ambulances, fire trucks with their
    current positions for map display.
    """
    try:
        svc = get_service_instance()
        resources = svc.get_all_resources_with_coordinates()
        return [MapResourceResponse(**res) for res in resources]
    except Exception as e:
        logger.error(f"Error getting resources: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get resources: {str(e)}"
        )


@app.post(
    "/api/map/search/locations",
    response_model=LocationSearchResponse,
    tags=["Map"],
    summary="Search similar locations"
)
async def search_similar_locations(request: LocationSearchRequest):
    """
    Search for similar locations using vector similarity.
    
    Takes a location description (e.g., "near coffee shop, cycle stand")
    and returns matching locations with confidence scores for display on map.
    """
    try:
        svc = get_service_instance()
        similar_locations = svc.search_similar_locations(
            query=request.query,
            top_k=request.top_k
        )
        
        return LocationSearchResponse(
            query=request.query,
            locations=[SimilarLocationResponse(**loc) for loc in similar_locations]
        )
    except Exception as e:
        logger.error(f"Error searching locations: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to search locations: {str(e)}"
        )


# ============================================================================
# WEBSOCKET ENDPOINT
# ============================================================================

@app.websocket("/api/ws/cases/{case_id}")
async def websocket_endpoint(websocket: WebSocket, case_id: str):
    """
    WebSocket endpoint for real-time case updates.
    
    Clients can connect to receive real-time updates about:
    - New resources allocated
    - Authorities notified
    - LLM thinking status
    - New messages
    - Evidence added
    """
    await manager.connect(websocket, case_id)
    try:
        # Send initial connection confirmation
        await websocket.send_json({
            "type": "connected",
            "case_id": case_id,
            "timestamp": datetime.utcnow().isoformat()
        })
        
        # Keep connection alive and handle incoming messages
        while True:
            data = await websocket.receive_text()
            # Echo back for now (can be extended for client commands)
            await websocket.send_json({
                "type": "echo",
                "message": data
            })
    except WebSocketDisconnect:
        manager.disconnect(websocket, case_id)
        logger.info(f"WebSocket disconnected for case {case_id}")
    except Exception as e:
        logger.error(f"WebSocket error for case {case_id}: {e}")
        manager.disconnect(websocket, case_id)


# ============================================================================
# ERROR HANDLERS
# ============================================================================

@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    """Handle HTTP exceptions."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail}
    )


@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    """Handle general exceptions."""
    logger.error(f"Unhandled exception: {exc}")
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error"}
    )


# ============================================================================
# MAIN ENTRY POINT
# ============================================================================

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
