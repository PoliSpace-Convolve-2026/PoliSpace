"""LangGraph workflow for PoliSpace agent orchestration."""
import logging
from typing import Dict, Any
from datetime import datetime
import uuid

from langgraph.graph import StateGraph, END
from langchain_core.messages import HumanMessage

from utils.state import EmergencyState
from kb.knowledge_base import KnowledgeBase
from agents.emergency_call_agent import EmergencyCallAgent
from agents.immediate_trigger_agent import ImmediateTriggerAgent
from agents.summary_agent import SummaryAgent
from agents.investigator_module import InvestigatorModule
from agents.alert_agent import AlertAgent

logger = logging.getLogger(__name__)


class PoliSpaceWorkflow:
    """
    Main workflow orchestrating all PoliSpace agents using LangGraph.
    """
    
    def __init__(self):
        """Initialize workflow with all agents."""
        self.kb = KnowledgeBase()
        
        # Initialize all agents
        self.emergency_call_agent = EmergencyCallAgent(self.kb)
        self.trigger_agent = ImmediateTriggerAgent(self.kb)
        self.summary_agent = SummaryAgent(self.kb)
        self.investigator_module = InvestigatorModule(self.kb)
        self.alert_agent = AlertAgent(self.kb)
        
        # Build the graph
        self.graph = self._build_graph()
    
    def _build_graph(self) -> StateGraph:
        """Build the LangGraph workflow."""
        workflow = StateGraph(EmergencyState)
        
        # Add nodes for each agent
        workflow.add_node("emergency_call", self._emergency_call_node)
        workflow.add_node("trigger", self._trigger_node)
        workflow.add_node("alert", self._alert_node)
        workflow.add_node("investigate", self._investigate_node)
        workflow.add_node("summarize", self._summarize_node)
        
        # Set entry point
        workflow.set_entry_point("emergency_call")
        
        # Define edges (workflow flow)
        workflow.add_conditional_edges(
            "emergency_call",
            self._route_from_call,
            {
                "trigger": "trigger",
                "continue": END,
            }
        )
        
        workflow.add_edge("trigger", "alert")
        workflow.add_edge("alert", "investigate")
        workflow.add_edge("investigate", "summarize")
        workflow.add_edge("summarize", END)
        
        return workflow.compile()
    
    def _emergency_call_node(self, state: EmergencyState) -> EmergencyState:
        """Process emergency call."""
        logger.info("Executing emergency call agent")
        return self.emergency_call_agent.process(state)
    
    def _trigger_node(self, state: EmergencyState) -> EmergencyState:
        """Trigger immediate response."""
        logger.info("Executing immediate trigger agent")
        return self.trigger_agent.process(state)
    
    def _alert_node(self, state: EmergencyState) -> EmergencyState:
        """Check for alerts and anomalies."""
        logger.info("Executing alert agent")
        return self.alert_agent.process(state)
    
    def _investigate_node(self, state: EmergencyState) -> EmergencyState:
        """Run investigation."""
        logger.info("Executing investigator module")
        return self.investigator_module.process(state)
    
    def _summarize_node(self, state: EmergencyState) -> EmergencyState:
        """Generate summaries."""
        logger.info("Executing summary agent")
        return self.summary_agent.process(state)
    
    def _route_from_call(self, state: EmergencyState) -> str:
        """Route from emergency call based on state."""
        # If call is ended and workflow hasn't been completed yet, proceed to full workflow
        if state.get("call_status") == "ended" and not state.get("workflow_complete"):
            # Move to full workflow: trigger -> alert -> investigate -> summarize
            return "trigger"
        # Otherwise, stay in conversation (keep accepting messages) or skip if already complete
        return "continue"
    
    def process_message(self, state: EmergencyState, message: str) -> EmergencyState:
        """
        Process a single message through the workflow.
        
        Args:
            state: Current state
            message: User message
            
        Returns:
            Updated state
        """
        # Add user message to state
        if "messages" not in state:
            state["messages"] = []
        
        state["messages"].append({
            "role": "user",
            "content": message
        })
        
        # Set call status to active if it's the first message
        if state.get("call_status") == "idle":
            state["call_status"] = "active"
            state["call_started_at"] = datetime.now().isoformat()
        
        # Run through graph (stays in emergency_call node, doesn't auto-trigger)
        result = self.graph.invoke(state)
        
        return result
    
    def start_call(self, state: EmergencyState) -> EmergencyState:
        """
        Start a call with initial greeting.
        
        Args:
            state: Current state
            
        Returns:
            Updated state with initial greeting
        """
        if "messages" not in state:
            state["messages"] = []
        
        state["call_status"] = "active"
        state["call_started_at"] = datetime.now().isoformat()
        
        # Add initial greeting from dispatcher
        state["messages"].append({
            "role": "assistant",
            "content": "911, what is your emergency? Please describe what's happening."
        })
        
        return state
    
    def end_call(self, state: EmergencyState) -> EmergencyState:
        """
        End the call - LIGHTWEIGHT VERSION.
        
        This method:
        1. Marks the call as ended
        2. Stores the complete transcript
        3. Does NOT run the full workflow (that happens in background process)
        
        The full workflow (trigger → alert → investigate → summarize) should be 
        triggered in a separate background process to avoid blocking the backend.
        
        Args:
            state: Current state
            
        Returns:
            Updated state with call_status = 'ended'
        """
        state["call_status"] = "ended"
        state["call_ended_at"] = datetime.now().isoformat()
        
        # Reset the thinking_llm_process_started flag so it can be triggered again if needed
        # in future calls or sessions
        if state.get("thinking_llm_process_started"):
            logger.info(f"Resetting thinking_llm_process_started flag for case {state.get('case_id')}")
            state["thinking_llm_process_started"] = False
        
        # Also reset legacy flag for backward compatibility
        if state.get("thinking_llm_started"):
            logger.info(f"Resetting thinking_llm_started flag for case {state.get('case_id')}")
            state["thinking_llm_started"] = False
        
        # Reset metadata extraction flag to allow re-extraction if needed
        if state.get("metadata_extraction_complete"):
            state["metadata_extraction_complete"] = False
        
        # Store complete transcript in evidence (this is quick)
        # The emergency_call_agent will handle this when process is called
        logger.info(f"Call ended for case {state.get('case_id')} - full workflow will run in background")
        
        return state
    
    def run_post_call_workflow(self, state: EmergencyState) -> EmergencyState:
        """
        Run the full post-call workflow.
        
        This is the HEAVY operation that should run in a background process:
        - Emergency call agent processes final transcript
        - Trigger agent runs
        - Alert agent checks for anomalies
        - Investigator runs full investigation
        - Summary agent generates summaries
        
        This method is intended to be called from a background process,
        not from the main FastAPI event loop.
        
        Args:
            state: Current state
            
        Returns:
            Updated state with complete workflow results
        """
        logger.info(f"🔄 Running post-call workflow in background for case {state.get('case_id')}")
        
        # Run through full workflow graph
        # This will:
        # 1. First call emergency_call_agent which will update the case with complete transcript
        # 2. Then route to full workflow (trigger → alert → investigate → summarize)
        result = self.graph.invoke(state)
        
        logger.info(f"✅ Post-call workflow completed for case {state.get('case_id')}")
        
        return result
    
    def start_new_case(self) -> EmergencyState:
        """Start a new emergency case."""
        state: EmergencyState = {
            "case_id": str(uuid.uuid4()),
            "messages": [],
            "actions_taken": [],
            "evidence_collected": [],
            "investigation_updates": [],
            "workflow_complete": False,
            "call_status": "idle",
            "resources_allocated": [],
            "authorities_alerted": [],
            "recent_allocations": [],
            "call_transcript_stored": False,
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
        }
        return state

    @staticmethod
    def _normalize_evidence_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
        """Normalize evidence payload to the internal schema used by responses."""
        if payload is None:
            payload = {}

        evidence_type = payload.get("type") or payload.get("evidence_type") or "unknown"
        description = payload.get("description") or payload.get("summary") or ""
        timestamp = payload.get("timestamp") or payload.get("created_at") or ""
        file_name = payload.get("file_name") or payload.get("file_path") or payload.get("minio_path")

        return {
            "evidence_id": payload.get("evidence_id"),
            "type": evidence_type,
            "description": description,
            "timestamp": timestamp,
            "file_name": file_name,
            "from_neo4j": bool(payload.get("from_neo4j", False)) or payload.get("storage_type") == "neo4j",
        }
    
    def add_evidence(
        self, 
        state: EmergencyState, 
        evidence_type: str,
        description: str,
        file_path: str = None
    ) -> EmergencyState:
        """Add evidence to a case."""
        evidence = {
            "type": evidence_type,
            "description": description,
            "file_path": file_path,
            "timestamp": datetime.now().isoformat()
        }
        
        self.investigator_module.add_evidence(state, evidence)
        
        # Re-run investigation with new evidence
        state = self.investigator_module.process(state)
        
        return state
    
    def get_summary(self, state: EmergencyState, role: str) -> str:
        """Get summary for a specific role."""
        return self.summary_agent.get_summary_for_role(state, role)
    
    def list_all_cases(self, limit: int = 100) -> list:
        """List all cases from the knowledge base."""
        return self.kb.list_all_cases(limit)
    
    def load_case_state(self, case_id: str) -> EmergencyState:
        """
        Load a case state from the knowledge base.
        
        Args:
            case_id: The case ID to load
            
        Returns:
            EmergencyState with case data
        """
        # Get case data from KB
        case_data = self.kb.get_case_data(case_id)
        
        if not case_data:
            raise ValueError(f"Case {case_id} not found")
        
        # Get evidence for the case and normalize for downstream response models
        evidence = self.kb.search_evidence(case_id=case_id, top_k=100)
        normalized_evidence = [self._normalize_evidence_payload(e.get("metadata", {})) for e in evidence]
        
        # Get investigation updates
        investigation_updates = self.kb.get_case_investigation_history(case_id)
        
        # Build state from case data with all required fields
        state: EmergencyState = {
            "case_id": case_data.get("case_id", case_id),
            "timestamp": case_data.get("created_at", ""),
            "emergency_type": case_data.get("emergency_type"),
            "urgency_level": case_data.get("urgency_level"),
            "location": case_data.get("location"),
            "call_status": "ended",
            "call_transcript": case_data.get("description", ""),
            "caller_info": {},
            "situation_summary": case_data.get("description", ""),
            "required_resources": [],
            "similar_cases": [],
            "relevant_protocols": [],
            "messages": [],
            "actions_taken": [],
            "evidence_collected": normalized_evidence,
            "investigation_updates": [i.get("data", {}) for i in investigation_updates],
            "workflow_complete": True,
            "resources_allocated": [],
            "authorities_alerted": [],
            "recent_allocations": [],
            "summaries": {},
            "current_agent": "SummaryAgent",
            "next_agent": None
        }
        
        # Generate summaries for this case
        state = self.summary_agent.process(state)
        
        return state


# Global workflow instance
_workflow = None


def get_workflow() -> PoliSpaceWorkflow:
    """Get or create global workflow instance."""
    global _workflow
    if _workflow is None:
        _workflow = PoliSpaceWorkflow()
    return _workflow
