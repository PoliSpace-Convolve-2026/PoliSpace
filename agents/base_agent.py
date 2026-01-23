"""Base agent class for PoliSpace."""
import logging
from typing import Dict, Any
from abc import ABC, abstractmethod

from utils.state import EmergencyState
from kb.knowledge_base import KnowledgeBase
from kb.embeddings import get_embedder

logger = logging.getLogger(__name__)


class BaseAgent(ABC):
    """Base class for all agents in the PoliSpace system."""
    
    def __init__(self, name: str, kb: KnowledgeBase):
        """
        Initialize base agent.
        
        Args:
            name: Agent name
            kb: Knowledge base instance
        """
        self.name = name
        self.kb = kb
        self.embedder = get_embedder()
        logger.info(f"Initialized agent: {name}")
    
    @abstractmethod
    def process(self, state: EmergencyState) -> EmergencyState:
        """
        Process the current state and return updated state.
        
        Args:
            state: Current emergency state
            
        Returns:
            Updated emergency state
        """
        pass
    
    def log_action(self, state: EmergencyState, action: str, details: Dict[str, Any]):
        """
        Log an action taken by this agent.
        
        Args:
            state: Current state
            action: Action type
            details: Action details
        """
        action_record = {
            "agent": self.name,
            "action": action,
            "details": details,
            "timestamp": state.get("timestamp", "")
        }
        
        if "actions_taken" not in state:
            state["actions_taken"] = []
        
        state["actions_taken"].append(action_record)
        logger.info(f"{self.name} - {action}: {details}")
    
    def add_message(self, state: EmergencyState, role: str, content: str):
        """
        Add a message to the conversation history.
        
        Args:
            state: Current state
            role: Message role (user/assistant/system)
            content: Message content
        """
        if "messages" not in state:
            state["messages"] = []
        
        state["messages"].append({
            "role": role,
            "content": content
        })
