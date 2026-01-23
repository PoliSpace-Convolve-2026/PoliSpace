"""Seed initial resources into Neo4j and Qdrant with geographic coordinates."""
import os
import sys
import uuid
import logging
import random
from typing import Dict, Any, List
from qdrant_client.models import PointStruct

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kb.neo4j_store import Neo4jStore
from kb.knowledge_base import KnowledgeBase
from kb.embeddings import JinaEmbedder
from utils.config import config as app_config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Bounding box from OSM data (Chelsea, Manhattan area)
BBOX = {
    "south": 40.7434743,
    "north": 40.7465625,
    "west": -73.9920497,
    "east": -73.9880697
}

def random_coordinate():
    """Generate random coordinates within the bounding box."""
    lat = random.uniform(BBOX["south"], BBOX["north"])
    lon = random.uniform(BBOX["west"], BBOX["east"])
    return lat, lon

# Resource templates for different types with random coordinates
RESOURCES = [
    # Police Units (5)
    {"type": "police", "unit_id": "PD-001", "location": "Downtown Precinct", "capacity": 2},
    {"type": "police", "unit_id": "PD-002", "location": "Downtown Precinct", "capacity": 2},
    {"type": "police", "unit_id": "PD-003", "location": "East Side Precinct", "capacity": 2},
    {"type": "police", "unit_id": "PD-004", "location": "West Side Precinct", "capacity": 2},
    {"type": "police", "unit_id": "PD-005", "location": "North District", "capacity": 2},
    
    # Ambulances (4)
    {"type": "ambulance", "unit_id": "AMB-001", "location": "Central Hospital", "capacity": 2},
    {"type": "ambulance", "unit_id": "AMB-002", "location": "Central Hospital", "capacity": 2},
    {"type": "ambulance", "unit_id": "AMB-003", "location": "Metro Hospital", "capacity": 2},
    {"type": "ambulance", "unit_id": "AMB-004", "location": "East Side Clinic", "capacity": 2},
    
    # Fire Trucks (4)
    {"type": "fire_truck", "unit_id": "FD-001", "location": "Fire Station 1", "capacity": 6},
    {"type": "fire_truck", "unit_id": "FD-002", "location": "Fire Station 1", "capacity": 6},
    {"type": "fire_truck", "unit_id": "FD-003", "location": "Fire Station 2", "capacity": 6},
    {"type": "fire_truck", "unit_id": "FD-004", "location": "Fire Station 3", "capacity": 6},
    
    # SWAT Teams (2)
    {"type": "swat", "unit_id": "SWAT-001", "location": "Police Headquarters", "capacity": 8},
    {"type": "swat", "unit_id": "SWAT-002", "location": "Police Headquarters", "capacity": 8},
    
    # Bomb Squad (1)
    {"type": "bomb_squad", "unit_id": "BOMB-001", "location": "Police Headquarters", "capacity": 4},
    
    # K9 Units (2)
    {"type": "k9_unit", "unit_id": "K9-001", "location": "Downtown Precinct", "capacity": 2},
    {"type": "k9_unit", "unit_id": "K9-002", "location": "East Side Precinct", "capacity": 2},
    
    # Helicopters (2)
    {"type": "helicopter", "unit_id": "AIR-001", "location": "Police Helipad", "capacity": 4},
    {"type": "helicopter", "unit_id": "AIR-002", "location": "Hospital Helipad", "capacity": 4},
]


def seed_resources():
    """Seed resources into Neo4j and Qdrant with geographic coordinates and embeddings."""
    logger.info("="*60)
    logger.info("PoliSpace Resource Seeding Script")
    logger.info("="*60)
    
    try:
        neo4j_store = Neo4jStore()
        kb = KnowledgeBase()
        embedder = JinaEmbedder()
        
        if not neo4j_store.driver:
            logger.error("Neo4j is not available. Cannot seed resources.")
            return
        
        logger.info(f"Seeding {len(RESOURCES)} resources into Neo4j and Qdrant...")
        logger.info(f"Using bounding box: {BBOX}")
        
        seeded_count = 0
        for resource in RESOURCES:
            try:
                # Use UUID string for Qdrant-compatible point ID
                resource_id = str(uuid.uuid4())
                
                # Generate random coordinates within bounding box
                lat, lon = random_coordinate()
                
                metadata = {
                    "status": "available",
                    "location": resource["location"],
                    "unit_id": resource["unit_id"],
                    "capacity": resource["capacity"],
                    "lat": lat,
                    "lon": lon
                }
                
                # Store in Neo4j
                success = neo4j_store.create_resource(
                    resource_id=resource_id,
                    resource_type=resource["type"],
                    metadata=metadata
                )
                
                if success:
                    # Create embedding for the resource
                    resource_text = (
                        f"{resource['type']} unit {resource['unit_id']} "
                        f"at {resource['location']} with capacity {resource['capacity']} "
                        f"at coordinates ({lat:.6f}, {lon:.6f})"
                    )
                    embedding = embedder.embed_text(resource_text, task="retrieval.passage")
                    
                    # Store in Qdrant
                    qdrant_metadata = {
                        "resource_id": resource_id,
                        "resource_type": resource["type"],
                        "unit_id": resource["unit_id"],
                        "location": resource["location"],
                        "status": "available",
                        "capacity": resource["capacity"],
                        "lat": lat,
                        "lon": lon,
                        "type": "resource"
                    }
                    
                    kb.client.upsert(
                        collection_name=app_config.RESOURCES_COLLECTION,
                        points=[
                            PointStruct(
                                id=resource_id,
                                vector=embedding.tolist(),
                                payload=qdrant_metadata
                            )
                        ]
                    )
                    
                    seeded_count += 1
                    logger.info(
                        f"✓ Created {resource['type']} unit {resource['unit_id']} at "
                        f"{resource['location']} ({lat:.6f}, {lon:.6f}) in Neo4j and Qdrant"
                    )
                else:
                    logger.warning(f"Failed to create resource {resource['unit_id']}")
                
            except Exception as e:
                logger.error(f"Error seeding resource {resource.get('unit_id', 'unknown')}: {e}")
                continue
        
        logger.info(f"\n{'='*60}")
        logger.info(f"Resource seeding complete!")
        logger.info(f"Successfully seeded {seeded_count}/{len(RESOURCES)} resources")
        logger.info(f"{'='*60}")
        
        # Display summary by type
        resource_types = {}
        for resource in RESOURCES[:seeded_count]:
            rtype = resource["type"]
            resource_types[rtype] = resource_types.get(rtype, 0) + 1
        
        logger.info("\nResource Summary:")
        for rtype, count in resource_types.items():
            logger.info(f"  {rtype.replace('_', ' ').title()}: {count} units")
        
        return seeded_count
        
    except Exception as e:
        logger.error(f"Error initializing Neo4j: {e}")
        return 0


if __name__ == "__main__":
    seeded = seed_resources()
    
    if seeded > 0:
        logger.info("\n✅ Resource seeding completed successfully!")
    else:
        logger.warning("\n⚠️  No resources were seeded. Check Neo4j connection.")
