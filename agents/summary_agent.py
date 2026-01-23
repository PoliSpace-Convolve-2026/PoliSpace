"""Summary Agent - Generates role-based summaries of cases."""
import logging
from typing import Dict, Any
from datetime import datetime

from langchain.schema import HumanMessage, SystemMessage

from agents.base_agent import BaseAgent
from utils.state import EmergencyState, Role
from utils.config import config
from utils.llm_factory import get_thoughtful_llm
from kb.knowledge_base import KnowledgeBase

logger = logging.getLogger(__name__)


class SummaryAgent(BaseAgent):
    """
    Agent that generates summaries tailored to different roles:
    - Superintendent: High-level overview, resources, authorities involved
    - Detective: Investigation details, evidence, leads
    - Constable: Action items, location, immediate tasks
    - Public Relations: Public-safe information, media talking points
    """
    
    def __init__(self, kb: KnowledgeBase):
        super().__init__("SummaryAgent", kb)
        
        self.llm = get_thoughtful_llm(temperature=0.2)
    
    def process(self, state: EmergencyState) -> EmergencyState:
        """Generate role-based summaries."""
        state["current_agent"] = self.name
        
        # Generate summaries for different roles
        # Store using string values (not Role attributes) for stable key types
        summaries = {}
        
        summaries[Role.SUPERINTENDENT] = self._generate_superintendent_summary(state)
        summaries[Role.DETECTIVE] = self._generate_detective_summary(state)
        summaries[Role.CONSTABLE] = self._generate_constable_summary(state)
        summaries[Role.PUBLIC_RELATIONS] = self._generate_pr_summary(state)
        summaries[Role.DISPATCHER] = self._generate_dispatcher_summary(state)
        summaries[Role.FORENSICS] = self._generate_forensics_summary(state)
        
        state["summaries"] = summaries
        
        # Write summaries to local file for frontend consumption
        try:
            from utils.case_state_logger import write_case_state_update
            case_id = state.get("case_id")
            
            if summaries:
                write_case_state_update(
                    case_id=case_id,
                    update_type="summaries",
                    data={"summaries": summaries}
                )
                logger.info(f"Written summaries for {len(summaries)} roles to local file for case {case_id}")
        except Exception as e:
            logger.error(f"Error writing summaries to local file: {e}")
        
        self.log_action(state, "summaries_generated", {
            "roles": list(summaries.keys())
        })
        
        # Workflow complete for now
        state["workflow_complete"] = True
        state["next_agent"] = None
        
        return state
    
    def _generate_superintendent_summary(self, state: EmergencyState) -> str:
        """Generate summary for superintendent (high-level overview)."""
        # Get values with proper defaults
        emergency_type = state.get('emergency_type') or 'To be determined'
        urgency_level = state.get('urgency_level') or 'To be determined'
        location = state.get('location') or 'To be determined'
        
        template = f"""HIGH-LEVEL CASE SUMMARY
Case ID: {state.get('case_id', 'N/A')}
Timestamp: {state.get('timestamp', 'N/A')}

SITUATION:
- Type: {emergency_type.upper() if emergency_type != 'To be determined' else emergency_type}
- Urgency: {urgency_level.upper() if urgency_level != 'To be determined' else urgency_level}
- Location: {location}

RESOURCES DEPLOYED:
{self._format_resources(state.get('resources_allocated', []))}

AUTHORITIES NOTIFIED:
{', '.join(state.get('authorities_alerted', ['None']))}

ACTIONS TAKEN:
{len(state.get('actions_taken', []))} actions logged

STATUS: {'In Progress' if not state.get('workflow_complete') else 'Initial Response Complete'}
"""
        return template
    
    def _generate_detective_summary(self, state: EmergencyState) -> str:
        """Generate summary for detective (investigation focus)."""
        similar_cases = state.get('similar_cases', [])
        similar_info = "\n".join([
            f"- Case similarity: {case.get('score', 0):.2f}"
            for case in similar_cases[:3]
        ]) if similar_cases else "No similar cases found"
        
        # Get values with proper defaults
        emergency_type = state.get('emergency_type') or 'To be determined'
        location = state.get('location') or 'To be determined'
        
        template = f"""INVESTIGATION SUMMARY
Case ID: {state.get('case_id', 'N/A')}

INCIDENT DETAILS:
- Type: {emergency_type}
- Location: {location}
- Time: {state.get('timestamp', 'N/A')}

INITIAL ASSESSMENT:
{state.get('call_transcript', 'No transcript available')}

SIMILAR CASES:
{similar_info}

EVIDENCE COLLECTED:
{len(state.get('evidence_collected', []))} items

INVESTIGATION UPDATES:
{len(state.get('investigation_updates', []))} updates

NEXT STEPS:
- Secure scene
- Collect evidence
- Interview witnesses
- Review similar cases
"""
        return template
    
    def _generate_constable_summary(self, state: EmergencyState) -> str:
        """Generate summary for constable (action-oriented)."""
        # Get values with proper defaults
        location = state.get('location') or 'Location to be confirmed'
        emergency_type = state.get('emergency_type') or 'Emergency type to be confirmed'
        urgency_level = state.get('urgency_level') or 'medium'
        
        template = f"""FIELD OFFICER BRIEFING
Case ID: {state.get('case_id', 'N/A')}

IMMEDIATE ACTIONS REQUIRED:
- Respond to: {location}
- Emergency Type: {emergency_type}
- Urgency: {urgency_level.upper()}

YOUR ASSIGNMENT:
- Secure the scene
- Ensure public safety
- Await further instructions
- Report any developments

RESOURCES ON SCENE:
{self._format_resources(state.get('resources_allocated', []))}

PROTOCOLS:
Follow standard {emergency_type} response procedures
"""
        return template
    
    def _generate_pr_summary(self, state: EmergencyState) -> str:
        """Generate summary for public relations (public-safe information)."""
        template = f"""PUBLIC INFORMATION SUMMARY
Case ID: {state.get('case_id', 'N/A')[:8]}... (Internal Use)

PUBLIC STATEMENT POINTS:
- Emergency Type: {self._sanitize_for_public(state.get('emergency_type', 'incident'))}
- Location: {self._generalize_location(state.get('location', 'area'))}
- Time: {self._format_time(state.get('timestamp', ''))}
- Status: Emergency services are responding

WHAT TO SHARE:
✓ Emergency services have been dispatched
✓ Situation is being handled by appropriate authorities
✓ Public safety is our priority

WHAT NOT TO SHARE:
✗ Specific addresses or victim information
✗ Details of ongoing operations
✗ Names of individuals involved
✗ Tactical information

MEDIA TALKING POINTS:
"Our emergency services are currently responding to an incident in the {self._generalize_location(state.get('location', 'area'))}. 
Appropriate resources have been deployed. We will provide updates as the situation develops. 
Public safety remains our top priority."
"""
        return template
    
    def _generate_dispatcher_summary(self, state: EmergencyState) -> str:
        """Generate summary for dispatcher."""
        # Get values with proper defaults
        emergency_type = state.get('emergency_type') or 'To be determined'
        location = state.get('location') or 'To be determined'
        urgency_level = state.get('urgency_level') or 'medium'
        
        template = f"""DISPATCH SUMMARY
Case ID: {state.get('case_id', 'N/A')}

CALL INFORMATION:
- Time: {state.get('timestamp', 'N/A')}
- Type: {emergency_type}
- Location: {location}
- Urgency: {urgency_level}

UNITS DISPATCHED:
{self._format_resources_detailed(state.get('resources_allocated', []))}

RESPONSE STATUS:
{self._get_response_status(state)}
"""
        return template
    
    def _generate_forensics_summary(self, state: EmergencyState) -> str:
        """Generate summary for forensics (evidence analysis focus)."""
        # Get values with proper defaults
        emergency_type = state.get('emergency_type') or 'To be determined'
        location = state.get('location') or 'To be determined'
        evidence_items = state.get('evidence_collected', [])
        investigation_updates = state.get('investigation_updates', [])
        
        # Format evidence list
        evidence_list = []
        for idx, item in enumerate(evidence_items[:10], 1):  # Limit to 10 items
            evidence_type = item.get('type', 'unknown')
            description = item.get('description', 'No description')[:80]
            evidence_list.append(f"  {idx}. [{evidence_type.upper()}] {description}")
        
        evidence_section = "\n".join(evidence_list) if evidence_list else "  No evidence collected yet"
        
        template = f"""FORENSICS ANALYSIS REPORT
Case ID: {state.get('case_id', 'N/A')}

INCIDENT CLASSIFICATION:
- Type: {emergency_type}
- Location: {location}
- Time: {state.get('timestamp', 'N/A')}

EVIDENCE INVENTORY ({len(evidence_items)} items):
{evidence_section}

INVESTIGATION UPDATES:
{len(investigation_updates)} forensic updates recorded

ANALYSIS PRIORITIES:
- Process all physical evidence
- Document chain of custody
- Conduct laboratory analysis
- Cross-reference with evidence database
- Prepare forensic report

EVIDENCE HANDLING NOTES:
- Maintain sterile collection procedures
- Document all evidence transfers
- Store evidence per protocol
- Update evidence tracking system
"""
        return template
    
    def _format_resources(self, resources: list) -> str:
        """Format resources list."""
        if not resources:
            return "None deployed yet"
        
        return "\n".join([
            f"- {r.get('type', 'Unknown').upper()} {r.get('unit_id', '')} ({r.get('status', 'unknown')})"
            for r in resources
        ])
    
    def _format_resources_detailed(self, resources: list) -> str:
        """Format resources with detailed information."""
        if not resources:
            return "None"
        
        return "\n".join([
            f"- {r.get('unit_id', 'Unknown')}: {r.get('status', 'unknown')} - ETA: {r.get('eta', 'unknown')}"
            for r in resources
        ])
    
    def _sanitize_for_public(self, emergency_type: str) -> str:
        """Convert internal emergency types to public-friendly terms."""
        mapping = {
            "crime": "incident",
            "terrorism": "security incident",
            "medical": "medical emergency",
            "fire": "fire emergency",
            "accident": "traffic incident"
        }
        return mapping.get(emergency_type, "incident")
    
    def _generalize_location(self, location: str) -> str:
        """Generalize location for public information."""
        if not location or location == "unknown":
            return "the area"
        # In production, implement actual generalization logic
        # For now, just return a generic area
        return location.split(",")[0] if "," in location else location
    
    def _format_time(self, timestamp: str) -> str:
        """Format timestamp for public consumption."""
        if not timestamp:
            return "recently"
        try:
            dt = datetime.fromisoformat(timestamp)
            return dt.strftime("%I:%M %p")
        except:
            return "recently"
    
    def _get_response_status(self, state: EmergencyState) -> str:
        """Get response status."""
        resources = state.get('resources_allocated', [])
        if not resources:
            return "Awaiting dispatch"
        
        dispatched = sum(1 for r in resources if r.get('status') == 'dispatched')
        return f"{dispatched} units dispatched, {len(resources) - dispatched} on standby"
    
    def get_summary_for_role(self, state: EmergencyState, role: str) -> str:
        """
        Get summary for a specific role.
        
        Handles different role formats:
        - Enum-like objects with .value attribute
        - Plain strings (uppercase or lowercase)
        """
        summaries = state.get("summaries", {})
        
        # Handle enum-like objects with .value attribute
        if hasattr(role, 'value'):
            role = role.value
        
        # Try exact match first
        if role in summaries:
            return summaries[role]
        
        # Try lowercase match (since Role constants are lowercase)
        role_lower = role.lower()
        if role_lower in summaries:
            return summaries[role_lower]
        
        # Try uppercase match
        role_upper = role.upper()
        if role_upper in summaries:
            return summaries[role_upper]
        
        return "Summary not available for this role."
