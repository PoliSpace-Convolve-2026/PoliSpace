"""Service layer for PoliSpace backend operations."""
import sys
import os
from typing import Dict, Any, List, Optional, Tuple
import logging
from datetime import datetime
import uuid
import numpy as np
from qdrant_client.models import Filter, FieldCondition, MatchValue

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.workflow import get_workflow
from kb.knowledge_base import KnowledgeBase
from utils.state import EmergencyState, Role
from utils.config import config

logger = logging.getLogger(__name__)


class PoliSpaceService:
    """Service class for handling PoliSpace operations."""
    
    def __init__(self):
        """Initialize the service with workflow and knowledge base."""
        self.workflow = get_workflow()
        self.kb = KnowledgeBase()
        # Store active states in memory (in production, use Redis or similar)
        self.active_states: Dict[str, EmergencyState] = {}
    
    # Case Management Methods
    
    def create_new_case(self) -> EmergencyState:
        """
        Create a new emergency case.
        
        Returns:
            EmergencyState: New case state
        """
        logger.info("Creating new case")
        state = self.workflow.start_new_case()
        case_id = state.get("case_id") or str(uuid.uuid4())
        state["case_id"] = case_id
        state.setdefault("created_at", datetime.now().isoformat())
        state.setdefault("updated_at", state.get("created_at"))
        self.active_states[case_id] = state
        return state
    
    def get_case_state(self, case_id: str) -> Optional[EmergencyState]:
        """
        Get full case state.
        
        Merges state from:
        1. In-memory active_states (primary source during active calls)
        2. Local files (written by background processes)
        3. Knowledge base (for historical cases)
        
        Args:
            case_id: Case identifier
            
        Returns:
            EmergencyState or None if not found
        """
        from utils.case_state_logger import read_case_state_updates, merge_file_state_with_memory_state
        
        memory_state = None
        
        # Try memory first
        if case_id in self.active_states:
            memory_state = self.active_states[case_id]
        
        # If not in memory, try loading from KB
        if memory_state is None:
            try:
                memory_state = self.workflow.load_case_state(case_id)
                self.active_states[case_id] = memory_state
            except Exception as e:
                logger.error(f"Error loading case state: {e}")
        
        if memory_state is None:
            return None
        
        # Read file-based updates from background processes
        file_state = read_case_state_updates(case_id)
        
        # Merge file state with memory state
        merged_state = merge_file_state_with_memory_state(memory_state, file_state)
        
        # Update active_states with merged state for future requests
        self.active_states[case_id] = merged_state
        
        return merged_state
    
    def list_cases(self, limit: int = 50) -> List[Dict[str, Any]]:
        """
        List all cases.
        
        Args:
            limit: Maximum number of cases to return
            
        Returns:
            List of case metadata
        """
        return self.workflow.list_all_cases(limit=limit)
    
    def get_case_info(self, case_id: str) -> Optional[Dict[str, str]]:
        """
        Get brief case information.
        
        Args:
            case_id: Case identifier
            
        Returns:
            Dictionary with case_id, emergency_type, urgency_level, location
        """
        state = self.get_case_state(case_id)
        if not state:
            return None
        
        return {
            "case_id": state.get("case_id"),
            "emergency_type": state.get("emergency_type"),
            "urgency_level": state.get("urgency_level"),
            "location": state.get("location"),
            "created_at": state.get("created_at")
        }
    
    def get_case_summary(self, case_id: str, role: str) -> Optional[str]:
        """
        Get role-based summary for a case.
        
        Args:
            case_id: Case identifier
            role: Role for summary generation
            
        Returns:
            Summary text or None
        """
        state = self.get_case_state(case_id)
        if not state:
            return None
        
        return self.workflow.get_summary(state, role)
    
    def get_similar_cases(self, case_id: str, limit: int = 3) -> List[Dict[str, Any]]:
        """
        Get similar cases by searching in Qdrant.
        
        Args:
            case_id: Case identifier
            limit: Number of similar cases to return
            
        Returns:
            List of similar cases with scores
        """
        state = self.get_case_state(case_id)
        if not state:
            return []
        
        # Try to get from state first (cached)
        cached_similar = state.get("similar_cases", [])
        if cached_similar:
            return cached_similar[:limit]
        
        # If not in state, search for similar cases using Qdrant
        try:
            # Get the case embedding from Qdrant
            case_data = self.kb.get_case_data(case_id)
            if case_data:
                results, _ = self.kb.client.scroll(
                    collection_name=config.CASES_COLLECTION,
                    scroll_filter=Filter(
                        must=[FieldCondition(key="case_id", match=MatchValue(value=case_id))]
                    ),
                    limit=1,
                    with_vectors=True
                )
                if results:
                    query_embedding = np.array(results[0].vector)
                    similar_cases = self.kb.search_similar_cases(
                        query_embedding,
                        top_k=limit,
                        filters=None,
                        exclude_case_id=case_id
                    )
                    return similar_cases
            
            return []
        except Exception as e:
            logger.error(f"Error searching similar cases: {e}")
            return []
    
    # Call Management Methods
    
    def start_call(self, case_id: str) -> EmergencyState:
        """
        Start an emergency call.
        
        Args:
            case_id: Case identifier
            
        Returns:
            Updated case state
        """
        state = self.get_case_state(case_id)
        if not state:
            raise ValueError(f"Case {case_id} not found")
        
        logger.info(f"Starting call for case {case_id}")
        state = self.workflow.start_call(state)
        self.active_states[case_id] = state
        return state
    
    def send_message(self, case_id: str, message: str) -> EmergencyState:
        """
        Send a message during an emergency call.
        
        Args:
            case_id: Case identifier
            message: User message
            
        Returns:
            Updated case state
        """
        state = self.get_case_state(case_id)
        if not state:
            raise ValueError(f"Case {case_id} not found")
        
        logger.info(f"Processing message for case {case_id}")
        state = self.workflow.process_message(state, message)
        self.active_states[case_id] = state
        return state
    
    def end_call(self, case_id: str) -> EmergencyState:
        """
        End an emergency call and trigger full workflow.
        
        Args:
            case_id: Case identifier
            
        Returns:
            Updated case state
        """
        state = self.get_case_state(case_id)
        if not state:
            raise ValueError(f"Case {case_id} not found")
        
        logger.info(f"Ending call for case {case_id}")
        state = self.workflow.end_call(state)
        self.active_states[case_id] = state
        return state
    
    def get_messages(self, case_id: str) -> List[Dict[str, str]]:
        """
        Get call transcript messages.
        
        Args:
            case_id: Case identifier
            
        Returns:
            List of messages
        """
        state = self.get_case_state(case_id)
        if not state:
            return []
        
        return state.get("messages", [])
    
    def get_resources(self, case_id: str) -> List[Dict[str, Any]]:
        """
        Get allocated resources for a case.
        
        Args:
            case_id: Case identifier
            
        Returns:
            List of allocated resources
        """
        state = self.get_case_state(case_id)
        if not state:
            return []
        
        return state.get("resources_allocated", [])
    
    def get_authorities(self, case_id: str) -> List[str]:
        """
        Get notified authorities for a case.
        
        Args:
            case_id: Case identifier
            
        Returns:
            List of authority names
        """
        state = self.get_case_state(case_id)
        if not state:
            return []
        
        return state.get("authorities_alerted", [])
    
    # Evidence Management Methods
    
    def submit_evidence(
        self,
        case_id: str,
        evidence_type: str,
        description: str,
        file_path: Optional[str] = None
    ) -> EmergencyState:
        """
        Submit evidence for a case.
        
        Args:
            case_id: Case identifier
            evidence_type: Type of evidence
            description: Evidence description
            file_path: Optional file path
            
        Returns:
            Updated case state
        """
        state = self.get_case_state(case_id)
        if not state:
            raise ValueError(f"Case {case_id} not found")
        
        logger.info(f"Submitting evidence for case {case_id}")
        state = self.workflow.add_evidence(state, evidence_type, description, file_path)
        self.active_states[case_id] = state
        return state
    
    def get_evidence_list(self, case_id: str) -> List[Dict[str, Any]]:
        """
        Get evidence list for a case from both Neo4j and state.
        
        Args:
            case_id: Case identifier
            
        Returns:
            List of evidence items
        """
        state = self.get_case_state(case_id)
        if not state:
            return []
        
        # Get evidence from Neo4j
        neo4j_evidence = self.kb.get_case_evidence_list(case_id)
        
        # Get evidence from state
        state_evidence = state.get("evidence_collected", [])
        
        # Combine both sources
        all_evidence = []
        
        # Add Neo4j evidence
        for ev in neo4j_evidence:
            all_evidence.append({
                "evidence_id": ev.get("evidence_id"),
                "type": ev.get("evidence_type", "unknown"),
                "description": ev.get("description", ""),
                "timestamp": ev.get("timestamp", ""),
                "file_name": ev.get("file_name"),
                "from_neo4j": True
            })
        
        # Add state evidence
        for ev in state_evidence:
            all_evidence.append({
                "evidence_id": ev.get("evidence_id"),
                "type": ev.get("type", "unknown"),
                "description": ev.get("description", ""),
                "timestamp": ev.get("timestamp", ""),
                "file_name": ev.get("file_path"),
                "from_neo4j": False
            })
        
        return all_evidence
    
    def get_evidence_file(self, evidence_id: str) -> Optional[Tuple[bytes, Dict[str, Any]]]:
        """
        Get evidence file data.
        
        Args:
            evidence_id: Evidence identifier
            
        Returns:
            Tuple of (file_data, metadata) or None
        """
        return self.kb.get_evidence_file(evidence_id)
    
    # Investigation Methods
    
    def get_investigation_updates(self, case_id: str) -> List[Dict[str, Any]]:
        """
        Get investigation updates for a case.
        
        Args:
            case_id: Case identifier
            
        Returns:
            List of investigation updates
        """
        state = self.get_case_state(case_id)
        if not state:
            return []
        
        return state.get("investigation_updates", [])
    
    # Actions & Alerts Methods
    
    def get_actions(self, case_id: str) -> List[Dict[str, Any]]:
        """
        Get actions taken for a case.
        
        Args:
            case_id: Case identifier
            
        Returns:
            List of actions
        """
        state = self.get_case_state(case_id)
        if not state:
            return []
        
        return state.get("actions_taken", [])
    
    def get_alerts(self, case_id: str) -> List[Dict[str, Any]]:
        """
        Get alerts for a case.
        
        Args:
            case_id: Case identifier
            
        Returns:
            List of alerts
        """
        state = self.get_case_state(case_id)
        if not state:
            return []
        
        return state.get("alerts", [])
    
    # Knowledge Graph Methods
    
    def get_case_knowledge_graph(self, case_id: str) -> Dict[str, Any]:
        """
        Get knowledge graph for a specific case.
        
        Args:
            case_id: Case identifier
            
        Returns:
            Dictionary with nodes and edges
        """
        return self.kb.get_case_knowledge_graph(case_id)
    
    def get_all_knowledge_graph(self) -> Dict[str, Any]:
        """
        Get knowledge graph for all cases.
        
        Returns:
            Dictionary with nodes and edges
        """
        return self.kb.get_all_knowledge_graph()
    
    # Similar Case Search Methods
    
    def search_similar_cases(
        self,
        case_id: str,
        use_sinkhorn: bool = True,
        top_k: int = 5,
        filters: Optional[Dict[str, str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Search for similar cases.
        
        Args:
            case_id: Query case identifier
            use_sinkhorn: Whether to use Sinkhorn algorithm
            top_k: Number of results to return
            filters: Optional filters (emergency_type, urgency_level)
            
        Returns:
            List of similar cases with scores and context
        """
        if use_sinkhorn:
            similar_cases = self.kb.search_similar_cases_multi_evidence(
                case_id=case_id,
                top_k=top_k,
                filters=filters,
                use_sinkhorn=True
            )
        else:
            # Traditional single-embedding search
            import numpy as np
            from qdrant_client.models import Filter, FieldCondition, MatchValue
            from utils.config import config
            
            case_data = self.kb.get_case_data(case_id)
            if case_data:
                results, _ = self.kb.client.scroll(
                    collection_name=config.CASES_COLLECTION,
                    scroll_filter=Filter(
                        must=[FieldCondition(key="case_id", match=MatchValue(value=case_id))]
                    ),
                    limit=1,
                    with_vectors=True
                )
                if results:
                    query_embedding = np.array(results[0].vector)
                    similar_cases = self.kb.search_similar_cases(
                        query_embedding,
                        top_k=top_k,
                        filters=filters,
                        exclude_case_id=case_id
                    )
                else:
                    similar_cases = []
            else:
                similar_cases = []
        
        # Enrich with evidence and graph context
        enriched_results = []
        for case in similar_cases:
            case_id_result = case['id']
            
            # Get evidence
            evidence_list = self.kb.search_evidence(case_id_result, top_k=5)
            evidence = [
                {
                    "evidence_id": ev.get("id"),
                    "type": ev.get("metadata", {}).get("evidence_type", "unknown"),
                    "description": ev.get("metadata", {}).get("description", "")[:150],
                    "timestamp": ev.get("metadata", {}).get("timestamp", "")
                }
                for ev in evidence_list
            ]
            
            # Get graph context
            try:
                graph_data = self.kb.get_case_knowledge_graph(case_id_result)
            except Exception as e:
                logger.error(f"Error getting graph for case {case_id_result}: {e}")
                graph_data = {"nodes": [], "edges": []}
            
            enriched_results.append({
                "case": case,
                "evidence": evidence,
                "graph_context": graph_data
            })
        
        return enriched_results


    # Location Map Methods
    
    def get_bounding_box(self) -> Dict[str, float]:
        """
        Get the bounding box for the map area (Chelsea, Manhattan).
        
        Returns:
            Dictionary with south, north, west, east coordinates
        """
        return {
            "south": 40.7434743,
            "north": 40.7465625,
            "west": -73.9920497,
            "east": -73.9880697
        }
    
    def get_all_locations(self, limit: int = 100) -> List[Dict[str, Any]]:
        """
        Get all seeded locations with coordinates.
        
        Args:
            limit: Maximum number of locations to return
            
        Returns:
            List of location data with coordinates
        """
        try:
            if not self.kb.client.collection_exists(config.LOCATIONS_COLLECTION):
                logger.warning("Locations collection does not exist")
                return []
            
            results, _ = self.kb.client.scroll(
                collection_name=config.LOCATIONS_COLLECTION,
                limit=limit,
                with_payload=True
            )
            
            locations = []
            for result in results:
                location = {
                    "location_id": str(result.id),
                    "name": result.payload.get("name", "Unknown"),
                    "latitude": result.payload.get("latitude"),
                    "longitude": result.payload.get("longitude"),
                    "category": result.payload.get("category"),
                    "description": result.payload.get("description"),
                    "amenity": result.payload.get("amenity"),
                }
                locations.append(location)
            
            logger.info(f"Retrieved {len(locations)} locations for map")
            return locations
            
        except Exception as e:
            logger.error(f"Error getting locations: {e}")
            return []
    
    def get_all_resources_with_coordinates(self) -> List[Dict[str, Any]]:
        """
        Get all resources with their coordinates for map display.
        
        Returns:
            List of resources with coordinate data
        """
        try:
            if not self.kb.client.collection_exists(config.RESOURCES_COLLECTION):
                logger.warning("Resources collection does not exist")
                return []
            
            results, _ = self.kb.client.scroll(
                collection_name=config.RESOURCES_COLLECTION,
                limit=100,
                with_payload=True
            )
            
            resources = []
            for result in results:
                lat = result.payload.get("lat")
                lon = result.payload.get("lon")
                
                # Only include resources with valid coordinates
                if lat is not None and lon is not None:
                    resource = {
                        "resource_id": result.payload.get("resource_id", str(result.id)),
                        "unit_id": result.payload.get("unit_id", "Unknown"),
                        "resource_type": result.payload.get("resource_type", "unknown"),
                        "status": result.payload.get("status", "unknown"),
                        "latitude": lat,
                        "longitude": lon,
                        "location": result.payload.get("location", "Unknown"),
                        "capacity": result.payload.get("capacity", 0),
                    }
                    resources.append(resource)
            
            logger.info(f"Retrieved {len(resources)} resources with coordinates for map")
            return resources
            
        except Exception as e:
            logger.error(f"Error getting resources: {e}")
            return []
    
    def search_similar_locations(
        self,
        query: str,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Search for similar locations using vector similarity.
        
        Args:
            query: Location description query (e.g., "near coffee shop, cycle stand")
            top_k: Number of results to return
            
        Returns:
            List of similar locations with confidence scores
        """
        try:
            from kb.embeddings import JinaEmbedder
            
            # Create query embedding
            embedder = JinaEmbedder()
            query_embedding = embedder.embed_query(query)
            
            # Search for similar locations
            similar_locations = self.kb.search_similar_locations(
                query_embedding=query_embedding,
                location_artifacts=query,
                top_k=top_k
            )
            
            # Format results
            results = []
            for loc in similar_locations:
                results.append({
                    "location_id": str(loc.get("location_id", "")),
                    "name": loc.get("name", "Unknown"),
                    "latitude": loc.get("latitude"),
                    "longitude": loc.get("longitude"),
                    "category": loc.get("category"),
                    "description": loc.get("description"),
                    "confidence": loc.get("confidence", 0.0),
                    "full_description": loc.get("full_description"),
                })
            
            logger.info(f"Found {len(results)} similar locations for query: {query[:50]}...")
            return results
            
        except Exception as e:
            logger.error(f"Error searching similar locations: {e}")
            return []
    
    def get_map_data(self, location_limit: int = 100) -> Dict[str, Any]:
        """
        Get complete map data including bounding box, locations, and resources.
        
        Args:
            location_limit: Maximum number of locations to return
            
        Returns:
            Dictionary with bounding_box, locations, and resources
        """
        return {
            "bounding_box": self.get_bounding_box(),
            "locations": self.get_all_locations(limit=location_limit),
            "resources": self.get_all_resources_with_coordinates(),
        }


# Singleton instance
_service_instance: Optional[PoliSpaceService] = None


def get_service() -> PoliSpaceService:
    """Get or create the service singleton."""
    global _service_instance
    if _service_instance is None:
        _service_instance = PoliSpaceService()
    return _service_instance
