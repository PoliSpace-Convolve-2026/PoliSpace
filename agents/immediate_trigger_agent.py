"""Immediate Trigger Agent - Allocates resources and triggers emergency response."""
import logging
import math
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime

from langchain.schema import HumanMessage, SystemMessage

from agents.base_agent import BaseAgent
from utils.state import EmergencyState, ResourceType
from utils.config import config
from utils.llm_factory import get_thoughtful_llm
from kb.knowledge_base import KnowledgeBase

logger = logging.getLogger(__name__)


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculate the great circle distance between two points on Earth (in kilometers).
    
    Args:
        lat1, lon1: Coordinates of first point
        lat2, lon2: Coordinates of second point
    
    Returns:
        Distance in kilometers
    """
    # Convert to radians
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    
    # Haversine formula
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
    c = 2 * math.asin(math.sqrt(a))
    
    # Radius of Earth in kilometers
    r = 6371
    
    return c * r


def calculate_eta(distance_km: float, resource_type: str) -> str:
    """
    Calculate estimated time of arrival based on distance and resource type.
    
    Args:
        distance_km: Distance in kilometers
        resource_type: Type of resource (affects travel speed)
    
    Returns:
        ETA as formatted string
    """
    # Average speeds in km/h
    speed_map = {
        "police": 60,  # Fast response
        "ambulance": 50,
        "fire_truck": 45,
        "swat": 70,  # Faster response for critical situations
        "bomb_squad": 55,
        "k9_unit": 60,
        "helicopter": 180  # Much faster
    }
    
    speed = speed_map.get(resource_type, 50)
    time_hours = distance_km / speed
    time_minutes = int(time_hours * 60)
    
    # Add buffer time for preparation
    time_minutes += 2
    
    return f"{time_minutes} minutes"


class ImmediateTriggerAgent(BaseAgent):
    """
    Agent that immediately triggers emergency response:
    - Allocates resources (police cars, ambulances, etc.)
    - Alerts higher authorities if needed
    - Coordinates with hospitals, fire brigades, bomb squad
    - Uses similar cases and protocols from KB
    """
    
    def __init__(self, kb: KnowledgeBase):
        super().__init__("ImmediateTriggerAgent", kb)
        
        self.llm = get_thoughtful_llm(temperature=0.1)
    
    def process(self, state: EmergencyState) -> EmergencyState:
        """Trigger immediate emergency response."""
        state["current_agent"] = self.name
        
        # Get relevant protocols from KB
        protocols = self._get_relevant_protocols(state)
        state["relevant_protocols"] = protocols
        
        # Determine resource allocation
        resources = self._allocate_resources(state, protocols)
        state["resources_allocated"] = resources
        
        # Determine authorities to alert
        authorities = self._determine_authorities(state)
        state["authorities_alerted"] = authorities
        
        # Trigger notifications (simulated)
        self._trigger_notifications(state, resources, authorities)
        
        # Write to local file for frontend consumption
        # This ensures frontend gets updates even from background processes
        try:
            from utils.case_state_logger import write_case_state_update
            case_id = state.get("case_id")
            
            if resources:
                write_case_state_update(
                    case_id=case_id,
                    update_type="resources_allocated",
                    data={"resources_allocated": resources}
                )
                logger.info(f"Written {len(resources)} resources to local file for case {case_id}")
            
            if authorities:
                write_case_state_update(
                    case_id=case_id,
                    update_type="authorities_alerted",
                    data={"authorities_alerted": authorities}
                )
                logger.info(f"Written authorities to local file for case {case_id}")
        except Exception as e:
            logger.error(f"Error writing to local file: {e}")
        
        # Log actions
        self.log_action(state, "resources_allocated", {
            "resources": [r["type"] for r in resources],
            "count": len(resources)
        })
        
        self.log_action(state, "authorities_alerted", {
            "authorities": authorities
        })
        
        # Move to next agent
        state["next_agent"] = "SummaryAgent"
        
        return state
    
    def _get_relevant_protocols(self, state: EmergencyState) -> List[Dict[str, Any]]:
        """Retrieve relevant protocols from KB."""
        try:
            # Create query from situation using retrieval.query task
            query_text = f"{state.get('emergency_type', 'emergency')} {state.get('urgency_level', '')} situation"
            query_embedding = self.embedder.embed_query(query_text)
            
            protocols = self.kb.get_relevant_protocols(
                query_embedding=query_embedding,
                situation_type=state.get('emergency_type'),
                top_k=3
            )
            
            return protocols
        except Exception as e:
            logger.error(f"Error retrieving protocols: {e}")
            return []
    
    def _allocate_resources(
        self, 
        state: EmergencyState,
        protocols: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Intelligently allocate emergency resources using Neo4j resource management.
        Prevents over-allocation and tracks actual resource availability.
        """
        emergency_type = state.get("emergency_type", "other")
        urgency = state.get("urgency_level", "medium")
        location = state.get("location", "unknown")
        case_id = state.get("case_id")
        
        resources_allocated = []
        
        # Define resource requirements based on emergency type and urgency
        required_resources = []
        
        if emergency_type == "medical":
            required_resources = [
                {"type": "ambulance", "count": 2 if urgency == "critical" else 1},
                {"type": "police", "count": 1}
            ]
        
        elif emergency_type == "fire":
            required_resources = [
                {"type": "fire_truck", "count": 2 if urgency == "critical" else 1},
                {"type": "ambulance", "count": 1},
                {"type": "police", "count": 1}
            ]
        
        elif emergency_type == "crime":
            required_resources = [
                {"type": "police", "count": 2},
                {"type": "ambulance", "count": 1}
            ]
            # Add SWAT for critical situations
            if urgency == "critical":
                required_resources.append({"type": "swat", "count": 1})
        
        elif emergency_type == "accident":
            required_resources = [
                {"type": "ambulance", "count": 1},
                {"type": "police", "count": 1},
                {"type": "fire_truck", "count": 1}
            ]
        
        elif emergency_type == "terrorism":
            required_resources = [
                {"type": "swat", "count": 1},
                {"type": "bomb_squad", "count": 1},
                {"type": "police", "count": 2},
                {"type": "helicopter", "count": 1}
            ]
        
        else:
            # Default allocation
            required_resources = [
                {"type": "police", "count": 1}
            ]
        
        # Scale up for critical situations
        if urgency == "critical":
            # Add extra ambulance for critical medical situations
            if emergency_type == "medical":
                required_resources[0]["count"] += 1  # Extra ambulance
        
        # Allocate resources from Neo4j with proximity-based selection
        # Try to get location coordinates from state
        caller_lat = state.get("caller_latitude")
        caller_lon = state.get("caller_longitude")
        
        for req in required_resources:
            resource_type = req["type"]
            count_needed = req["count"]
            
            # Debug logging before allocation
            logger.info(
                f"[RESOURCE_ALLOC] Attempting to allocate {count_needed} {resource_type} "
                f"resource(s) for case {case_id}"
            )
            
            # Get available resources of this type
            available = self.kb.neo4j_store.get_available_resources(resource_type=resource_type)
            
            # Debug logging of available resources
            available_ids = [r["resource_id"] for r in available]
            logger.info(
                f"[RESOURCE_ALLOC] Found {len(available)} available {resource_type} resources. "
                f"Sample IDs: {available_ids[:5] if available_ids else 'None'}"
            )
            
            # Determine if we can use proximity-based selection
            use_proximity = (caller_lat is not None and caller_lon is not None and 
                           len(available) > 0)
            
            # If proximity-based selection is not needed or possible, use atomic allocation
            if not use_proximity:
                # Use atomic allocation for better race condition handling
                if case_id and count_needed > 0:
                    allocated_ids = self.kb.neo4j_store.allocate_resources_atomic(
                        resource_type=resource_type,
                        case_id=case_id,
                        count=count_needed
                    )
                    
                    # Create a lookup dictionary for O(1) access (performance optimization)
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
                                "unit_id": resource["unit_id"],
                                "resource_id": resource["resource_id"],
                                "status": "dispatched",
                                "destination": location,
                                "eta": eta,
                                "allocated_at": datetime.now().isoformat()
                            })
                    
                    # Logging is already done in allocate_resources_atomic
                    continue
            
            # Sort by proximity if we have caller coordinates
            if caller_lat and caller_lon and available:
                # Calculate distances and sort
                resources_with_distance = []
                for resource in available:
                    res_lat = resource.get("lat")
                    res_lon = resource.get("lon")
                    
                    if res_lat and res_lon:
                        distance = haversine_distance(caller_lat, caller_lon, res_lat, res_lon)
                        resources_with_distance.append((resource, distance))
                    else:
                        # Resources without coordinates go to the end
                        resources_with_distance.append((resource, float('inf')))
                
                # Sort by distance (closest first)
                resources_with_distance.sort(key=lambda x: x[1])
                available = [r[0] for r in resources_with_distance]
            
            # Allocate up to the required count (per-resource for proximity-based selection)
            allocated_count = 0
            for resource in available[:count_needed]:
                if case_id:
                    # Allocate resource in Neo4j
                    success = self.kb.neo4j_store.allocate_resource(
                        resource_id=resource["resource_id"],
                        case_id=case_id
                    )
                    
                    if success:
                        # Calculate ETA based on distance if coordinates available
                        if caller_lat and caller_lon and resource.get("lat") and resource.get("lon"):
                            distance = haversine_distance(
                                caller_lat, caller_lon,
                                resource["lat"], resource["lon"]
                            )
                            eta = calculate_eta(distance, resource_type)
                        else:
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
                            "unit_id": resource["unit_id"],
                            "resource_id": resource["resource_id"],
                            "status": "dispatched",
                            "destination": location,
                            "eta": eta,
                            "allocated_at": datetime.now().isoformat()
                        })
                        allocated_count += 1
            
            # Log if we couldn't allocate enough resources
            if allocated_count < count_needed:
                logger.warning(
                    f"[RESOURCE_ALLOC] Could only allocate {allocated_count}/{count_needed} "
                    f"{resource_type} resources (limited availability). "
                    f"Total available in system: {len(available)}, "
                    f"case_id: {case_id}"
                )
        
        # Log final resource allocation summary
        if not resources_allocated:
            logger.error(
                f"[RESOURCE_ALLOC] NO RESOURCES ALLOCATED for case {case_id}! "
                f"This is a critical issue. Please check Neo4j resource seeding. "
                f"Emergency type: {emergency_type}, Urgency: {urgency}"
            )
        else:
            logger.info(
                f"[RESOURCE_ALLOC] Successfully allocated {len(resources_allocated)} resources "
                f"for case {case_id}. Types: {[r['type'] for r in resources_allocated]}"
            )
        
        return resources_allocated
    
    def _determine_authorities(self, state: EmergencyState) -> List[str]:
        """Determine which authorities need to be alerted."""
        authorities = ["Dispatch Center"]
        
        urgency = state.get("urgency_level", "medium")
        emergency_type = state.get("emergency_type", "other")
        
        # Alert higher authorities for critical situations
        if urgency == "critical":
            authorities.extend([
                "Police Commissioner",
                "District Commander"
            ])
        
        if urgency in ["critical", "high"]:
            authorities.append("Duty Officer")
        
        # Type-specific authorities
        if emergency_type == "fire":
            authorities.append("Fire Chief")
        
        if emergency_type == "medical":
            authorities.extend([
                "Hospital Emergency Department",
                "Trauma Center"
            ])
        
        if emergency_type == "terrorism":
            authorities.extend([
                "Homeland Security",
                "FBI Liaison",
                "Mayor's Office"
            ])
        
        if emergency_type == "crime" and urgency in ["critical", "high"]:
            authorities.extend([
                "Detective Division",
                "Crime Scene Unit"
            ])
        
        return authorities
    
    def _trigger_notifications(
        self,
        state: EmergencyState,
        resources: List[Dict[str, Any]],
        authorities: List[str]
    ):
        """Simulate triggering notifications to resources and authorities."""
        # Log notification triggers
        for resource in resources:
            logger.info(
                f"DISPATCH: {resource['type'].upper()} {resource['unit_id']} "
                f"to {resource['destination']} - ETA: {resource['eta']}"
            )
        
        for authority in authorities:
            logger.info(f"ALERT: {authority} notified about case {state['case_id']}")
        
        # In production, this would:
        # - Send SMS/notifications to officers
        # - Update dispatch systems
        # - Trigger automated systems
        # - Alert hospitals/fire departments
        pass
