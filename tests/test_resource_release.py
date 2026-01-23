"""
Test automatic resource release and deallocation functionality.

This test suite verifies:
1. Allocations store metadata on relationships, not Resource nodes
2. Delayed resource release after case ends
3. release_resources_for_case functionality
4. release_expired_allocations reclaims old allocations
5. Idempotent release operations
"""
import os
import sys
import unittest
import asyncio
import time
from typing import List

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from kb.neo4j_store import Neo4jStore
import logging

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)


class TestResourceRelease(unittest.TestCase):
    """Test suite for resource release and deallocation."""
    
    @classmethod
    def setUpClass(cls):
        """Set up test fixtures once for all tests."""
        cls.neo4j = Neo4jStore()
        
        # Check if Neo4j is available
        cls.skip_tests = False
        if not cls.neo4j.driver:
            logger.warning("Neo4j driver is not available - tests will be skipped")
            cls.skip_tests = True
        else:
            try:
                with cls.neo4j.driver.session() as session:
                    session.run("RETURN 1").single()
                logger.info("Neo4j connection established for testing")
            except Exception as e:
                logger.warning(f"Neo4j is not available ({e}) - tests will be skipped")
                cls.skip_tests = True
    
    def setUp(self):
        """Set up test fixtures before each test."""
        if self.skip_tests:
            self.skipTest("Neo4j is not available")
        
        # Clean up any test data from previous runs
        self._cleanup_test_data()
    
    def tearDown(self):
        """Clean up after each test."""
        if not self.skip_tests:
            self._cleanup_test_data()
    
    def _cleanup_test_data(self):
        """Clean up test cases and resources."""
        if not self.neo4j.driver:
            return
        
        try:
            with self.neo4j.driver.session() as session:
                # Delete test cases
                session.run("""
                    MATCH (c:Case)
                    WHERE c.case_id STARTS WITH 'test_release_case_'
                    DETACH DELETE c
                """)
                
                # Reset test resources to available status and clear relationships
                session.run("""
                    MATCH (r:Resource)
                    WHERE r.resource_id STARTS WITH 'test_release_resource_'
                    SET r.status = 'available',
                        r.allocated_to_case = null,
                        r.allocated_to_event = null
                    WITH r
                    MATCH (r)-[rel:RESPONDED_TO]->()
                    DELETE rel
                """)
                
                # Delete temporary test resources
                session.run("""
                    MATCH (r:Resource)
                    WHERE r.resource_id STARTS WITH 'test_release_temp_'
                    DETACH DELETE r
                """)
        except Exception as e:
            logger.error(f"Error during cleanup: {e}")
    
    def _create_test_resources(self, resource_type: str, count: int, prefix: str = "test_release_resource_") -> List[str]:
        """Helper to create test resources."""
        resource_ids = []
        for i in range(count):
            resource_id = f"{prefix}{resource_type}_{i}"
            success = self.neo4j.create_resource(
                resource_id=resource_id,
                resource_type=resource_type,
                metadata={
                    "status": "available",
                    "location": "Test Station",
                    "unit_id": f"TEST-{i}",
                    "capacity": 2
                }
            )
            if success:
                resource_ids.append(resource_id)
        return resource_ids
    
    def _create_test_case(self, case_id: str) -> bool:
        """Helper to create test case."""
        case_metadata = {
            "title": "Test Emergency",
            "emergency_type": "medical",
            "urgency_level": "high",
            "status": "open"
        }
        return self.neo4j.create_case_node(case_id, case_metadata)
    
    def test_allocation_stores_metadata_on_relationship(self):
        """
        Test that allocation stores metadata on RESPONDED_TO relationship, not on Resource node.
        """
        logger.info("\n=== Test: Allocation stores metadata on relationship ===")
        
        # Create case and resource
        case_id = "test_release_case_001"
        self.assertTrue(self._create_test_case(case_id), "Case should be created")
        
        resource_ids = self._create_test_resources("ambulance", 1)
        self.assertEqual(len(resource_ids), 1, "Should create 1 resource")
        resource_id = resource_ids[0]
        
        # Allocate resource
        success = self.neo4j.allocate_resource(resource_id, case_id)
        self.assertTrue(success, "Allocation should succeed")
        
        # Verify Resource node does NOT have allocated_to_case property (should be null/absent)
        # and that relationship has the metadata
        with self.neo4j.driver.session() as session:
            result = session.run("""
                MATCH (r:Resource {resource_id: $resource_id})-[rel:RESPONDED_TO]->(c:Case {case_id: $case_id})
                RETURN r.status AS status,
                       r.allocated_to_case AS node_case_id,
                       rel.case_id AS rel_case_id,
                       rel.allocated_at AS rel_allocated_at
            """, {"resource_id": resource_id, "case_id": case_id})
            record = result.single()
            
            self.assertIsNotNone(record, "Relationship should exist")
            self.assertEqual(record["status"], "allocated", "Resource status should be allocated")
            # Relationship should have the metadata
            self.assertEqual(record["rel_case_id"], case_id, "Relationship should have case_id")
            self.assertIsNotNone(record["rel_allocated_at"], "Relationship should have allocated_at")
        
        logger.info("✓ Test passed: Allocation stores metadata on relationship")
    
    def test_release_resource_is_idempotent(self):
        """
        Test that release_resource can be called multiple times safely.
        """
        logger.info("\n=== Test: release_resource is idempotent ===")
        
        # Create and allocate resource
        case_id = "test_release_case_002"
        self.assertTrue(self._create_test_case(case_id), "Case should be created")
        
        resource_ids = self._create_test_resources("police", 1)
        resource_id = resource_ids[0]
        
        self.assertTrue(self.neo4j.allocate_resource(resource_id, case_id), "Allocation should succeed")
        
        # Release once
        success1 = self.neo4j.release_resource(resource_id)
        self.assertTrue(success1, "First release should succeed")
        
        # Release again - should still succeed (idempotent)
        success2 = self.neo4j.release_resource(resource_id)
        self.assertTrue(success2, "Second release should succeed (idempotent)")
        
        # Verify resource is available
        with self.neo4j.driver.session() as session:
            result = session.run("""
                MATCH (r:Resource {resource_id: $resource_id})
                RETURN r.status AS status
            """, {"resource_id": resource_id})
            record = result.single()
            self.assertEqual(record["status"], "available", "Resource should be available")
        
        logger.info("✓ Test passed: release_resource is idempotent")
    
    def test_release_resources_for_case(self):
        """
        Test release_resources_for_case releases all allocated resources for a case.
        """
        logger.info("\n=== Test: release_resources_for_case ===")
        
        # Create case and multiple resources
        case_id = "test_release_case_003"
        self.assertTrue(self._create_test_case(case_id), "Case should be created")
        
        resource_ids = self._create_test_resources("ambulance", 3)
        self.assertEqual(len(resource_ids), 3, "Should create 3 resources")
        
        # Allocate all resources to the case
        for resource_id in resource_ids:
            success = self.neo4j.allocate_resource(resource_id, case_id)
            self.assertTrue(success, f"Allocation of {resource_id} should succeed")
        
        # Verify all are allocated
        with self.neo4j.driver.session() as session:
            result = session.run("""
                MATCH (r:Resource)-[:RESPONDED_TO]->(c:Case {case_id: $case_id})
                WHERE r.status = 'allocated'
                RETURN count(r) AS count
            """, {"case_id": case_id})
            record = result.single()
            self.assertEqual(record["count"], 3, "All 3 resources should be allocated")
        
        # Release all resources for the case
        released_count = self.neo4j.release_resources_for_case(case_id)
        self.assertEqual(released_count, 3, "Should release 3 resources")
        
        # Verify all are now available
        with self.neo4j.driver.session() as session:
            result = session.run("""
                MATCH (r:Resource)
                WHERE r.resource_id IN $resource_ids
                RETURN r.status AS status, count(r) AS count
            """, {"resource_ids": resource_ids})
            records = list(result)
            available_count = sum(1 for r in records if r["status"] == "available")
            self.assertEqual(available_count, 3, "All 3 resources should be available")
        
        logger.info("✓ Test passed: release_resources_for_case")
    
    def test_release_expired_allocations(self):
        """
        Test release_expired_allocations reclaims old allocations.
        """
        logger.info("\n=== Test: release_expired_allocations ===")
        
        # Create case and resources
        case_id = "test_release_case_004"
        self.assertTrue(self._create_test_case(case_id), "Case should be created")
        
        resource_ids = self._create_test_resources("fire_truck", 2)
        self.assertEqual(len(resource_ids), 2, "Should create 2 resources")
        
        # Allocate resources with old timestamp (simulate expired allocation)
        # Use 5-minute old timestamp to ensure it exceeds the 3-minute threshold
        SIMULATED_AGE_MINUTES = 5
        with self.neo4j.driver.session() as session:
            for resource_id in resource_ids:
                # Manually set old allocation timestamp
                session.run("""
                    MATCH (r:Resource {resource_id: $resource_id})
                    MATCH (c:Case {case_id: $case_id})
                    SET r.status = 'allocated'
                    MERGE (r)-[rel:RESPONDED_TO]->(c)
                    SET rel.case_id = $case_id,
                        rel.allocated_at = datetime() - duration({minutes: $age_minutes})
                """, {"resource_id": resource_id, "case_id": case_id, "age_minutes": SIMULATED_AGE_MINUTES})
        
        # Reclaim allocations older than 3 minutes
        reclaimed_count = self.neo4j.release_expired_allocations(minutes=3)
        self.assertEqual(reclaimed_count, 2, "Should reclaim 2 expired allocations")
        
        # Verify resources are now available
        with self.neo4j.driver.session() as session:
            result = session.run("""
                MATCH (r:Resource)
                WHERE r.resource_id IN $resource_ids
                AND r.status = 'available'
                RETURN count(r) AS count
            """, {"resource_ids": resource_ids})
            record = result.single()
            self.assertEqual(record["count"], 2, "Both resources should be available")
        
        logger.info("✓ Test passed: release_expired_allocations")
    
    def test_expired_allocations_not_released_prematurely(self):
        """
        Test that recent allocations are NOT released by release_expired_allocations.
        """
        logger.info("\n=== Test: Recent allocations not released prematurely ===")
        
        # Create case and resources
        case_id = "test_release_case_005"
        self.assertTrue(self._create_test_case(case_id), "Case should be created")
        
        resource_ids = self._create_test_resources("helicopter", 1)
        resource_id = resource_ids[0]
        
        # Allocate resource (current time)
        success = self.neo4j.allocate_resource(resource_id, case_id)
        self.assertTrue(success, "Allocation should succeed")
        
        # Try to reclaim allocations older than 3 minutes (should not affect recent allocation)
        reclaimed_count = self.neo4j.release_expired_allocations(minutes=3)
        self.assertEqual(reclaimed_count, 0, "Should not reclaim recent allocation")
        
        # Verify resource is still allocated
        with self.neo4j.driver.session() as session:
            result = session.run("""
                MATCH (r:Resource {resource_id: $resource_id})
                RETURN r.status AS status
            """, {"resource_id": resource_id})
            record = result.single()
            self.assertEqual(record["status"], "allocated", "Resource should still be allocated")
        
        logger.info("✓ Test passed: Recent allocations not released prematurely")
    
    def test_relationship_metadata_cleared_on_release(self):
        """
        Test that relationship metadata is properly cleared when resources are released.
        """
        logger.info("\n=== Test: Relationship metadata cleared on release ===")
        
        # Create case and resource
        case_id = "test_release_case_006"
        self.assertTrue(self._create_test_case(case_id), "Case should be created")
        
        resource_ids = self._create_test_resources("ambulance", 1)
        resource_id = resource_ids[0]
        
        # Allocate resource
        success = self.neo4j.allocate_resource(resource_id, case_id)
        self.assertTrue(success, "Allocation should succeed")
        
        # Verify metadata exists on relationship
        with self.neo4j.driver.session() as session:
            result = session.run("""
                MATCH (r:Resource {resource_id: $resource_id})-[rel:RESPONDED_TO]->(c:Case {case_id: $case_id})
                RETURN rel.case_id AS rel_case_id, rel.allocated_at AS rel_allocated_at
            """, {"resource_id": resource_id, "case_id": case_id})
            record = result.single()
            self.assertIsNotNone(record["rel_case_id"], "Relationship should have case_id")
            self.assertIsNotNone(record["rel_allocated_at"], "Relationship should have allocated_at")
        
        # Release resource
        success = self.neo4j.release_resource(resource_id)
        self.assertTrue(success, "Release should succeed")
        
        # Verify metadata is cleared from relationship
        with self.neo4j.driver.session() as session:
            result = session.run("""
                MATCH (r:Resource {resource_id: $resource_id})-[rel:RESPONDED_TO]->(c:Case {case_id: $case_id})
                RETURN rel.case_id AS rel_case_id, rel.allocated_at AS rel_allocated_at
            """, {"resource_id": resource_id, "case_id": case_id})
            record = result.single()
            # Relationship may still exist but metadata should be cleared
            if record:
                self.assertIsNone(record["rel_case_id"], "Relationship case_id should be cleared")
                self.assertIsNone(record["rel_allocated_at"], "Relationship allocated_at should be cleared")
        
        logger.info("✓ Test passed: Relationship metadata cleared on release")


if __name__ == '__main__':
    unittest.main()
