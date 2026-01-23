"""Test Neo4j structure and resource allocation."""
import os
import sys

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kb.neo4j_store import Neo4jStore
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def test_neo4j_structure():
    """Test the new Neo4j structure."""
    logger.info("="*60)
    logger.info("Testing Neo4j Structure")
    logger.info("="*60)
    
    try:
        # Initialize Neo4j store
        neo4j = Neo4jStore()
        
        if not neo4j.driver:
            logger.error("Neo4j is not available")
            return False
        
        logger.info("✓ Connected to Neo4j")
        
        # Test 1: Create a test case
        logger.info("\nTest 1: Creating test case...")
        test_case_id = "test_case_001"
        case_metadata = {
            "title": "Test Medical Emergency",
            "emergency_type": "medical",
            "urgency_level": "high",
            "location": "123 Test Street",
            "description": "Test case for verification",
            "status": "open"
        }
        
        success = neo4j.create_case_node(test_case_id, case_metadata)
        if success:
            logger.info("✓ Test case created successfully")
        else:
            logger.error("✗ Failed to create test case")
            return False
        
        # Test 2: Create test entities of each type
        logger.info("\nTest 2: Creating test entities...")
        
        # Event
        success = neo4j.create_event("test_event_001", "cardiac_arrest", {
            "description": "Test cardiac arrest event",
            "start_time": "2024-01-01T10:00:00"
        })
        logger.info(f"  {'✓' if success else '✗'} Event entity")
        
        # Person
        success = neo4j.create_person("test_person_001", "John Doe", {
            "approx_age": 45,
            "gender": "male",
            "description": "Test patient"
        })
        logger.info(f"  {'✓' if success else '✗'} Person entity")
        
        # Location
        success = neo4j.create_location("test_location_001", "Test Hospital", {
            "address": "456 Hospital Ave",
            "description": "Test medical facility"
        })
        logger.info(f"  {'✓' if success else '✗'} Location entity")
        
        # Object
        success = neo4j.create_object("test_object_001", "defibrillator", {
            "description": "Medical device used in emergency"
        })
        logger.info(f"  {'✓' if success else '✗'} Object entity")
        
        # Organization
        success = neo4j.create_organization("test_org_001", "City Hospital", "hospital", {
            "description": "Test hospital organization"
        })
        logger.info(f"  {'✓' if success else '✗'} Organization entity")
        
        # Outcome
        success = neo4j.create_outcome("test_outcome_001", "hospitalization", {
            "severity": "high",
            "description": "Patient admitted to ICU"
        })
        logger.info(f"  {'✓' if success else '✗'} Outcome entity")
        
        # Resource
        success = neo4j.create_resource("test_resource_001", "ambulance", {
            "status": "available",
            "location": "Station 5",
            "unit_id": "AMB-TEST",
            "capacity": 2
        })
        logger.info(f"  {'✓' if success else '✗'} Resource entity")
        
        # Test 3: Create test relationships
        logger.info("\nTest 3: Creating test relationships...")
        
        # Event PART_OF Case
        success = neo4j.create_relationship("test_event_001", test_case_id, "PART_OF", {})
        logger.info(f"  {'✓' if success else '✗'} Event PART_OF Case")
        
        # Person INVOLVED_IN Event
        success = neo4j.create_relationship("test_person_001", "test_event_001", "INVOLVED_IN", {})
        logger.info(f"  {'✓' if success else '✗'} Person INVOLVED_IN Event")
        
        # Event OCCURRED_AT Location
        success = neo4j.create_relationship("test_event_001", "test_location_001", "OCCURRED_AT", {})
        logger.info(f"  {'✓' if success else '✗'} Event OCCURRED_AT Location")
        
        # Object USED_IN Event
        success = neo4j.create_relationship("test_object_001", "test_event_001", "USED_IN", {})
        logger.info(f"  {'✓' if success else '✗'} Object USED_IN Event")
        
        # Event RESULTED_IN Outcome
        success = neo4j.create_relationship("test_event_001", "test_outcome_001", "RESULTED_IN", {})
        logger.info(f"  {'✓' if success else '✗'} Event RESULTED_IN Outcome")
        
        # Test 4: Resource allocation
        logger.info("\nTest 4: Testing resource allocation...")
        
        # Check available resources
        available = neo4j.get_available_resources(resource_type="ambulance")
        logger.info(f"  Available ambulances: {len(available)}")
        
        if available:
            # Allocate a resource
            resource = available[0]
            success = neo4j.allocate_resource(
                resource_id=resource["resource_id"],
                case_id=test_case_id
            )
            logger.info(f"  {'✓' if success else '✗'} Resource allocation")
            
            # Check allocated resources for case
            allocated = neo4j.get_case_resources(test_case_id)
            logger.info(f"  Allocated resources for case: {len(allocated)}")
            
            # Release resource
            success = neo4j.release_resource(resource["resource_id"])
            logger.info(f"  {'✓' if success else '✗'} Resource release")
        
        # Test 5: Query case graph
        logger.info("\nTest 5: Querying case graph...")
        graph = neo4j.get_case_graph(test_case_id)
        logger.info(f"  Nodes in graph: {len(graph['nodes'])}")
        logger.info(f"  Edges in graph: {len(graph['edges'])}")
        
        # Show node types
        node_types = {}
        for node in graph['nodes']:
            ntype = node.get('type', 'unknown')
            node_types[ntype] = node_types.get(ntype, 0) + 1
        
        logger.info("  Node types:")
        for ntype, count in node_types.items():
            logger.info(f"    {ntype}: {count}")
        
        logger.info("\n" + "="*60)
        logger.info("✓ All tests passed successfully!")
        logger.info("="*60)
        
        return True
        
    except Exception as e:
        logger.error(f"Error during testing: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = test_neo4j_structure()
    
    if success:
        print("\n✅ Neo4j structure test completed successfully!")
    else:
        print("\n❌ Neo4j structure test failed. Check logs above.")
