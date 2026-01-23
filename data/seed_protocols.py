"""Script to seed initial protocols into Qdrant KB."""
import sys
sys.path.append('..')

from kb.knowledge_base import KnowledgeBase
from kb.embeddings import get_embedder
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Sample protocols
PROTOCOLS = [
    {
        "protocol_name": "Medical Emergency Response",
        "situation_type": "medical",
        "description": """
MEDICAL EMERGENCY PROTOCOL

1. IMMEDIATE ACTIONS:
   - Dispatch ambulance immediately
   - Send police unit for traffic control and scene security
   - Alert nearest hospital emergency department
   - Provide first aid instructions to caller if trained personnel not on scene

2. INFORMATION TO GATHER:
   - Patient condition (conscious/unconscious, breathing, bleeding)
   - Number of patients
   - Exact location
   - Any hazards present

3. RESOURCE ALLOCATION:
   - 1-2 ambulances (depending on severity and number of patients)
   - 1 police unit for scene control
   - Trauma center alert for critical cases

4. COORDINATION:
   - Notify receiving hospital
   - Clear route for ambulance
   - Prepare for potential media if high-profile
        """,
        "urgency_triggers": ["unconscious", "not breathing", "severe bleeding", "chest pain"]
    },
    {
        "protocol_name": "Fire Emergency Response",
        "situation_type": "fire",
        "description": """
FIRE EMERGENCY PROTOCOL

1. IMMEDIATE ACTIONS:
   - Dispatch fire trucks immediately (minimum 2 units)
   - Dispatch police for traffic and crowd control
   - Alert nearby hospitals for potential burn victims
   - Evacuate surrounding buildings if necessary

2. INFORMATION TO GATHER:
   - Size and location of fire
   - Type of building (residential, commercial, industrial)
   - People trapped inside
   - Hazardous materials present
   - Water access points

3. RESOURCE ALLOCATION:
   - 2-3 fire trucks minimum
   - 2 police units for perimeter control
   - Ambulances on standby
   - Utility companies if needed

4. SPECIAL CONSIDERATIONS:
   - Chemical fires require specialized equipment
   - High-rise fires need aerial equipment
   - Coordinate with building management
        """,
        "urgency_triggers": ["people trapped", "explosion", "chemical fire", "high-rise"]
    },
    {
        "protocol_name": "Crime in Progress Response",
        "situation_type": "crime",
        "description": """
CRIME IN PROGRESS PROTOCOL

1. IMMEDIATE ACTIONS:
   - Dispatch multiple police units immediately
   - Establish perimeter
   - Ensure officer safety
   - Preserve evidence

2. INFORMATION TO GATHER:
   - Type of crime (robbery, assault, burglary, etc.)
   - Number of suspects
   - Weapons involved
   - Suspect descriptions and direction of travel
   - Victim status

3. RESOURCE ALLOCATION:
   - Minimum 2-3 police units
   - K-9 unit if suspect fled
   - Detective on call for serious crimes
   - Ambulance if injuries present

4. SPECIAL UNITS:
   - SWAT for armed suspects or hostage situations
   - Negotiator for hostage situations
   - Crime scene unit for evidence collection

5. PROTOCOLS:
   - Officer safety first
   - Contain and control
   - Coordinate with supervisors
   - Media blackout until resolved
        """,
        "urgency_triggers": ["armed", "hostage", "officer down", "shooting"]
    },
    {
        "protocol_name": "Traffic Accident Response",
        "situation_type": "accident",
        "description": """
TRAFFIC ACCIDENT PROTOCOL

1. IMMEDIATE ACTIONS:
   - Assess injuries and dispatch appropriate medical
   - Dispatch police for traffic control and investigation
   - Clear roadway if blocking traffic
   - Scene safety and fire hazard check

2. INFORMATION TO GATHER:
   - Number of vehicles involved
   - Injuries (severity and number)
   - Location and road closure needs
   - Hazardous materials involved
   - Traffic flow impact

3. RESOURCE ALLOCATION:
   - Police units for scene control and investigation
   - Ambulances based on injury count
   - Fire truck if extraction needed or fuel spill
   - Tow trucks for vehicle removal

4. COORDINATION:
   - Traffic management center
   - Public works for road closures
   - Media for traffic alerts
   - Insurance companies
        """,
        "urgency_triggers": ["multiple injuries", "entrapment", "fuel leak", "highway"]
    },
    {
        "protocol_name": "Terrorism Incident Response",
        "situation_type": "terrorism",
        "description": """
TERRORISM INCIDENT PROTOCOL - CRITICAL

1. IMMEDIATE ACTIONS:
   - Activate emergency command center
   - Dispatch all available units
   - Alert federal agencies (FBI, Homeland Security)
   - Establish wide perimeter
   - Evacuate surrounding area

2. INFORMATION TO GATHER:
   - Nature of threat (bomb, chemical, biological, active shooter)
   - Casualties
   - Area affected
   - Ongoing threat assessment

3. RESOURCE ALLOCATION - MAXIMUM:
   - All available police units
   - SWAT teams
   - Bomb squad
   - Hazmat teams
   - Multiple ambulances
   - Fire department
   - Helicopter support

4. COORDINATION:
   - FBI and Homeland Security immediately
   - Mayor's office
   - Hospital emergency operations
   - Media lockdown until cleared
   - Unified command structure

5. SPECIAL PROTOCOLS:
   - No lone officer response
   - Decontamination procedures
   - Evidence preservation for federal investigation
   - Public information control
   - Mental health support for responders
        """,
        "urgency_triggers": ["explosion", "chemical", "active shooter", "mass casualty"]
    },
]


def seed_protocols():
    """Seed protocols into the knowledge base."""
    try:
        kb = KnowledgeBase()
        embedder = get_embedder()
        
        logger.info("Starting protocol seeding...")
        
        for protocol in PROTOCOLS:
            # Create embedding from protocol description using retrieval.passage task
            full_text = f"{protocol['protocol_name']}: {protocol['description']}"
            embedding = embedder.embed_passage(full_text)
            
            # Store in KB
            point_id = kb.store_protocol(
                protocol_name=protocol['protocol_name'],
                embedding=embedding,
                metadata={
                    "situation_type": protocol['situation_type'],
                    "description": protocol['description'],
                    "urgency_triggers": protocol['urgency_triggers']
                }
            )
            
            logger.info(f"Stored protocol: {protocol['protocol_name']} (ID: {point_id})")
        
        logger.info("Protocol seeding completed successfully!")
        
    except Exception as e:
        logger.error(f"Error seeding protocols: {e}")
        raise


if __name__ == "__main__":
    seed_protocols()
