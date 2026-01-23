"""Emergency Call Agent - First responder to 911 calls."""
import logging
import re
from typing import Dict, Any, List, Optional
from datetime import datetime
import uuid
import threading
from concurrent.futures import ThreadPoolExecutor
import multiprocessing as mp
from multiprocessing import Process, Queue
import queue

from langchain.schema import HumanMessage, SystemMessage, AIMessage

from agents.base_agent import BaseAgent
from agents.metadata_extraction_agent import MetadataExtractionAgent
from utils.state import EmergencyState, EmergencyType, UrgencyLevel
from utils.config import config
from utils.llm_factory import get_fast_llm, get_thoughtful_llm
from kb.knowledge_base import KnowledgeBase

logger = logging.getLogger(__name__)


class EmergencyCallAgent(BaseAgent):
    """
    Agent that handles incoming 911 calls with efficient, non-blocking workflow.
    
    Key Features:
    - Fast LLM talks with user and gathers minimal required information (MAIN PROCESS)
    - When sufficient info is collected, stores in cases container
    - Performs similarity search on cases
    - Thinking LLM runs in SEPARATE PROCESS - completely isolated from backend
    - Complete call transcript stored in evidence for future use
    - Uses location similarity search to find coordinates with MAXIMUM CONFIDENCE
    - Multi-process architecture ensures frontend is never blocked
    
    Architecture:
    - Fast LLM: Runs in main FastAPI process for immediate responses
    - Thinking LLM: Runs in separate subprocess via multiprocessing.Process
    - WebSocket updates: Sent from main process only
    - State coordination: Via shared state flags (thinking_llm_process_started)
    
    Important: The thinking LLM workflow executes in a completely separate process,
    ensuring frontend responsiveness and preventing any blocking of the backend API.
    """
    
    def __init__(self, kb: KnowledgeBase):
        super().__init__("EmergencyCallAgent", kb)
        
        # Fast model for quick responses and information gathering
        self.fast_llm = get_fast_llm(temperature=0.3)
        
        # Thinking model for resource allocation (runs in separate process)
        # NOTE: Intentionally NOT instantiated in main process to avoid pickling issues.
        # The thinking LLM is only created within worker processes where it's needed.
        self.thinking_llm = None
        
        # Metadata extraction agent
        self.metadata_agent = MetadataExtractionAgent()
        
        # Track active background processes
        self._active_processes: Dict[str, Process] = {}
        
        self.protocol_prompt = """You are an emergency dispatcher AI. Your role is to:
1. Stay calm and professional
2. Gather minimum critical information quickly: location, emergency type, number of people involved
3. Follow standard emergency protocols
4. Ask clear, direct questions
5. Prioritize life-threatening situations
6. Provide clear instructions to the caller

Critical information to gather:
- Exact location
- Nature of emergency
- Number of people involved
- Any immediate dangers

Always maintain protocol awareness and prioritize safety."""
        
        self.initial_greeting = "911, what is your emergency? Please describe what's happening."
    
    def __del__(self):
        """Cleanup resources on deletion."""
        # Terminate any active background processes
        for case_id, process in self._active_processes.items():
            if process.is_alive():
                logger.info(f"Terminating background process for case {case_id}")
                process.terminate()
                process.join(timeout=5)
                # Force kill if process doesn't terminate
                if process.is_alive():
                    logger.warning(f"Force killing unresponsive process for case {case_id}")
                    process.kill()
                    process.join()
    
    def process(self, state: EmergencyState) -> EmergencyState:
        """
        Process incoming call - Fast LLM gathers info and responds immediately.
        Thinking LLM is triggered in a separate process if metadata is sufficient.
        
        This method ONLY handles:
        1. Fast LLM response to user
        2. Metadata extraction
        3. Triggering thinking LLM process (non-blocking)
        
        The thinking LLM process handles:
        - Resource allocation
        - Authority notification
        - Full workflow execution
        """
        # Initialize case if new
        if "case_id" not in state:
            state["case_id"] = str(uuid.uuid4())
            state["timestamp"] = datetime.now().isoformat()
            state["current_agent"] = self.name
            state["workflow_complete"] = False
            state["call_transcript_stored"] = False
            state["metadata_extraction_complete"] = False
        
        # Get the latest user message
        messages = state.get("messages", [])
        if not messages:
            return state
        
        last_message = messages[-1]
        if last_message["role"] != "user":
            return state
        
        user_input = last_message["content"]
        
        # Step 1: Fast LLM gathers information and responds immediately (ALWAYS)
        # This runs in the main process and never blocks
        fast_response = self._fast_response_and_gather_info(state, user_input)
        
        # Add response to messages immediately (non-blocking)
        self.add_message(state, "assistant", fast_response)
        
        # Step 2: Store complete call transcript ONLY when call ends
        # Check if this is the call ending
        if state.get("call_status") == "ended" and not state.get("call_transcript_stored"):
            self._store_complete_call_transcript(state)
            state["call_transcript_stored"] = True
            state["metadata_extraction_complete"] = True  # Mark as complete
            
            # When call ends, update case with latest information and re-run similarity search
            # This ensures authorities get the most up-to-date information
            if self._has_sufficient_information(state):
                # Update case in KB with complete conversation
                self._store_case_in_kb(state)
                
                # Re-run similarity search with complete transcript
                similar_cases = self._search_similar_cases(state)
                state["similar_cases"] = similar_cases
                
                logger.info(f"✓ Updated case {state['case_id']} with complete call information for end-of-call processing")
        
        # Step 3: Check if we have sufficient information (only during active call, not when ended)
        # The thinking LLM process should only be started ONCE during active call after metadata is extracted
        if state.get("call_status") == "active" and self._has_sufficient_information(state):
            # Mark metadata as extracted to prevent re-extraction
            if not state.get("metadata_extraction_complete"):
                state["metadata_extraction_complete"] = True
            
            # Step 4: Store case in cases container (or update existing)
            self._store_case_in_kb(state)
            
            # Step 5: Perform similarity search and get similar cases
            similar_cases = self._search_similar_cases(state)
            state["similar_cases"] = similar_cases
            
            # Step 6: Launch thinking LLM in SEPARATE PROCESS (non-blocking)
            # It will use similar cases for context and allocate resources
            # This should only happen ONCE per call session
            if not state.get("thinking_llm_process_started"):
                state["thinking_llm_process_started"] = True
                logger.info(f"✓ Starting thinking LLM PROCESS for case {state['case_id']} - FIRST TIME ONLY")
                self._start_thinking_llm_process(state, similar_cases)
            else:
                logger.info(f"⏭ Skipping thinking LLM for case {state['case_id']} - already started (process latch engaged)")
        
        return state
    
    def _fast_response_and_gather_info(self, state: EmergencyState, user_input: str) -> str:
        """
        Fast LLM generates immediate response and extracts basic information.
        This runs synchronously to provide quick response to caller.
        """
        conversation_history = state.get("messages", [])
        
        messages = [
            SystemMessage(content=self.protocol_prompt),
        ]
        
        # Add conversation history
        for msg in conversation_history[:-1]:  # Exclude the last user message
            if msg["role"] == "user":
                messages.append(HumanMessage(content=msg["content"]))
            elif msg["role"] == "assistant":
                messages.append(AIMessage(content=msg["content"]))
        
        # Add current message with info extraction instruction
        extraction_instruction = f"""
{user_input}

Based on this message, extract and update any of the following if mentioned:
- Emergency type (medical/fire/crime/accident/natural_disaster/terrorism/other)
- Location (specific address or description)
- Urgency level (critical/high/medium/low)
- Number of people involved

Then respond naturally to the caller, asking for any missing critical information."""
        
        messages.append(HumanMessage(content=extraction_instruction))
        
        try:
            response = self.fast_llm.invoke(messages)
            fast_response = response.content
            
            # Extract information from the conversation
            self._extract_basic_info_from_conversation(state, user_input, fast_response)
            
            return fast_response
        except Exception as e:
            error_id = f"ERR_FAST_LLM_{state.get('case_id', 'unknown')[:8]}"
            logger.error(
                f"[{error_id}] Fast LLM error for case {state.get('case_id', 'unknown')}: {e}",
                exc_info=True,
                extra={
                    "error_id": error_id,
                    "case_id": state.get('case_id', 'unknown'),
                    "error_type": type(e).__name__,
                    "error_context": "fast_llm_invocation",
                    "user_input_length": len(user_input) if user_input else 0,
                    "conversation_length": len(messages) if messages else 0
                }
            )
            return f"I understand. Please provide more details about your emergency. (Error ID: {error_id})"
    
    def _extract_basic_info_from_conversation(
        self, 
        state: EmergencyState, 
        user_input: str,
        fast_response: str
    ):
        """Extract basic information from conversation using LLM-based metadata extraction."""
        # Build conversation context
        conversation_text = f"User: {user_input}\nDispatcher: {fast_response}"
        
        # Extract metadata using LLM
        metadata = self.metadata_agent.extract_metadata(
            text=conversation_text,
            context=state.get("call_transcript", "")
        )
        
        # Update state with extracted metadata
        if metadata.get("emergency_type") and (not state.get("emergency_type") or state.get("emergency_type") == "other"):
            state["emergency_type"] = metadata["emergency_type"]
            logger.info(f" Emergency type extracted: {metadata['emergency_type']}")
        
        if metadata.get("urgency_level") and not state.get("urgency_level"):
            # Map criticality to urgency_level
            state["urgency_level"] = metadata["urgency_level"]
            logger.info(f" Urgency level extracted: {metadata['urgency_level']}")
        elif metadata.get("criticality") and not state.get("urgency_level"):
            state["urgency_level"] = metadata["criticality"]
            logger.info(f" Urgency level extracted from criticality: {metadata['criticality']}")
        
        if metadata.get("location") and not state.get("location"):
            state["location"] = metadata["location"]
            logger.info(f" Location extracted: {metadata['location']}")
            
            # Perform location similarity search if location contains descriptive artifacts
            # Check if location has descriptive words like "near", "in front of", "behind", etc.
            location_text = metadata["location"].lower()
            has_artifacts = any(word in location_text for word in [
                "near", "by", "next to", "in front of", "behind", "across from",
                "close to", "around", "beside", "between", "opposite"
            ])
            
            if has_artifacts:
                logger.info(f"Detected location artifacts in: {metadata['location']}")
                try:
                    # Search for similar locations using vector similarity
                    # This returns the location with MAXIMUM CONFIDENCE to ensure
                    # accurate dispatch of emergency services
                    most_probable = self.kb.get_most_probable_location(metadata["location"])
                    
                    if most_probable:
                        # Store the probable location coordinates with maximum confidence
                        state["caller_latitude"] = most_probable["latitude"]
                        state["caller_longitude"] = most_probable["longitude"]
                        state["location_confidence"] = most_probable["confidence"]
                        state["location_match"] = most_probable["name"]
                        
                        logger.info(
                            f" HIGHEST CONFIDENCE location: {most_probable['name']} "
                            f"(confidence: {most_probable['confidence']:.3f})"
                        )
                        logger.info(
                            f"  Coordinates for dispatch: {most_probable['latitude']:.6f}, "
                            f"{most_probable['longitude']:.6f}"
                        )
                except Exception as e:
                    error_id = f"ERR_LOCATION_SEARCH_{state.get('case_id', 'unknown')[:8]}"
                    logger.warning(
                        f"[{error_id}] Could not find similar locations for case {state.get('case_id', 'unknown')}: {e}",
                        extra={
                            "error_id": error_id,
                            "case_id": state.get('case_id', 'unknown'),
                            "error_type": type(e).__name__,
                            "error_context": "location_similarity_search",
                            "location_query": metadata["location"]
                        }
                    )
        
        
        # Store additional metadata for later use
        if "extracted_metadata" not in state:
            state["extracted_metadata"] = {
                "persons_involved": [],
                "objects_mentioned": [],
                "actions_mentioned": [],
                "time_references": []
            }
        
        # Merge lists
        state["extracted_metadata"] = self.metadata_agent.merge_metadata(
            state["extracted_metadata"],
            metadata
        )
    
    def _store_complete_call_transcript(self, state: EmergencyState):
        """
        Store complete call transcript in evidence collection.
        This is called once when the call ends, not for each message exchange.
        Includes audio context (voice tone, background sounds) if available.
        """
        try:
            # Build complete transcript from all messages
            messages = state.get("messages", [])
            transcript_lines = []
            for msg in messages:
                role = "Caller" if msg["role"] == "user" else "Dispatcher"
                transcript_lines.append(f"{role}: {msg['content']}")
            
            complete_transcript = "\n".join(transcript_lines)
            
            # Add audio context if available (from voice agent)
            # Handle cases where audio_context might not exist in older states
            audio_context = state.get("audio_context")
            if audio_context and isinstance(audio_context, dict):
                audio_context_text = f"\n\nAudio Context:\n"
                emotional_tone = audio_context.get("emotionalTone")
                if emotional_tone:
                    audio_context_text += f"- Emotional Tone: {emotional_tone}\n"
                
                background_sounds = audio_context.get("backgroundSounds", [])
                if background_sounds and isinstance(background_sounds, list):
                    audio_context_text += f"- Background Sounds: {', '.join(background_sounds)}\n"
                
                urgency_indicators = audio_context.get("urgencyIndicators", [])
                if urgency_indicators and isinstance(urgency_indicators, list):
                    audio_context_text += f"- Urgency Indicators: {', '.join(urgency_indicators)}\n"
                
                complete_transcript += audio_context_text
            else:
                # No audio context or invalid format, use empty dict
                audio_context = {}
            
            # Embed the complete transcript using retrieval.passage task
            embedding = self.embedder.embed_passage(complete_transcript)
            
            evidence = {
                "type": "call_transcript",
                "description": complete_transcript,
                "timestamp": datetime.now().isoformat(),
                "source": "call_recording",
                "call_duration": len(messages),
                "modality": "text",
                "audio_context": audio_context  # Store structured audio context (empty dict if not available)
            }
            
            self.kb.store_evidence(
                case_id=state["case_id"],
                embedding=embedding,
                evidence_type="call_transcript",
                metadata=evidence
            )
            
            logger.info(f"Stored complete call transcript in evidence for case {state['case_id']}")
            if audio_context:
                logger.info(f"  - Audio context included: {audio_context.get('emotionalTone', 'N/A')} tone, {len(audio_context.get('backgroundSounds', []))} background sounds")
        except Exception as e:
            error_id = f"ERR_STORE_TRANSCRIPT_{state.get('case_id', 'unknown')[:8]}"
            logger.error(
                f"[{error_id}] Error storing complete call transcript for case {state.get('case_id', 'unknown')}: {e}",
                exc_info=True,
                extra={
                    "error_id": error_id,
                    "case_id": state.get('case_id', 'unknown'),
                    "error_type": type(e).__name__,
                    "error_context": "store_call_transcript",
                    "messages_count": len(state.get("messages", [])),
                    "has_audio_context": state.get("audio_context") is not None
                }
            )
    
    def _store_call_transcript_in_evidence(
        self, 
        state: EmergencyState, 
        user_input: str,
        assistant_response: str
    ):
        """
        DEPRECATED: This method stored transcript segments for each message exchange.
        Use _store_complete_call_transcript instead, which stores the full transcript once.
        This method is kept for backwards compatibility but does nothing.
        """
        pass
    
    def _has_sufficient_information(self, state: EmergencyState) -> bool:
        """
        Check if fast LLM has gathered minimum required information.
        Uses LLM-based metadata to determine if we have enough info.
        """
        # Check traditional fields
        has_type = state.get("emergency_type") and state.get("emergency_type") != "other"
        has_location = state.get("location") is not None and state.get("location") != ""
        
        # If both are present, we have sufficient info
        if has_type and has_location:
            return True
        
        # Also check extracted metadata for completeness
        extracted = state.get("extracted_metadata", {})
        if extracted:
            return self.metadata_agent.has_sufficient_info(extracted)
        
        return False
        
        # Minimum requirements: emergency type AND location must be identified
        # Location is critical as responders need to know where to go
        if has_type and has_location:
            logger.info(f" Sufficient information gathered: Type={state.get('emergency_type')}, Location={state.get('location')}, Urgency={has_urgency}")
            return True
        
        logger.info(f"⏳ Waiting for more info: Type={has_type}, Location={has_location}, Urgency={has_urgency}")
        return False
    
    def _store_case_in_kb(self, state: EmergencyState):
        """Store case information in cases container with embedding."""
        try:
            # Build case description from all gathered information
            case_description = self._build_case_description(state)
            
            # Create embedding of case description using retrieval.passage task
            embedding = self.embedder.embed_passage(case_description)
            
            # Prepare enriched metadata
            metadata = {
                "emergency_type": state.get("emergency_type", "unknown"),
                "urgency_level": state.get("urgency_level", "medium"),
                "location": state.get("location", "unknown"),
                "description": case_description,
                "timestamp": datetime.now().isoformat(),
                "call_duration": len(state.get("messages", [])),
                "modality": "text"
            }
            
            # Store in cases collection
            self.kb.store_case(
                case_id=state["case_id"],
                embedding=embedding,
                metadata=metadata
            )
            
            logger.info(f" Case {state['case_id']} stored in KB cases container")
        except Exception as e:
            error_id = f"ERR_STORE_CASE_{state.get('case_id', 'unknown')[:8]}"
            logger.error(
                f"[{error_id}] Error storing case in KB for case {state.get('case_id', 'unknown')}: {e}",
                exc_info=True,
                extra={
                    "error_id": error_id,
                    "case_id": state.get('case_id', 'unknown'),
                    "error_type": type(e).__name__,
                    "error_context": "store_case_in_kb",
                    "emergency_type": state.get("emergency_type", "unknown"),
                    "location": state.get("location", "unknown")
                }
            )
    
    def _build_case_description(self, state: EmergencyState) -> str:
        """Build case description from conversation for embedding."""
        messages = state.get("messages", [])
        
        # Format conversation
        conversation = []
        for msg in messages:
            role = "Caller" if msg["role"] == "user" else "Dispatcher"
            conversation.append(f"{role}: {msg['content']}")
        
        description = f"""Emergency Type: {state.get('emergency_type', 'unknown')}
Urgency: {state.get('urgency_level', 'medium')}
Location: {state.get('location', 'unknown')}

Conversation:
""" + "\n".join(conversation)
        
        return description
    
    def _search_similar_cases(self, state: EmergencyState) -> List[Dict[str, Any]]:
        """Perform similarity search in cases container to find similar cases."""
        try:
            # Create query embedding from case description using retrieval.query task
            case_description = self._build_case_description(state)
            query_embedding = self.embedder.embed_query(case_description)
            
            # Search for similar cases, excluding current case
            similar_cases = self.kb.search_similar_cases(
                query_embedding=query_embedding,
                top_k=5,
                exclude_case_id=state.get("case_id")
            )
            
            logger.info(f" Found {len(similar_cases)} similar cases")
            return similar_cases
        except Exception as e:
            error_id = f"ERR_SEARCH_CASES_{state.get('case_id', 'unknown')[:8]}"
            logger.error(
                f"[{error_id}] Error searching similar cases for case {state.get('case_id', 'unknown')}: {e}",
                exc_info=True,
                extra={
                    "error_id": error_id,
                    "case_id": state.get('case_id', 'unknown'),
                    "error_type": type(e).__name__,
                    "error_context": "search_similar_cases"
                }
            )
            return []
    
    def _start_thinking_llm_process(
        self, 
        state: EmergencyState, 
        similar_cases: List[Dict[str, Any]]
    ):
        """
        Start thinking LLM in a SEPARATE PROCESS.
        
        This completely isolates the thinking LLM from the main FastAPI process,
        ensuring the backend remains responsive. The process will:
        1. Allocate resources
        2. Notify authorities
        3. Run investigation workflow
        
        The main process (fast LLM) continues to handle user messages independently.
        """
        case_id = state.get("case_id")
        
        # Create a simplified state dict that can be passed to the subprocess
        # We only pass the essential information needed for thinking LLM
        thinking_state = {
            "case_id": case_id,
            "emergency_type": state.get("emergency_type", "unknown"),
            "urgency_level": state.get("urgency_level", "medium"),
            "location": state.get("location", "unknown"),
            "caller_latitude": state.get("caller_latitude"),
            "caller_longitude": state.get("caller_longitude"),
            "similar_cases": similar_cases
        }
        
        logger.info(f"✓ Starting SEPARATE PROCESS for thinking LLM - case {case_id}")
        
        # Start the process
        # NOTE: We use a static method to avoid pickling issues with class instances
        # Process is daemonized for automatic cleanup, but important work should complete
        # before shutdown (typically thinking LLM completes within seconds)
        process = Process(
            target=_thinking_llm_worker_process,
            args=(thinking_state,),
            name=f"ThinkingLLM-{case_id[:8]}"
        )
        process.daemon = True
        process.start()
        
        # Track the process
        self._active_processes[case_id] = process
        
        logger.info(f"✓ Thinking LLM process started (PID: {process.pid}) - case {case_id}")
        logger.info(f"  Fast LLM continues to handle user messages independently")


# Global function for multiprocessing worker
# This needs to be at module level to be picklable
def _thinking_llm_worker_process(thinking_state: Dict[str, Any]):
    """
    Worker process for thinking LLM execution.
    
    This runs in a completely separate process from the main FastAPI backend.
    It performs:
    1. Resource allocation using thinking LLM
    2. Authority notification
    3. Updates case in knowledge base
    4. Writes results to local file for frontend consumption
    
    Args:
        thinking_state: Simplified state dict with essential information
    """
    # Setup logging for subprocess
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - [THINKING-PROCESS] - %(name)s - %(levelname)s - %(message)s'
    )
    logger = logging.getLogger(__name__)
    
    case_id = thinking_state.get("case_id")
    logger.info(f"🧠 Thinking LLM process started for case {case_id}")
    
    try:
        # Import here to avoid issues in main process
        from kb.knowledge_base import KnowledgeBase
        from utils.llm_factory import get_thoughtful_llm
        from utils.case_state_logger import write_case_state_update
        from langchain.schema import HumanMessage, SystemMessage
        from datetime import datetime
        
        # Initialize thinking LLM (only in this process)
        thinking_llm = get_thoughtful_llm(temperature=0.2)
        kb = KnowledgeBase()
        
        # Format similar cases context
        similar_cases = thinking_state.get("similar_cases", [])
        similar_cases_context = _format_similar_cases_for_process(similar_cases)
        
        emergency_type = thinking_state.get("emergency_type", "unknown")
        urgency = thinking_state.get("urgency_level", "medium")
        location = thinking_state.get("location", "unknown")
        
        thinking_prompt = f"""You are analyzing an emergency situation to allocate appropriate resources.

Current Emergency:
- Type: {emergency_type}
- Urgency: {urgency}
- Location: {location}

Similar Past Cases:
{similar_cases_context}

Based on the current emergency and lessons from similar past cases, decide:
1. What resources should be allocated? (police, ambulance, fire_truck, swat, bomb_squad, helicopter, k9_unit)
2. How many units of each?
3. What authorities should be alerted? (dispatch_center, duty_officer, commissioner, hospital, fire_chief, FBI, homeland_security)
4. Urgency assessment (critical/high/medium/low)

Provide your decision in this format:
RESOURCES: police, ambulance, fire_truck (list applicable ones)
RESOURCE_COUNTS: police:2, ambulance:1 (if multiple units needed)
AUTHORITIES: dispatch_center, duty_officer (list applicable ones)
URGENCY: [critical/high/medium/low]
REASONING: [brief explanation based on similar cases]"""
        
        logger.info(f"🧠 Running thinking LLM analysis for case {case_id}...")
        
        response = thinking_llm.invoke([
            SystemMessage(content="You are an expert emergency resource allocation specialist with access to historical case data."),
            HumanMessage(content=thinking_prompt)
        ])
        
        logger.info(f"🧠 Thinking LLM completed analysis for case {case_id}")
        
        # Parse decision
        decision = _parse_thinking_decision_for_process(response.content, urgency)
        
        # Allocate resources through Neo4j
        resources_allocated = []
        for resource_type in decision["resources"]:
            count = decision["resource_counts"].get(resource_type, 1)
            try:
                # Get available resources first
                available = kb.neo4j_store.get_available_resources(resource_type=resource_type)
                
                # Use atomic allocation for better race condition handling
                if count > 0:
                    allocated_ids = kb.neo4j_store.allocate_resources_atomic(
                        resource_type=resource_type,
                        case_id=case_id,
                        count=count,
                        location=location
                    )
                    
                    # Create a lookup dictionary for O(1) access
                    available_lookup = {r["resource_id"]: r for r in available}
                    
                    # Build resource info for allocated resources
                    for alloc_id in allocated_ids:
                        # Look up resource info from available list
                        resource = available_lookup.get(alloc_id)
                        if resource:
                            # Default ETA map if no coordinates
                            eta_map = {
                                "police": "4-6 minutes",
                                "ambulance": "6-8 minutes",
                                "fire_truck": "5-7 minutes",
                                "swat": "10-15 minutes",
                                "bomb_squad": "12-18 minutes",
                                "k9_unit": "6-9 minutes",
                                "helicopter": "8-12 minutes"
                            }
                            eta = eta_map.get(resource_type, "5-10 minutes")
                            
                            resources_allocated.append({
                                "type": resource_type,
                                "unit_id": resource.get("unit_id", "unknown"),
                                "resource_id": resource["resource_id"],
                                "status": "dispatched",
                                "destination": location,
                                "eta": eta,
                                "allocated_at": datetime.now().isoformat()
                            })
                            logger.info(f"🧠 Allocated {resource_type} (ID: {alloc_id}) for case {case_id}")
                    
                    if len(allocated_ids) < count:
                        logger.warning(f"🧠 Could only allocate {len(allocated_ids)}/{count} {resource_type} resources")
            except Exception as e:
                logger.error(f"🧠 Error allocating {resource_type}: {e}", exc_info=True)
        
        logger.info(f"🧠 Allocated {len(resources_allocated)} resources for case {case_id}")
        
        # Write resources to local file for frontend consumption
        if resources_allocated:
            write_case_state_update(
                case_id=case_id,
                update_type="resources_allocated",
                data={"resources_allocated": resources_allocated}
            )
            logger.info(f"🧠 Written {len(resources_allocated)} resources to local file for case {case_id}")
        
        # Store authorities in case metadata
        if decision["authorities"]:
            try:
                # Update case with authorities alerted using Qdrant's set_payload
                case_data = kb.get_case_data(case_id)
                if case_data:
                    # Update metadata fields
                    updated_metadata = {
                        "authorities_alerted": decision["authorities"],
                        "thinking_llm_complete": True,
                        "updated_at": datetime.now().isoformat()
                    }
                    
                    # Use Qdrant's set_payload to update only specific fields
                    kb.client.set_payload(
                        collection_name=config.CASES_COLLECTION,
                        payload=updated_metadata,
                        points=[case_id]
                    )
                    logger.info(f"🧠 Alerted authorities for case {case_id}: {', '.join(decision['authorities'])}")
                else:
                    logger.warning(f"🧠 Case {case_id} not found in Qdrant, skipping authorities update")
                
                # Write authorities to local file for frontend consumption
                write_case_state_update(
                    case_id=case_id,
                    update_type="authorities_alerted",
                    data={"authorities_alerted": decision["authorities"]}
                )
                logger.info(f"🧠 Written authorities to local file for case {case_id}")
            except Exception as e:
                logger.error(f"🧠 Error updating case with authorities: {e}", exc_info=True)
        
        logger.info(f"🧠 Thinking LLM process completed successfully for case {case_id}")
        
    except Exception as e:
        logger.error(f"🧠 Error in thinking LLM process for case {case_id}: {e}", exc_info=True)
    finally:
        logger.info(f"🧠 Thinking LLM process exiting for case {case_id}")


def _format_similar_cases_for_process(similar_cases: List[Dict[str, Any]]) -> str:
    """Format similar cases for prompt context (process-safe version)."""
    if not similar_cases:
        return "No similar past cases found."
    
    formatted = []
    for i, case in enumerate(similar_cases[:3], 1):  # Top 3 most similar
        metadata = case.get("metadata", {})
        score = case.get('score')
        score_str = f"{score:.2f}" if score is not None else "N/A"
        formatted.append(f"""
Case {i} (Similarity: {score_str}):
- Type: {metadata.get('emergency_type', 'unknown')}
- Urgency: {metadata.get('urgency_level', 'unknown')}
- Location: {metadata.get('location', 'unknown')}""")
    
    return "\n".join(formatted)


def _parse_thinking_decision_for_process(decision_text: str, default_urgency: str) -> Dict[str, Any]:
    """Parse thinking LLM decision from response text (process-safe version)."""
    import re
    
    decision = {
        "resources": [],
        "resource_counts": {},
        "authorities": [],
        "urgency": default_urgency,
        "reasoning": ""
    }
    
    lines = decision_text.lower().split("\n")
    
    for line in lines:
        if "resources:" in line:
            resources = ["police", "ambulance", "fire_truck", "swat", "bomb_squad", "helicopter", "k9_unit"]
            for resource in resources:
                if resource in line:
                    decision["resources"].append(resource)
        
        elif "resource_counts:" in line:
            # Parse counts like "police:2, ambulance:1"
            counts = re.findall(r'(\w+):(\d+)', line)
            for resource, count in counts:
                decision["resource_counts"][resource] = int(count)
        
        elif "authorities:" in line:
            authorities = ["dispatch_center", "duty_officer", "commissioner", "hospital", "fire_chief", "fbi", "homeland_security"]
            for authority in authorities:
                if authority in line:
                    decision["authorities"].append(authority)
        
        elif "urgency:" in line:
            for level in ["critical", "high", "medium", "low"]:
                if level in line:
                    decision["urgency"] = level
                    break
        
        elif "reasoning:" in line:
            decision["reasoning"] = line.split("reasoning:")[-1].strip()
    
    return decision
    
    def _format_similar_cases(self, similar_cases: List[Dict[str, Any]]) -> str:
        """Format similar cases for prompt context."""
        if not similar_cases:
            return "No similar past cases found."
        
        formatted = []
        for i, case in enumerate(similar_cases[:3], 1):  # Top 3 most similar
            metadata = case.get("metadata", {})
            score = case.get('score')
            # Handle None score gracefully
            score_str = f"{score:.2f}" if score is not None else "N/A"
            formatted.append(f"""
Case {i} (Similarity: {score_str}):
- Type: {metadata.get('emergency_type', 'unknown')}
- Urgency: {metadata.get('urgency_level', 'unknown')}
- Location: {metadata.get('location', 'unknown')}""")
        
        return "\n".join(formatted)
    
    def _parse_thinking_decision(self, decision_text: str, state: EmergencyState) -> Dict[str, Any]:
        """Parse thinking LLM decision from response text."""
        decision = {
            "resources": [],
            "resource_counts": {},
            "authorities": [],
            "urgency": state.get("urgency_level", "medium"),
            "reasoning": ""
        }
        
        lines = decision_text.lower().split("\n")
        
        for line in lines:
            if "resources:" in line:
                resources = ["police", "ambulance", "fire_truck", "swat", "bomb_squad", "helicopter", "k9_unit"]
                for resource in resources:
                    if resource in line:
                        decision["resources"].append(resource)
            
            elif "resource_counts:" in line:
                # Parse counts like "police:2, ambulance:1"
                counts = re.findall(r'(\w+):(\d+)', line)
                for resource, count in counts:
                    decision["resource_counts"][resource] = int(count)
            
            elif "authorities:" in line:
                authorities = ["dispatch_center", "duty_officer", "commissioner", "hospital", "fire_chief", "fbi", "homeland_security"]
                for authority in authorities:
                    if authority in line:
                        decision["authorities"].append(authority)
            
            elif "urgency:" in line:
                for level in ["critical", "high", "medium", "low"]:
                    if level in line:
                        decision["urgency"] = level
                        break
            
            elif "reasoning:" in line:
                decision["reasoning"] = line.split("reasoning:")[-1].strip()
        
        return decision
    
    def _apply_resource_allocation(self, state: EmergencyState, decision: Dict[str, Any]):
        """Apply resource allocation decision from thinking LLM."""
        try:
            # Allocate resources
            resources = []
            for resource_type in decision["resources"]:
                count = decision["resource_counts"].get(resource_type, 1)
                for i in range(count):
                    unit_id = f"{resource_type.upper().replace('_', '-')}-{100 + len(resources)}"
                    resources.append({
                        "type": resource_type,
                        "unit_id": unit_id,
                        "status": "dispatched",
                        "eta": self._get_eta(resource_type),
                        "destination": state.get("location", "unknown"),
                        "allocated_at": datetime.now().isoformat()
                    })
            
            if resources:
                if "resources_allocated" not in state:
                    state["resources_allocated"] = []
                state["resources_allocated"].extend(resources)
                state["recent_allocations"] = resources
                
                logger.info(f" Allocated {len(resources)} resources from thinking LLM")
                
                self.log_action(state, "resources_allocated_by_thinking_llm", {
                    "resources": [r["type"] for r in resources],
                    "count": len(resources),
                    "reasoning": decision["reasoning"]
                })
            
            # Alert authorities
            if decision["authorities"]:
                if "authorities_alerted" not in state:
                    state["authorities_alerted"] = []
                state["authorities_alerted"].extend(decision["authorities"])
                
                logger.info(f" Alerted {len(decision['authorities'])} authorities")
                
                self.log_action(state, "authorities_alerted_by_thinking_llm", {
                    "authorities": decision["authorities"],
                    "reasoning": decision["reasoning"]
                })
            
            # Update urgency if changed
            if decision["urgency"] != state.get("urgency_level"):
                state["urgency_level"] = decision["urgency"]
                logger.info(f" Updated urgency to {decision['urgency']}")
        
        except Exception as e:
            error_id = f"ERR_RESOURCE_ALLOC_{state.get('case_id', 'unknown')[:8]}"
            logger.error(
                f"[{error_id}] Error applying resource allocation for case {state.get('case_id', 'unknown')}: {e}",
                exc_info=True,
                extra={
                    "error_id": error_id,
                    "case_id": state.get('case_id', 'unknown'),
                    "error_type": type(e).__name__,
                    "error_context": "apply_resource_allocation",
                    "decision_resources": decision.get("resources", []),
                    "decision_authorities": decision.get("authorities", [])
                }
            )
    
    def _get_eta(self, resource_type: str) -> str:
        """Get estimated time of arrival for resource type."""
        eta_map = {
            "police": "4 mins",
            "ambulance": "5 mins",
            "fire_truck": "6 mins",
            "swat": "10 mins",
            "bomb_squad": "15 mins",
            "helicopter": "8 mins",
            "k9_unit": "7 mins",
        }
        return eta_map.get(resource_type, "unknown")
