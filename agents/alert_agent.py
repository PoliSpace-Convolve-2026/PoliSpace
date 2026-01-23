"""Alert Agent - Detects anomalies and patterns."""
import logging
from typing import Dict, Any, List
from datetime import datetime

from langchain.schema import HumanMessage, SystemMessage

from agents.base_agent import BaseAgent
from utils.state import EmergencyState
from utils.config import config
from utils.llm_factory import get_thoughtful_llm
from kb.knowledge_base import KnowledgeBase

logger = logging.getLogger(__name__)


class AlertAgent(BaseAgent):
    """
    Agent that detects anomalies and raises alerts:
    - Pattern-based anomalies
    - Unusual case characteristics
    - Potential connections to other cases
    - Resource allocation issues
    """
    
    def __init__(self, kb: KnowledgeBase):
        super().__init__("AlertAgent", kb)
        
        self.llm = get_thoughtful_llm(temperature=0.1)
    
    def process(self, state: EmergencyState) -> EmergencyState:
        """Detect anomalies and raise alerts."""
        state["current_agent"] = self.name
        
        alerts = []
        
        # Check for pattern anomalies
        pattern_alerts = self._check_patterns(state)
        alerts.extend(pattern_alerts)
        
        # Check for resource issues
        resource_alerts = self._check_resources(state)
        alerts.extend(resource_alerts)
        
        # Check for unusual characteristics
        unusual_alerts = self._check_unusual_characteristics(state)
        alerts.extend(unusual_alerts)
        
        if alerts:
            state["alerts"] = alerts
            self.log_action(state, "alerts_raised", {
                "count": len(alerts),
                "types": [a["type"] for a in alerts]
            })
        
        return state
    
    def _check_patterns(self, state: EmergencyState) -> List[Dict[str, Any]]:
        """Check for pattern-based anomalies."""
        alerts = []
        similar_cases = state.get("similar_cases", [])
        
        # High similarity might indicate a pattern
        if similar_cases:
            high_similarity_cases = [
                case for case in similar_cases 
                if case.get("score", 0) > 0.85
            ]
            
            if len(high_similarity_cases) >= 2:
                alerts.append({
                    "type": "pattern_detected",
                    "severity": "high",
                    "message": f"Multiple highly similar cases detected ({len(high_similarity_cases)} cases)",
                    "details": high_similarity_cases,
                    "timestamp": datetime.now().isoformat()
                })
        
        return alerts
    
    def _check_resources(self, state: EmergencyState) -> List[Dict[str, Any]]:
        """Check for resource allocation issues."""
        alerts = []
        resources = state.get("resources_allocated", [])
        urgency = state.get("urgency_level", "medium")
        
        # Check if critical situation has enough resources
        if urgency == "critical" and len(resources) < 3:
            alerts.append({
                "type": "insufficient_resources",
                "severity": "high",
                "message": "Critical situation may require additional resources",
                "details": {"allocated": len(resources), "urgency": urgency},
                "timestamp": datetime.now().isoformat()
            })
        
        return alerts
    
    def _check_unusual_characteristics(self, state: EmergencyState) -> List[Dict[str, Any]]:
        """Check for unusual case characteristics."""
        alerts = []
        
        # Check for terrorism indicators
        if state.get("emergency_type") == "terrorism":
            alerts.append({
                "type": "high_priority_incident",
                "severity": "critical",
                "message": "Terrorism incident requires immediate high-level coordination",
                "timestamp": datetime.now().isoformat()
            })
        
        # Check for location issues
        if not state.get("location") and state.get("urgency_level") in ["critical", "high"]:
            alerts.append({
                "type": "missing_critical_info",
                "severity": "high",
                "message": "Location unknown for high-priority emergency",
                "timestamp": datetime.now().isoformat()
            })
        
        return alerts
    
    def trigger_alert(self, case_id: str, alert_type: str, message: str, severity: str = "medium"):
        """Manually trigger an alert for a case."""
        logger.warning(f"ALERT [{severity.upper()}] for case {case_id}: {alert_type} - {message}")
        # In production, this would trigger actual notifications
