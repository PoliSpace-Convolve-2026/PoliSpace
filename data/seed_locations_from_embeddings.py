"""Seed locations from pre-computed embeddings into Qdrant and Neo4j.

This script uses the pre-computed embeddings from osm_embeddings_complete.json
and the Neo4j graph structure from neo4j_graph_fixed.json, avoiding the need
to call the embedder multiple times.
"""
import os
import sys
import json
import logging
from typing import Dict, Any, List

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kb.knowledge_base import KnowledgeBase
from utils.config import config
from qdrant_client.models import Distance, VectorParams, PointStruct

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def load_embeddings_data() -> Dict[str, Any]:
    """Load pre-computed embeddings from osm_embeddings_complete.json."""
    # Use environment variable if available, otherwise use default location
    json_path = os.environ.get(
        'OSM_EMBEDDINGS_FILE',
        os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            'osm_embeddings_complete.json'
        )
    )
    
    logger.info(f"Loading embeddings from: {json_path}")
    with open(json_path, 'r') as f:
        data = json.load(f)
    
    return data


def load_neo4j_graph() -> Dict[str, Any]:
    """Load Neo4j graph data from neo4j_graph_fixed.json."""
    # Use environment variable if available, otherwise use default location
    json_path = os.environ.get(
        'NEO4J_GRAPH_FILE',
        os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            'neo4j_graph_fixed.json'
        )
    )
    
    logger.info(f"Loading Neo4j graph from: {json_path}")
    with open(json_path, 'r') as f:
        data = json.load(f)
    
    return data


def seed_locations_to_qdrant(kb: KnowledgeBase, embeddings_data: Dict[str, Any]) -> Dict[int, str]:
    """
    Seed locations with pre-computed embeddings to Qdrant.
    
    Args:
        kb: Knowledge base instance
        embeddings_data: Data from osm_embeddings_complete.json
    
    Returns:
        Mapping of OSM ID to Qdrant point ID for relationship creation
    """
    logger.info("="*60)
    logger.info("Seeding locations to Qdrant")
    logger.info("="*60)
    
    metadata = embeddings_data.get('metadata', {})
    locations = embeddings_data.get('locations', [])
    
    logger.info(f"Total locations to seed: {len(locations)}")
    logger.info(f"Embedding model: {metadata.get('embedding_model')}")
    logger.info(f"Embedding dimension: {metadata.get('embedding_dimension')}")
    
    # Create locations collection if it doesn't exist
    if not kb.client.collection_exists(config.LOCATIONS_COLLECTION):
        kb.client.create_collection(
            collection_name=config.LOCATIONS_COLLECTION,
            vectors_config=VectorParams(
                size=metadata.get('embedding_dimension', config.EMBEDDING_DIMENSIONS),
                distance=Distance.COSINE
            )
        )
        logger.info(f"Created collection: {config.LOCATIONS_COLLECTION}")
    
    # Map OSM ID to Qdrant ID for later use in relationships
    osm_to_qdrant_id = {}
    total_seeded = 0
    
    # Batch processing for efficiency
    batch_size = 100
    points_batch = []
    
    for loc in locations:
        try:
            # Extract data
            location_id = loc.get('location_id')
            osm_id = loc.get('osm_id')
            embedding = loc.get('embedding')
            
            if not embedding or len(embedding) == 0:
                logger.warning(f"No embedding found for location {location_id}")
                continue
            
            # Prepare metadata for Qdrant
            qdrant_metadata = {
                "osm_id": osm_id,
                "osm_type": loc.get('osm_type'),
                "name": loc.get('name', 'Unnamed'),
                "category": loc.get('category'),
                "latitude": loc.get('latitude'),
                "longitude": loc.get('longitude'),
                "description": loc.get('description', ''),
                "full_description": loc.get('full_description', ''),
            }
            
            # Add additional metadata if present
            if loc.get('metadata'):
                for key, value in loc['metadata'].items():
                    if key not in qdrant_metadata and value is not None:
                        qdrant_metadata[key] = value
            
            # Create point
            point = PointStruct(
                id=location_id,  # Use the location_id from the JSON
                vector=embedding,
                payload=qdrant_metadata
            )
            points_batch.append(point)
            
            # Track mapping for relationships
            osm_to_qdrant_id[osm_id] = location_id
            
            # Upsert batch when full
            if len(points_batch) >= batch_size:
                kb.client.upsert(
                    collection_name=config.LOCATIONS_COLLECTION,
                    points=points_batch
                )
                total_seeded += len(points_batch)
                logger.info(f"  Seeded {total_seeded} locations to Qdrant...")
                points_batch = []
                
        except Exception as e:
            logger.error(f"Error seeding location {loc.get('location_id')}: {e}")
            continue
    
    # Upsert remaining points
    if points_batch:
        kb.client.upsert(
            collection_name=config.LOCATIONS_COLLECTION,
            points=points_batch
        )
        total_seeded += len(points_batch)
    
    logger.info(f"Successfully seeded {total_seeded} locations to Qdrant")
    return osm_to_qdrant_id


def seed_locations_to_neo4j(kb: KnowledgeBase, neo4j_graph: Dict[str, Any]) -> None:
    """
    Seed locations to Neo4j using the graph structure.
    
    Args:
        kb: Knowledge base instance
        neo4j_graph: Data from neo4j_graph_fixed.json
    """
    if not kb.neo4j_store.driver:
        logger.warning("Neo4j driver not available, skipping Neo4j seeding")
        return
    
    logger.info("="*60)
    logger.info("Seeding locations to Neo4j")
    logger.info("="*60)
    
    nodes = neo4j_graph['graph']['nodes']
    metadata = neo4j_graph['graph']['metadata']
    
    logger.info(f"Total nodes to seed: {len(nodes)}")
    logger.info(f"Graph created: {metadata.get('created')}")
    logger.info(f"Graph model: {metadata.get('model')}")
    
    total_seeded = 0
    
    for node in nodes:
        try:
            osm_id = node.get('osm_id')
            labels = node.get('labels', [])
            properties = node.get('properties', {})
            
            # Convert OSM ID to string for Neo4j - this is the location_id
            location_id = str(osm_id)
            
            # Extract name and other key properties
            name = properties.get('name', 'Unnamed')
            
            # Prepare metadata for Neo4j - include ALL properties
            neo4j_metadata = {
                "description": properties.get('description', ''),
                "lat": properties.get('latitude'),
                "lon": properties.get('longitude'),
                "category": properties.get('category', ''),
                "zip_code": properties.get('zip_code'),
                "amenity": properties.get('amenity'),
                "osm_id": osm_id,
                "osm_type": node.get('osm_type', 'node'),
                "address": properties.get('addr:street', ''),  # Extract street name
            }
            
            # Add all other properties dynamically (including house number, city, etc.)
            for key, value in properties.items():
                if key not in neo4j_metadata and value is not None:
                    # Convert keys with colons to underscores for Neo4j compatibility
                    safe_key = key.replace(':', '_').replace('.', '_')
                    neo4j_metadata[safe_key] = value
            
            # Create location node in Neo4j
            # Note: The create_location method creates nodes with label "Location"
            kb.neo4j_store.create_location(
                location_id=location_id,
                name=name,
                metadata=neo4j_metadata
            )
            
            total_seeded += 1
            
            if total_seeded % 100 == 0:
                logger.info(f"  Seeded {total_seeded} locations to Neo4j...")
                
        except Exception as e:
            logger.error(f"Error seeding location {node.get('osm_id')} to Neo4j: {e}")
            continue
    
    logger.info(f"Successfully seeded {total_seeded} locations to Neo4j")


def seed_relationships_to_neo4j(kb: KnowledgeBase, neo4j_graph: Dict[str, Any]) -> None:
    """
    Seed relationships to Neo4j using the graph structure.
    
    Args:
        kb: Knowledge base instance
        neo4j_graph: Data from neo4j_graph_fixed.json
    """
    if not kb.neo4j_store.driver:
        logger.warning("Neo4j driver not available, skipping relationship seeding")
        return
    
    logger.info("="*60)
    logger.info("Seeding relationships to Neo4j")
    logger.info("="*60)
    
    nodes = neo4j_graph['graph']['nodes']
    relationships = neo4j_graph['graph']['relationships']
    
    logger.info(f"Total relationships to create: {len(relationships)}")
    
    # Create index for faster node lookup
    node_index = {node['id']: node for node in nodes}
    
    total_created = 0
    
    for rel in relationships:
        try:
            # Get source and target nodes using the internal graph IDs
            source_node_id = rel.get('startNode')
            target_node_id = rel.get('endNode')
            
            source_node = node_index.get(source_node_id)
            target_node = node_index.get(target_node_id)
            
            if not source_node or not target_node:
                logger.warning(f"Could not find nodes for relationship {rel.get('id')}")
                continue
            
            # Get OSM IDs (Neo4j uses string IDs)
            source_osm_id = str(source_node['osm_id'])
            target_osm_id = str(target_node['osm_id'])
            
            rel_type = rel.get('type', 'RELATED_TO')
            properties = rel.get('properties', {})
            
            # Create relationship in Neo4j using the correct signature
            success = kb.neo4j_store.create_relationship(
                from_entity_id=source_osm_id,
                to_entity_id=target_osm_id,
                relationship_type=rel_type,
                metadata=properties
            )
            
            if success:
                total_created += 1
            
            if total_created % 100 == 0:
                logger.info(f"  Created {total_created} relationships...")
                
        except Exception as e:
            logger.error(f"Error creating relationship {rel.get('id')}: {e}")
            continue
    
    logger.info(f"Successfully created {total_created} relationships in Neo4j")


def seed_locations():
    """Main function to seed locations from pre-computed embeddings."""
    logger.info("="*60)
    logger.info("PoliSpace Location Seeding from Pre-Computed Embeddings")
    logger.info("="*60)
    
    # Load data
    logger.info("\n[1/5] Loading pre-computed embeddings...")
    embeddings_data = load_embeddings_data()
    
    logger.info("\n[2/5] Loading Neo4j graph structure...")
    neo4j_graph = load_neo4j_graph()
    
    # Initialize KB
    logger.info("\n[3/5] Initializing Knowledge Base...")
    kb = KnowledgeBase()
    
    # Seed to Qdrant
    logger.info("\n[4/5] Seeding locations to Qdrant with pre-computed embeddings...")
    osm_to_qdrant_id = seed_locations_to_qdrant(kb, embeddings_data)
    
    # Seed to Neo4j
    logger.info("\n[5/5] Seeding locations and relationships to Neo4j...")
    seed_locations_to_neo4j(kb, neo4j_graph)
    seed_relationships_to_neo4j(kb, neo4j_graph)
    
    logger.info(f"\n{'='*60}")
    logger.info("Location seeding complete!")
    logger.info(f"{'='*60}")
    logger.info(f"✓ Seeded locations to Qdrant with pre-computed embeddings")
    logger.info(f"✓ Seeded locations to Neo4j")
    logger.info(f"✓ Created relationships in Neo4j")


if __name__ == "__main__":
    seed_locations()
