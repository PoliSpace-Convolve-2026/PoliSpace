"""Enhanced case seeding with full pipeline processing for all cases.

This script seeds cases using the FULL pipeline for ALL cases:
1. Process each case through the complete agent workflow (not just the first one)
2. Wait 1 minute after seeding each case for API rate limiting
3. Seed all types of summaries and actions for each case
4. Use intelligent relationship creation with node merging
5. Use Manhattan locality coordinates from OSM data for realistic locations
"""
import os
import sys
import uuid
import json
import logging
import time
from datetime import datetime, timedelta
import random
from typing import Dict, Any, List

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kb.knowledge_base import KnowledgeBase
from kb.embeddings import JinaEmbedder
from agents.knowledge_graph_agent import KnowledgeGraphAgent
from agents.summary_agent import SummaryAgent
from utils.config import config
from utils.state import Role
from utils.case_state_logger import write_case_state_update

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Wait time in seconds between seeding cases (1 minute = 60 seconds)
# Can be configured via environment variable for faster development iterations
WAIT_TIME_BETWEEN_CASES = int(os.getenv("SEED_WAIT_TIME", "60"))

# Manhattan Bounding Box (Chelsea area)
BBOX = {
    "south": 40.7434743,
    "north": 40.7465625,
    "west": -73.9920497,
    "east": -73.9880697
}

# Manhattan street names from the locality
MANHATTAN_STREETS = [
    "West 29th Street, NoMad",
    "West 27th Street, Chelsea",
    "West 26th Street, Flower District",
    "West 25th Street, Chelsea",
    "6th Avenue, Manhattan",
    "5th Avenue, NoMad",
    "West 28th Street, Chelsea District",
    "Broadway, Manhattan",
]

# POI locations for realistic case settings
MANHATTAN_POIS = [
    "near the bicycle parking on West 27th Street",
    "in front of the coffee shop on 6th Avenue",
    "outside the residential building on West 26th Street",
    "at the intersection of 5th Avenue and West 28th Street",
    "near the flower market in the Flower District",
    "by the commercial building entrance on Broadway",
    "at the park area near NoMad",
    "outside the retail store on West 25th Street",
]

def get_random_manhattan_location() -> Dict[str, Any]:
    """Generate a random location within the Manhattan bounding box."""
    lat = random.uniform(BBOX["south"], BBOX["north"])
    lon = random.uniform(BBOX["west"], BBOX["east"])
    street = random.choice(MANHATTAN_STREETS)
    poi = random.choice(MANHATTAN_POIS)
    return {
        "address": f"{random.randint(100, 400)} {street}",
        "latitude": lat,
        "longitude": lon,
        "description": poi
    }


# Case data with predefined entities and relationships - Updated with Manhattan locations
EFFICIENT_CASE_DATA = [
    {
        "emergency_type": "medical",
        "urgency_level": "critical",
        "location": "156 West 27th Street, Chelsea",
        "description": "Elderly woman collapsed near the bicycle parking, not breathing. Bystander performing CPR.",
        "call_transcript": "Dispatcher: 911, what's your emergency?\nCaller: My grandmother collapsed! She's not breathing!\nDispatcher: Stay calm. Where are you?\nCaller: 156 West 27th Street, Chelsea, near the bicycle parking rack.\nDispatcher: Is anyone performing CPR?\nCaller: Yes, my brother is doing it now.\nDispatcher: Great. Keep going. Ambulance is on the way.",
        "evidence": [
            {"type": "text", "description": "Witness statement: Patient was complaining of chest pain before collapse"},
            {"type": "text", "description": "Medical history: 78-year-old female with history of heart disease"},
            {"type": "call_transcript", "description": "Initial 911 call recording"},
            {"type": "text", "description": "Paramedic report: Patient revived on scene, transported to hospital"}
        ],
        "investigation_updates": [
            {"investigator": "Paramedic Unit 15", "findings": "Patient found in cardiac arrest. CPR in progress by family member. Defibrillator applied with successful rhythm restoration.", "confidence": 0.95},
            {"investigator": "ER Physician", "findings": "Patient diagnosed with acute myocardial infarction. Emergency cardiac catheterization performed. Two stents placed successfully.", "confidence": 0.92}
        ],
        "resources_allocated": [
            {"type": "ambulance", "unit_id": "AMB-15", "status": "arrived", "eta": "2 minutes", "destination": "156 West 27th Street"},
            {"type": "paramedic", "unit_id": "PARA-Team-Alpha", "status": "on_scene", "eta": "arrived", "destination": "156 West 27th Street"}
        ],
        "entities": [
            {"id": "person_mary_johnson", "type": "Person", "name": "Mary Johnson", "age": 78, "role": "victim"},
            {"id": "person_john_johnson", "type": "Person", "name": "John Johnson", "age": 52, "role": "witness"},
            {"id": "person_robert_johnson", "type": "Person", "name": "Robert Johnson", "age": 48, "role": "witness"},
            {"id": "loc_156_w27", "type": "Location", "address": "156 West 27th Street, Chelsea", "latitude": 40.7456, "longitude": -73.9912},
            {"id": "event_cardiac_arrest", "type": "Event", "name": "Cardiac Arrest", "severity": "critical"}
        ],
        "relationships": [
            {"from": "person_mary_johnson", "to": "event_cardiac_arrest", "type": "VICTIM_OF"},
            {"from": "person_mary_johnson", "to": "loc_156_w27", "type": "LOCATED_AT"},
            {"from": "person_john_johnson", "to": "event_cardiac_arrest", "type": "WITNESSED"},
            {"from": "person_robert_johnson", "to": "person_mary_johnson", "type": "RESCUED"},
            {"from": "event_cardiac_arrest", "to": "loc_156_w27", "type": "OCCURRED_AT"}
        ]
    },
    {
        "emergency_type": "fire",
        "urgency_level": "critical",
        "location": "220 West 26th Street, Flower District",
        "description": "Building fire near the flower market, occupants trapped on upper floors. Smoke visible from street.",
        "call_transcript": "Dispatcher: 911, what's your emergency?\nCaller: Fire! The building near the flower market is on fire!\nDispatcher: Where exactly?\nCaller: 220 West 26th Street! I can see people at the windows!\nDispatcher: Are they able to get out?\nCaller: No! They're trapped upstairs! There's too much smoke!",
        "evidence": [
            {"type": "text", "description": "Fire investigation: Fire started in storage area, electrical fault suspected"},
            {"type": "text", "description": "Witness: Smoke alarms were heard before fire was visible"},
            {"type": "call_transcript", "description": "Emergency call reporting fire"},
            {"type": "text", "description": "Fire chief report: All occupants rescued, building 60% damaged"}
        ],
        "investigation_updates": [
            {"investigator": "Fire Chief Martinez", "findings": "Fire originated from electrical panel in storage area. Faulty wiring detected. Building evacuated successfully with no casualties.", "confidence": 0.88},
            {"investigator": "Fire Inspector", "findings": "Structural assessment shows 60% building damage. Roof partially collapsed. Building unsafe for occupancy until repairs completed.", "confidence": 0.91}
        ],
        "resources_allocated": [
            {"type": "fire_truck", "unit_id": "ENGINE-7", "status": "on_scene", "eta": "arrived", "destination": "220 West 26th Street"},
            {"type": "fire_truck", "unit_id": "LADDER-3", "status": "on_scene", "eta": "arrived", "destination": "220 West 26th Street"},
            {"type": "ambulance", "unit_id": "AMB-22", "status": "standby", "eta": "arrived", "destination": "220 West 26th Street"}
        ],
        "entities": [
            {"id": "loc_220_w26", "type": "Location", "address": "220 West 26th Street, Flower District", "latitude": 40.7462, "longitude": -73.9910},
            {"id": "event_building_fire", "type": "Event", "name": "Building Fire", "severity": "critical"},
            {"id": "person_trapped_occupants", "type": "Person", "name": "Building Occupants", "role": "victim"},
            {"id": "person_witness_neighbor", "type": "Person", "name": "Witness Neighbor", "role": "caller"}
        ],
        "relationships": [
            {"from": "event_building_fire", "to": "loc_220_w26", "type": "OCCURRED_AT"},
            {"from": "person_trapped_occupants", "to": "event_building_fire", "type": "VICTIM_OF"},
            {"from": "person_witness_neighbor", "to": "event_building_fire", "type": "REPORTED"}
        ]
    },
    {
        "emergency_type": "crime",
        "urgency_level": "critical",
        "location": "310 5th Avenue, NoMad",
        "description": "Armed robbery in progress at retail store near NoMad. Suspect has gun.",
        "call_transcript": "Dispatcher: 911, what's your emergency?\nCaller: (whispering) There's a robbery at the store on 5th Avenue!\nDispatcher: Are you safe?\nCaller: I'm hiding. He has a gun. He's at the counter now.\nDispatcher: Stay where you are. Officers are on the way.\nCaller: Okay... he's taking money... oh god...",
        "evidence": [
            {"type": "text", "description": "Security camera footage: Suspect, male, 5'10\", wearing black hoodie and mask"},
            {"type": "text", "description": "Store clerk statement: Suspect demanded money, threatened with handgun"},
            {"type": "call_transcript", "description": "911 call from customer hiding in store"},
            {"type": "text", "description": "Evidence: Shell casing found, weapon discharged during robbery"}
        ],
        "investigation_updates": [
            {"investigator": "Detective Sarah Chen", "findings": "Security footage shows suspect entered at 14:32. Armed with handgun. Discharged weapon during robbery, no injuries. Fled on foot towards 6th Avenue.", "confidence": 0.87},
            {"investigator": "Forensics Team", "findings": "Shell casing recovered - 9mm caliber. Fingerprints found on counter. Running ballistics and print analysis.", "confidence": 0.82}
        ],
        "resources_allocated": [
            {"type": "police", "unit_id": "UNIT-412", "status": "on_scene", "eta": "arrived", "destination": "310 5th Avenue"},
            {"type": "police", "unit_id": "UNIT-418", "status": "searching", "eta": "10 minutes", "destination": "6th Avenue perimeter"},
            {"type": "detective", "unit_id": "DET-Chen", "status": "investigating", "eta": "arrived", "destination": "310 5th Avenue"}
        ],
        "entities": [
            {"id": "person_suspect_5th", "type": "Person", "name": "Unknown Suspect", "height": "5'10\"", "clothing": "black hoodie and mask", "role": "suspect"},
            {"id": "person_clerk_5th", "type": "Person", "name": "Store Clerk", "role": "victim"},
            {"id": "person_customer_5th", "type": "Person", "name": "Customer Witness", "role": "witness"},
            {"id": "loc_310_5th", "type": "Location", "address": "310 5th Avenue, NoMad", "latitude": 40.7447, "longitude": -73.9883},
            {"id": "obj_handgun_robbery", "type": "Object", "name": "Handgun", "object_type": "weapon"},
            {"id": "event_robbery_5th", "type": "Event", "name": "Armed Robbery", "severity": "critical"}
        ],
        "relationships": [
            {"from": "person_suspect_5th", "to": "event_robbery_5th", "type": "PERPETRATED"},
            {"from": "obj_handgun_robbery", "to": "person_suspect_5th", "type": "POSSESSED_BY"},
            {"from": "person_clerk_5th", "to": "event_robbery_5th", "type": "VICTIM_OF"},
            {"from": "person_customer_5th", "to": "event_robbery_5th", "type": "WITNESSED"},
            {"from": "event_robbery_5th", "to": "loc_310_5th", "type": "OCCURRED_AT"}
        ]
    },
    {
        "emergency_type": "accident",
        "urgency_level": "high",
        "location": "6th Avenue and West 28th Street, Chelsea",
        "description": "Multi-vehicle collision at intersection, multiple injuries reported.",
        "call_transcript": "Dispatcher: 911, what's your emergency?\nCaller: There's been a bad accident at 6th Avenue and West 28th!\nDispatcher: How many vehicles?\nCaller: Three cars! People are hurt!\nDispatcher: Are the vehicles blocking traffic?\nCaller: Yes! It's blocking the intersection. Someone needs an ambulance.",
        "evidence": [
            {"type": "text", "description": "Police report: Three vehicles involved, signal malfunction suspected"},
            {"type": "text", "description": "Witness: First car ran red light, others couldn't stop in time"},
            {"type": "call_transcript", "description": "Multiple 911 calls from accident scene"},
            {"type": "text", "description": "Hospital report: 4 injured, 1 critical, 3 stable"}
        ],
        "investigation_updates": [
            {"investigator": "Traffic Officer Williams", "findings": "Three-vehicle collision at intersection. Signal malfunction confirmed. Vehicle-1 proceeded on green, but signal showed green for both directions.", "confidence": 0.90},
            {"investigator": "Accident Reconstruction Unit", "findings": "Impact patterns indicate Vehicle-1 speed approximately 35mph. Vehicles 2 and 3 unable to avoid collision. 4 casualties transported to hospital.", "confidence": 0.85}
        ],
        "resources_allocated": [
            {"type": "ambulance", "unit_id": "AMB-8", "status": "transporting", "eta": "5 minutes to hospital", "destination": "Manhattan General Hospital"},
            {"type": "ambulance", "unit_id": "AMB-11", "status": "transporting", "eta": "7 minutes to hospital", "destination": "Manhattan General Hospital"},
            {"type": "police", "unit_id": "TRAFFIC-5", "status": "on_scene", "eta": "arrived", "destination": "6th Ave & W 28th St"},
            {"type": "tow_truck", "unit_id": "TOW-3", "status": "en_route", "eta": "8 minutes", "destination": "6th Ave & W 28th St"}
        ],
        "entities": [
            {"id": "loc_6th_w28", "type": "Location", "address": "6th Avenue and West 28th Street, Chelsea", "latitude": 40.7458, "longitude": -73.9908},
            {"id": "event_collision_6th", "type": "Event", "name": "Multi-Vehicle Collision", "severity": "high", "vehicle_count": 3},
            {"id": "outcome_injuries", "type": "Outcome", "name": "Multiple Injuries", "outcome_type": "injury", "severity": "high"}
        ],
        "relationships": [
            {"from": "event_collision_6th", "to": "loc_6th_w28", "type": "OCCURRED_AT"},
            {"from": "event_collision_6th", "to": "outcome_injuries", "type": "RESULTED_IN"}
        ]
    },
    {
        "emergency_type": "medical",
        "urgency_level": "high",
        "location": "Madison Square Park, NoMad",
        "description": "Jogger collapsed near the park, possible heart attack.",
        "call_transcript": "Dispatcher: 911, what's your emergency?\nCaller: A man collapsed while jogging! He's clutching his chest!\nDispatcher: Where are you exactly?\nCaller: Madison Square Park, near the entrance on 5th Avenue.\nDispatcher: Is he conscious?\nCaller: No! He's not responding!",
        "evidence": [
            {"type": "text", "description": "Witness: Male, approximately 45 years old, was jogging before collapse"},
            {"type": "text", "description": "Paramedic notes: Cardiac arrest, defibrillator used"},
            {"type": "call_transcript", "description": "Emergency call from bystander"},
            {"type": "text", "description": "Follow-up: Patient survived, underwent emergency surgery"}
        ],
        "investigation_updates": [
            {"investigator": "Paramedic Unit 9", "findings": "45-year-old male found unconscious in Madison Square Park. Cardiac arrest confirmed. Defibrillation successful after 2 attempts. Patient regained pulse.", "confidence": 0.93},
            {"investigator": "Cardiologist Dr. Patel", "findings": "Patient underwent emergency angioplasty. 90% blockage in left anterior descending artery. Procedure successful. Patient in stable condition.", "confidence": 0.94}
        ],
        "resources_allocated": [
            {"type": "ambulance", "unit_id": "AMB-9", "status": "completed", "eta": "transported to hospital", "destination": "Manhattan General Hospital"},
            {"type": "paramedic", "unit_id": "PARA-Team-Beta", "status": "completed", "eta": "cleared", "destination": "Madison Square Park"}
        ],
        "entities": [
            {"id": "person_jogger_madison", "type": "Person", "name": "Unknown Male Jogger", "age": 45, "role": "victim"},
            {"id": "loc_madison_park", "type": "Location", "address": "Madison Square Park, NoMad", "latitude": 40.7440, "longitude": -73.9885},
            {"id": "event_cardiac_madison", "type": "Event", "name": "Cardiac Arrest", "severity": "high"}
        ],
        "relationships": [
            {"from": "person_jogger_madison", "to": "event_cardiac_madison", "type": "VICTIM_OF"},
            {"from": "event_cardiac_madison", "to": "loc_madison_park", "type": "OCCURRED_AT"}
        ]
    },
    {
        "emergency_type": "crime",
        "urgency_level": "high",
        "location": "West 25th Street, Chelsea",
        "description": "Assault reported on the street, victim bleeding from head wound.",
        "call_transcript": "Dispatcher: 911, what's your emergency?\nCaller: Someone's been attacked on West 25th Street!\nDispatcher: Is the attacker still there?\nCaller: No, they ran towards 6th Avenue. The victim is bleeding badly.\nDispatcher: We're sending help right away.",
        "evidence": [
            {"type": "text", "description": "Victim statement: Attacked from behind while walking, didn't see attacker clearly"},
            {"type": "text", "description": "Police found broken glass bottle near scene"},
            {"type": "call_transcript", "description": "Witness called 911 immediately after attack"},
            {"type": "text", "description": "Medical exam: Victim required 12 stitches, mild concussion"}
        ],
        "investigation_updates": [
            {"investigator": "Officer Rodriguez", "findings": "Victim attacked from behind on West 25th Street. Blunt force trauma to head. Broken bottle found at scene - possible weapon. Suspect fled towards 6th Avenue.", "confidence": 0.79},
            {"investigator": "ER Nurse Thompson", "findings": "Patient treated for laceration requiring 12 stitches. Mild concussion diagnosed. Patient stable and released after 4 hours observation.", "confidence": 0.92}
        ],
        "resources_allocated": [
            {"type": "police", "unit_id": "UNIT-305", "status": "on_scene", "eta": "arrived", "destination": "West 25th Street"},
            {"type": "ambulance", "unit_id": "AMB-17", "status": "completed", "eta": "transported", "destination": "ER - Manhattan General"}
        ],
        "entities": [
            {"id": "person_victim_w25", "type": "Person", "name": "Assault Victim", "role": "victim"},
            {"id": "person_attacker_w25", "type": "Person", "name": "Unknown Attacker", "role": "suspect"},
            {"id": "loc_w25_chelsea", "type": "Location", "address": "West 25th Street, Chelsea", "latitude": 40.7450, "longitude": -73.9915},
            {"id": "obj_bottle_weapon", "type": "Object", "name": "Broken Bottle", "object_type": "weapon"},
            {"id": "event_assault_w25", "type": "Event", "name": "Street Assault", "severity": "high"}
        ],
        "relationships": [
            {"from": "person_attacker_w25", "to": "event_assault_w25", "type": "PERPETRATED"},
            {"from": "person_victim_w25", "to": "event_assault_w25", "type": "VICTIM_OF"},
            {"from": "obj_bottle_weapon", "to": "event_assault_w25", "type": "USED_IN"},
            {"from": "event_assault_w25", "to": "loc_w25_chelsea", "type": "OCCURRED_AT"}
        ]
    },
    {
        "emergency_type": "fire",
        "urgency_level": "medium",
        "location": "Broadway and West 29th Street, NoMad",
        "description": "Small fire in commercial building, sprinkler system activated. Minor damage.",
        "call_transcript": "Dispatcher: 911, what's your emergency?\nCaller: We have a fire in the building on Broadway.\nDispatcher: Is everyone out?\nCaller: Yes, everyone evacuated. The sprinklers are on.\nDispatcher: Good. What's burning?\nCaller: Looks like some storage materials caught fire.",
        "evidence": [
            {"type": "text", "description": "Fire report: Small fire, contained by sprinkler system"},
            {"type": "text", "description": "Investigation: Electrical short found near ignition point"},
            {"type": "call_transcript", "description": "Building manager's call to 911"},
            {"type": "text", "description": "Damage assessment: Minor damage, building safe for re-entry"}
        ],
        "investigation_updates": [
            {"investigator": "Fire Inspector Lee", "findings": "Small fire in commercial building storage area. Sprinkler system activated and contained fire. Electrical short circuit identified as cause. Minor smoke and water damage.", "confidence": 0.86},
            {"investigator": "Building Safety Officer", "findings": "Structural integrity intact. Smoke cleared. Water damage limited to storage area. Building declared safe for re-entry after electrical repairs.", "confidence": 0.89}
        ],
        "resources_allocated": [
            {"type": "fire_truck", "unit_id": "ENGINE-2", "status": "completed", "eta": "cleared", "destination": "Broadway & W 29th St"},
            {"type": "fire_inspector", "unit_id": "INSP-Lee", "status": "completed", "eta": "cleared", "destination": "Broadway & W 29th St"}
        ],
        "entities": [
            {"id": "loc_broadway_w29", "type": "Location", "address": "Broadway and West 29th Street, NoMad", "latitude": 40.7463, "longitude": -73.9890},
            {"id": "event_building_fire_bway", "type": "Event", "name": "Commercial Building Fire", "severity": "medium"},
            {"id": "outcome_minor_damage", "type": "Outcome", "name": "Minor Property Damage", "outcome_type": "damage", "severity": "low"}
        ],
        "relationships": [
            {"from": "event_building_fire_bway", "to": "loc_broadway_w29", "type": "OCCURRED_AT"},
            {"from": "event_building_fire_bway", "to": "outcome_minor_damage", "type": "RESULTED_IN"}
        ]
    }
]


# Enhanced LLM prompt for intelligent relationship creation and node merging
GRAPH_EXTRACTION_PROMPT_ENHANCEMENT = """
IMPORTANT INSTRUCTIONS FOR KNOWLEDGE GRAPH EXTRACTION:

1. NODE MERGING: Before creating a new entity, check if a similar entity already exists.
   - Merge people with similar roles (e.g., "witness 1" and "witness" should be the same)
   - Merge locations that refer to the same place
   - Use consistent naming conventions

2. RELATIONSHIP CREATION: Create meaningful relationships that:
   - Use ONLY the allowed relationship types from the system prompt
   - Avoid duplicate relationships between the same entities
   - Create transitive relationships where appropriate
   - Link all entities to the main event and location

3. AVOID DUPLICATION:
   - Do not create multiple nodes for the same entity
   - Do not create redundant relationships
   - Consolidate similar information into single nodes

4. LOCATION HANDLING:
   - Use exact addresses when available
   - Include latitude/longitude if provided
   - Link all events to their locations using OCCURRED_AT
"""


def seed_case_through_full_pipeline(
    kb: KnowledgeBase,
    embedder: JinaEmbedder,
    graph_agent: KnowledgeGraphAgent,
    summary_agent: SummaryAgent,
    case_data: Dict[str, Any],
    case_number: int,
    total_cases: int
) -> str:
    """
    Seed a case through the FULL pipeline including:
    - Knowledge graph extraction with LLM
    - All types of summaries generation
    - Evidence processing
    - Actions and alerts
    
    Args:
        kb: KnowledgeBase instance
        embedder: JinaEmbedder instance
        graph_agent: KnowledgeGraphAgent instance
        summary_agent: SummaryAgent instance
        case_data: Case data dictionary
        case_number: Current case number (for logging)
        total_cases: Total number of cases (for logging)
    
    Returns:
        case_id: The generated case ID
    """
    logger.info("=" * 60)
    logger.info(f"Seeding case {case_number}/{total_cases} through FULL PIPELINE")
    logger.info(f"Type: {case_data['emergency_type']} | Location: {case_data['location']}")
    logger.info("=" * 60)
    
    case_id = str(uuid.uuid4())
    created_at = (datetime.now() - timedelta(days=random.randint(1, 365))).isoformat()
    
    # Create case in Neo4j
    kb.neo4j_store.create_case_node(case_id, {
        "emergency_type": case_data["emergency_type"],
        "urgency_level": case_data["urgency_level"],
        "location": case_data["location"],
        "description": case_data["description"],
        "created_at": created_at
    })
    
    # Store case in Qdrant with embedding
    case_description = f"{case_data['description']}\n{case_data['call_transcript']}"
    case_embedding = embedder.embed_text(case_description, task="retrieval.passage")
    
    kb.store_case(
        case_id=case_id,
        embedding=case_embedding,
        metadata={
            "case_id": case_id,
            "emergency_type": case_data["emergency_type"],
            "urgency_level": case_data["urgency_level"],
            "location": case_data["location"],
            "description": case_description,
            "created_at": (datetime.now() - timedelta(days=random.randint(1, 365))).isoformat()
        }
    )
    
    logger.info(f"✓ Stored case {case_id} in Qdrant and Neo4j")
    
    # Extract entities from case description using LLM
    graph_agent.extract_and_store_case_summary(
        case_id,
        case_description,
        {
            "emergency_type": case_data["emergency_type"],
            "location": case_data["location"]
        }
    )
    
    # Store evidence using LLM extraction
    for j, evidence in enumerate(case_data["evidence"], 1):
        try:
            # Create embedding for evidence
            evidence_embedding = embedder.embed_text(
                evidence["description"],
                task="retrieval.passage"
            )
            
            # Store evidence in Qdrant and Neo4j
            evidence_metadata = {
                "description": evidence["description"],
                "timestamp": (datetime.now() - timedelta(days=random.randint(1, 30))).isoformat(),
                "source": "seeded_data"
            }
            
            # CRITICAL: Capture the returned evidence_id from store_evidence()
            # This is the actual ID stored in Neo4j (may be deduplicated or new UUID)
            evidence_id = kb.store_evidence(
                case_id=case_id,
                embedding=evidence_embedding,
                evidence_type=evidence["type"],
                metadata=evidence_metadata,
                file_data=evidence["description"].encode("utf-8")
            )
            
            logger.info(f"  ✓ Stored evidence {j}/{len(case_data['evidence'])}: {evidence['type']}")
            
            # Extract entities and relationships from evidence using LLM
            graph_agent.process_evidence(
                case_id=case_id,
                evidence_id=evidence_id,
                evidence_type=evidence["type"],
                evidence_content=evidence["description"],
                metadata=evidence_metadata
            )
            
        except Exception as e:
            logger.error(f"  Error storing evidence {j}: {e}")
    
    # Generate all types of summaries using the summary agent
    logger.info("Generating role-based summaries...")
    try:
        # Create investigation updates with timestamps
        investigation_updates = []
        for idx, update_data in enumerate(case_data.get("investigation_updates", [])):
            investigation_updates.append({
                "investigator": update_data["investigator"],
                "findings": update_data["findings"],
                "confidence": update_data.get("confidence", 0.85),
                "timestamp": (datetime.now() - timedelta(hours=random.randint(1, 48))).isoformat()
            })
        
        # Create resources with timestamps
        resources_allocated = []
        for idx, resource_data in enumerate(case_data.get("resources_allocated", [])):
            resources_allocated.append({
                "type": resource_data["type"],
                "unit_id": resource_data["unit_id"],
                "status": resource_data["status"],
                "eta": resource_data["eta"],
                "destination": resource_data["destination"],
                "allocated_at": (datetime.now() - timedelta(minutes=random.randint(5, 120))).isoformat()
            })
        
        # Create a state-like dictionary for summary generation
        state = {
            "case_id": case_id,
            "emergency_type": case_data["emergency_type"],
            "urgency_level": case_data["urgency_level"],
            "location": case_data["location"],
            "call_transcript": case_data["call_transcript"],
            "messages": [
                {"role": "user", "content": case_data["call_transcript"]}
            ],
            "evidence_collected": [
                {"type": ev["type"], "description": ev["description"]}
                for ev in case_data["evidence"]
            ],
            "resources_allocated": resources_allocated,
            "authorities_alerted": [],
            "actions_taken": [
                {
                    "agent": "KnowledgeGraphAgent",
                    "action": "Extracted entities and relationships from evidence",
                    "timestamp": datetime.now().isoformat()
                }
            ],
            "investigation_updates": investigation_updates,
            "alerts": []
        }
        
        # Generate summaries for all roles
        summaries = summary_agent.process(state)
        logger.info(f"  ✓ Generated summaries for roles: {list(summaries.get('summaries', {}).keys())}")
        logger.info(f"  ✓ Added {len(investigation_updates)} investigation updates")
        logger.info(f"  ✓ Added {len(resources_allocated)} resource allocations")
        
        # Store investigation updates in Qdrant
        for update in investigation_updates:
            try:
                # Create embedding for investigation findings
                update_text = f"{update['investigator']}: {update['findings']}"
                update_embedding = embedder.embed_text(update_text, task="retrieval.passage")
                
                # Store in Qdrant
                kb.store_investigation_update(
                    case_id=case_id,
                    investigator_id=update['investigator'],
                    embedding=update_embedding,
                    metadata={
                        "investigator": update['investigator'],
                        "findings": update['findings'],
                        "confidence": update['confidence'],
                        "timestamp": update['timestamp']
                    }
                )
                logger.info(f"  ✓ Stored investigation update from {update['investigator']}")
            except Exception as e:
                logger.error(f"  Error storing investigation update: {e}")
        
        # Save complete state to file for frontend access
        try:
            # Write summaries
            write_case_state_update(case_id, "summaries", {"summaries": summaries.get("summaries", {})}, merge=True)
            
            # Write investigation updates
            write_case_state_update(case_id, "investigation_updates", {"investigation_updates": investigation_updates}, merge=True)
            
            # Write resources
            write_case_state_update(case_id, "resources_allocated", {"resources_allocated": resources_allocated}, merge=True)
            
            logger.info(f"  ✓ Saved complete state to file for case {case_id[:8]}...")
        except Exception as e:
            logger.error(f"  Error saving state to file: {e}")
        
    except Exception as e:
        logger.error(f"  Error generating summaries: {e}")
    
    # Also create predefined entities for comprehensive graph
    logger.info("Creating predefined entities and relationships...")
    for entity in case_data.get("entities", []):
        try:
            entity_copy = entity.copy()
            entity_id = entity_copy.pop("id")
            entity_type = entity_copy.pop("type")
            entity_name = entity_copy.pop("name", "Unknown")
            kb.neo4j_store.create_entity(entity_id, entity_type, entity_name, entity_copy)
        except Exception as e:
            logger.warning(f"  Could not create entity {entity.get('id')}: {e}")
    
    # Create predefined relationships
    for rel in case_data.get("relationships", []):
        try:
            kb.neo4j_store.create_relationship(
                from_entity_id=rel["from"],
                to_entity_id=rel["to"],
                relationship_type=rel["type"],
                metadata={}
            )
        except Exception as e:
            logger.warning(f"  Could not create relationship: {e}")
    
    logger.info(f"✓ Case {case_id[:8]}... seeded through FULL PIPELINE")
    logger.info("=" * 60)
    
    return case_id


def seed_case_efficient(kb: KnowledgeBase, embedder: JinaEmbedder, case_data: Dict[str, Any]) -> str:
    """
    Efficiently seed a case with predefined Neo4j entities and relationships.
    No LLM calls for entity extraction - all defined upfront.
    """
    case_id = str(uuid.uuid4())
    
    # Create case in Neo4j
    kb.neo4j_store.create_case_node(case_id, {
        "emergency_type": case_data["emergency_type"],
        "urgency_level": case_data["urgency_level"],
        "location": case_data["location"],
        "description": case_data["description"],
        "created_at": (datetime.now() - timedelta(days=random.randint(1, 365))).isoformat()
    })
    
    # Store case in Qdrant with embedding
    case_description = f"{case_data['description']}\n{case_data['call_transcript']}"
    case_embedding = embedder.embed_text(case_description, task="retrieval.passage")
    
    kb.store_case(
        case_id=case_id,
        embedding=case_embedding,
        metadata={
            "case_id": case_id,
            "emergency_type": case_data["emergency_type"],
            "urgency_level": case_data["urgency_level"],
            "location": case_data["location"],
            "description": case_description,
            "created_at": (datetime.now() - timedelta(days=random.randint(1, 365))).isoformat()
        }
    )
    
    # Create predefined entities in Neo4j
    for entity in case_data.get("entities", []):
        entity_id = entity.pop("id")
        entity_type = entity.pop("type")
        entity_name = entity.pop("name", "Unknown")
        kb.neo4j_store.create_entity(entity_id, entity_type, entity_name, entity)
    
    # Create predefined relationships in Neo4j
    for rel in case_data.get("relationships", []):
        kb.neo4j_store.create_relationship(
            from_entity_id=rel["from"],
            to_entity_id=rel["to"],
            relationship_type=rel["type"],
            metadata={}
        )
    
    # Store evidence
    for j, evidence in enumerate(case_data["evidence"], 1):
        try:
            # Create embedding for evidence
            evidence_embedding = embedder.embed_text(
                evidence["description"],
                task="retrieval.passage"
            )
            
            # Store evidence in Qdrant and Neo4j
            evidence_metadata = {
                "description": evidence["description"],
                "timestamp": (datetime.now() - timedelta(days=random.randint(1, 30))).isoformat(),
                "source": "seeded_data_efficient"
            }
            
            kb.store_evidence(
                case_id=case_id,
                embedding=evidence_embedding,
                evidence_type=evidence["type"],
                metadata=evidence_metadata,
                file_data=evidence["description"].encode("utf-8")
            )
            
        except Exception as e:
            logger.error(f"  Error storing evidence {j}: {e}")
    
    return case_id


def seed_cases_efficient():
    """
    Seed cases using FULL PIPELINE for ALL cases.
    
    Enhanced version that:
    - Uses full pipeline with LLM extraction for ALL cases
    - Adds 1-minute waiting period between cases for API rate limiting
    - Generates all types of summaries for each case
    - Uses Manhattan locality coordinates from OSM data
    """
    logger.info("=" * 60)
    logger.info("PoliSpace ENHANCED Case Seeding Script")
    logger.info("=" * 60)
    logger.info(f"Will seed {len(EFFICIENT_CASE_DATA)} cases through FULL PIPELINE")
    logger.info(f"Wait time between cases: {WAIT_TIME_BETWEEN_CASES} seconds")
    logger.info("=" * 60)
    
    # Initialize components
    kb = KnowledgeBase()
    embedder = JinaEmbedder()
    graph_agent = KnowledgeGraphAgent(kb.neo4j_store)
    summary_agent = SummaryAgent(kb)
    
    logger.info("Initialized knowledge base, embedder, graph agent, and summary agent")
    
    seeded_cases = []
    total_cases = len(EFFICIENT_CASE_DATA)
    
    # Seed ALL cases through full pipeline
    for i, case_data in enumerate(EFFICIENT_CASE_DATA, 1):
        try:
            logger.info(f"\n{'='*60}")
            logger.info(f"Processing case {i}/{total_cases}")
            logger.info(f"Type: {case_data['emergency_type']} | Urgency: {case_data['urgency_level']}")
            logger.info(f"Location: {case_data['location']}")
            logger.info("=" * 60)
            
            # Seed case through full pipeline with summary generation
            case_id = seed_case_through_full_pipeline(
                kb=kb,
                embedder=embedder,
                graph_agent=graph_agent,
                summary_agent=summary_agent,
                case_data=case_data,
                case_number=i,
                total_cases=total_cases
            )
            
            seeded_cases.append({
                "case_id": case_id,
                "type": case_data["emergency_type"],
                "location": case_data["location"],
                "method": "FULL_PIPELINE"
            })
            
            logger.info(f"✓ Completed case {i}/{total_cases}: {case_id[:8]}...")
            
            # Wait 1 minute before seeding next case (except for last case)
            if i < total_cases:
                logger.info(f"\n⏳ Waiting {WAIT_TIME_BETWEEN_CASES} seconds before next case...")
                time.sleep(WAIT_TIME_BETWEEN_CASES)
            
        except Exception as e:
            logger.error(f"Error seeding case {i}: {e}")
            continue
    
    logger.info(f"\n{'='*60}")
    logger.info(f"ENHANCED Seeding complete! Successfully seeded {len(seeded_cases)} cases")
    logger.info(f"All cases processed through FULL PIPELINE")
    logger.info(f"{'='*60}\n")
    
    # Display summary
    for i, case in enumerate(seeded_cases, 1):
        logger.info(f"{i}. {case['type'].upper()}: {case['location']} (ID: {case['case_id'][:8]}...) [{case['method']}]")
    
    return seeded_cases


if __name__ == "__main__":
    logger.info("=" * 60)
    logger.info("Starting ENHANCED Case Seeding (Full Pipeline for All Cases)")
    logger.info("=" * 60)
    
    # Check if Neo4j is available
    try:
        from kb.neo4j_store import Neo4jStore
        test_neo4j = Neo4jStore()
        if not test_neo4j.driver:
            logger.warning("\n⚠️  Neo4j is not available. Knowledge graph features will be limited.")
            logger.warning("Please ensure Neo4j is running and configured in .env\n")
    except Exception as e:
        logger.warning(f"\n⚠️  Neo4j connection test failed: {e}\n")
    
    # Run seeding
    seeded_cases = seed_cases_efficient()
    
    logger.info("\n✅ Enhanced seeding complete!")
    logger.info("All cases processed through full pipeline with summaries.")
    logger.info("You can now run the UI to view the seeded cases.")
