"""
Test resource allocation robustness and race condition handling.

This test suite verifies the fixes for resource allocation issues:
1. Missing Case node causing allocation failures
2. Atomic allocation to prevent race conditions
3. Proper diagnostic logging and failure handling
"""
import os
import sys
import unittest
import threading
from typing import List

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from kb.neo4j_store import Neo4jStore
import logging

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)


class TestAllocateResource(unittest.TestCase):
    """Test suite for resource allocation robustness."""
    
    @classmethod
    def setUpClass(cls):
        """Set up test fixtures once for all tests."""
        cls.neo4j = Neo4jStore()
        
        # Check if Neo4j is available by verifying driver and testing connection
        cls.skip_tests = False
        if not cls.neo4j.driver:
            logger.warning("Neo4j driver is not available - tests will be skipped")
            cls.skip_tests = True
        else:
            # Try to verify connection actually works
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
                    WHERE c.case_id STARTS WITH 'test_case_'
                    DETACH DELETE c
                """)
                
                # Reset test resources to available status
                session.run("""
                    MATCH (r:Resource)
                    WHERE r.resource_id STARTS WITH 'test_resource_'
                    SET r.status = 'available',
                        r.allocated_to_case = null,
                        r.allocated_to_event = null
                    WITH r
                    MATCH (r)-[rel:RESPONDED_TO]->()
                    DELETE rel
                """)
                
                # Delete test resources that don't need to persist
                session.run("""
                    MATCH (r:Resource)
                    WHERE r.resource_id STARTS WITH 'test_temp_'
                    DETACH DELETE r
                """)
        except Exception as e:
            logger.error(f"Error during cleanup: {e}")
    
    def _create_test_resources(self, resource_type: str, count: int, prefix: str = "test_resource_") -> List[str]:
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
    
    def test_allocate_succeeds_when_case_exists(self):
        """
        Test that allocation succeeds when Case node exists.
        This verifies the basic allocation flow works correctly.
        """
        logger.info("\n=== Test: Allocate succeeds when case exists ===")
        
        # Create a Case node
        case_id = "test_case_001"
        case_metadata = {
            "title": "Test Emergency",
            "emergency_type": "medical",
            "urgency_level": "high",
            "status": "open"
        }
        success = self.neo4j.create_case_node(case_id, case_metadata)
        self.assertTrue(success, "Case node creation should succeed")
        
        # Create a test resource
        resource_ids = self._create_test_resources("ambulance", 1)
        self.assertEqual(len(resource_ids), 1, "Should create 1 resource")
        resource_id = resource_ids[0]
        
        # Allocate the resource to the case
        success = self.neo4j.allocate_resource(
            resource_id=resource_id,
            case_id=case_id
        )
        self.assertTrue(success, "Resource allocation should succeed")
        
        # Verify resource status changed
        with self.neo4j.driver.session() as session:
            result = session.run("""
                MATCH (r:Resource {resource_id: $resource_id})
                RETURN r.status AS status
            """, {"resource_id": resource_id})
            record = result.single()
            self.assertIsNotNone(record, "Resource should exist")
            self.assertEqual(record["status"], "allocated", "Resource should be allocated")
        
        # Verify RESPONDED_TO relationship exists with allocation metadata
        with self.neo4j.driver.session() as session:
            result = session.run("""
                MATCH (r:Resource {resource_id: $resource_id})-[rel:RESPONDED_TO]->(c:Case {case_id: $case_id})
                RETURN COUNT(*) AS count, rel.case_id AS rel_case_id
            """, {"resource_id": resource_id, "case_id": case_id})
            record = result.single()
            self.assertEqual(record["count"], 1, "RESPONDED_TO relationship should exist")
            self.assertEqual(record["rel_case_id"], case_id, "Relationship should have case_id metadata")
        
        logger.info("✓ Test passed: Allocation succeeds when case exists")
    
    def test_allocate_succeeds_even_if_case_missing(self):
        """
        Test that allocation succeeds even if Case node is missing initially.
        This verifies the MERGE fix that auto-creates missing Case nodes.
        """
        logger.info("\n=== Test: Allocate succeeds even if case missing ===")
        
        # Don't create the Case node - let allocate_resource create it via MERGE
        case_id = "test_case_002"
        
        # Create a test resource
        resource_ids = self._create_test_resources("police", 1)
        self.assertEqual(len(resource_ids), 1, "Should create 1 resource")
        resource_id = resource_ids[0]
        
        # Verify Case doesn't exist yet
        with self.neo4j.driver.session() as session:
            result = session.run("""
                MATCH (c:Case {case_id: $case_id})
                RETURN COUNT(*) AS count
            """, {"case_id": case_id})
            record = result.single()
            self.assertEqual(record["count"], 0, "Case should not exist before allocation")
        
        # Allocate the resource - this should auto-create the Case node via MERGE
        success = self.neo4j.allocate_resource(
            resource_id=resource_id,
            case_id=case_id
        )
        self.assertTrue(success, "Resource allocation should succeed even without pre-existing Case")
        
        # Verify Case was auto-created
        with self.neo4j.driver.session() as session:
            result = session.run("""
                MATCH (c:Case {case_id: $case_id})
                RETURN c.case_id AS case_id, c.auto_created AS auto_created
            """, {"case_id": case_id})
            record = result.single()
            self.assertIsNotNone(record, "Case should now exist")
            self.assertEqual(record["case_id"], case_id, "Case should have correct ID")
            self.assertTrue(record["auto_created"], "Case should be marked as auto-created")
        
        # Verify resource is allocated
        with self.neo4j.driver.session() as session:
            result = session.run("""
                MATCH (r:Resource {resource_id: $resource_id})
                RETURN r.status AS status
            """, {"resource_id": resource_id})
            record = result.single()
            self.assertEqual(record["status"], "allocated", "Resource should be allocated")
        
        # Verify allocation metadata on relationship
        with self.neo4j.driver.session() as session:
            result = session.run("""
                MATCH (r:Resource {resource_id: $resource_id})-[rel:RESPONDED_TO]->(c:Case {case_id: $case_id})
                RETURN rel.case_id AS rel_case_id
            """, {"resource_id": resource_id, "case_id": case_id})
            record = result.single()
            self.assertEqual(record["rel_case_id"], case_id, "Relationship should have case_id metadata")
        
        logger.info("✓ Test passed: Allocation auto-creates missing Case node")
    
    def test_atomic_allocate_multiple_resources(self):
        """
        Test atomic allocation of multiple resources of the same type.
        This verifies the new allocate_resources_atomic method works correctly.
        """
        logger.info("\n=== Test: Atomic allocation of multiple resources ===")
        
        case_id = "test_case_003"
        resource_type = "ambulance"
        count_to_allocate = 3
        
        # Create test resources
        resource_ids = self._create_test_resources(resource_type, 5)
        self.assertEqual(len(resource_ids), 5, "Should create 5 resources")
        
        # Allocate 3 resources atomically
        allocated_ids = self.neo4j.allocate_resources_atomic(
            resource_type=resource_type,
            case_id=case_id,
            count=count_to_allocate
        )
        
        # Verify correct number allocated
        self.assertEqual(len(allocated_ids), count_to_allocate, 
                        f"Should allocate exactly {count_to_allocate} resources")
        
        # Verify all allocated IDs are unique
        self.assertEqual(len(allocated_ids), len(set(allocated_ids)),
                        "All allocated resource IDs should be unique")
        
        # Verify all allocated resources are from our test set
        for alloc_id in allocated_ids:
            self.assertIn(alloc_id, resource_ids, "Allocated resource should be from test set")
        
        # Verify resource statuses in database
        with self.neo4j.driver.session() as session:
            result = session.run("""
                MATCH (r:Resource)
                WHERE r.resource_id IN $resource_ids
                RETURN r.resource_id AS resource_id, r.status AS status
            """, {"resource_ids": allocated_ids})
            
            for record in result:
                self.assertEqual(record["status"], "allocated", 
                               f"Resource {record['resource_id']} should be allocated")
        
        # Verify RESPONDED_TO relationships exist with metadata
        with self.neo4j.driver.session() as session:
            result = session.run("""
                MATCH (r:Resource)-[:RESPONDED_TO]->(c:Case {case_id: $case_id})
                WHERE r.resource_id IN $resource_ids
                RETURN COUNT(*) AS count
            """, {"case_id": case_id, "resource_ids": allocated_ids})
            record = result.single()
            self.assertEqual(record["count"], count_to_allocate,
                           "Should have correct number of RESPONDED_TO relationships")
        
        # Verify remaining resources are still available
        with self.neo4j.driver.session() as session:
            result = session.run("""
                MATCH (r:Resource)
                WHERE r.resource_id IN $all_ids AND NOT r.resource_id IN $allocated_ids
                RETURN COUNT(*) AS count, COLLECT(r.status) AS statuses
            """, {"all_ids": resource_ids, "allocated_ids": allocated_ids})
            record = result.single()
            expected_remaining = len(resource_ids) - count_to_allocate
            self.assertEqual(record["count"], expected_remaining,
                           f"Should have {expected_remaining} remaining resources")
            for status in record["statuses"]:
                self.assertEqual(status, "available", "Remaining resources should be available")
        
        logger.info("✓ Test passed: Atomic allocation of multiple resources works correctly")
    
    def test_concurrent_allocations_no_double_allocation(self):
        """
        Test that concurrent allocations don't cause double-allocation.
        This verifies that atomic allocation prevents race conditions.
        """
        logger.info("\n=== Test: Concurrent allocations prevent double-allocation ===")
        
        resource_type = "fire_truck"
        total_resources = 10
        threads_count = 4
        resources_per_thread = 3
        
        # Create test resources
        resource_ids = self._create_test_resources(resource_type, total_resources)
        self.assertEqual(len(resource_ids), total_resources, f"Should create {total_resources} resources")
        
        # Thread results storage
        allocation_results = []
        allocation_lock = threading.Lock()
        
        def allocate_for_case(case_id: str, count: int):
            """Thread worker function to allocate resources."""
            try:
                allocated = self.neo4j.allocate_resources_atomic(
                    resource_type=resource_type,
                    case_id=case_id,
                    count=count
                )
                with allocation_lock:
                    allocation_results.append({
                        "case_id": case_id,
                        "allocated": allocated,
                        "count": len(allocated)
                    })
                logger.debug(f"Thread for case {case_id} allocated {len(allocated)} resources")
            except Exception as e:
                logger.error(f"Thread for case {case_id} failed: {e}")
                with allocation_lock:
                    allocation_results.append({
                        "case_id": case_id,
                        "allocated": [],
                        "count": 0,
                        "error": str(e)
                    })
        
        # Create and start threads
        threads = []
        for i in range(threads_count):
            case_id = f"test_case_concurrent_{i}"
            thread = threading.Thread(
                target=allocate_for_case,
                args=(case_id, resources_per_thread)
            )
            threads.append(thread)
        
        # Start all threads simultaneously
        for thread in threads:
            thread.start()
        
        # Wait for all threads to complete
        for thread in threads:
            thread.join(timeout=10)
        
        # Verify all threads completed
        self.assertEqual(len(allocation_results), threads_count,
                        "All threads should have completed")
        
        # Collect all allocated resource IDs across all threads
        all_allocated = []
        for result in allocation_results:
            all_allocated.extend(result["allocated"])
        
        # Verify no double-allocation (all IDs should be unique)
        unique_allocated = set(all_allocated)
        self.assertEqual(len(all_allocated), len(unique_allocated),
                        "No resource should be allocated twice (race condition check)")
        
        # Verify total allocated doesn't exceed available
        self.assertLessEqual(len(all_allocated), total_resources,
                           "Total allocated should not exceed total available")
        
        # Verify that allocated count is what we expected (or less if contention)
        expected_max = threads_count * resources_per_thread
        logger.info(f"Total allocated: {len(all_allocated)} out of {total_resources} available "
                   f"(requested: {expected_max})")
        
        # Since we requested more than available, we should allocate exactly total_resources
        if expected_max > total_resources:
            self.assertEqual(len(all_allocated), total_resources,
                           "Should allocate all available resources when over-subscribed")
        
        # Verify in database that all allocated resources have correct status
        with self.neo4j.driver.session() as session:
            result = session.run("""
                MATCH (r:Resource)
                WHERE r.resource_id IN $allocated_ids
                RETURN COUNT(DISTINCT r.resource_id) AS unique_count,
                       COUNT(*) AS total_count,
                       COLLECT(DISTINCT r.status) AS statuses
            """, {"allocated_ids": all_allocated})
            record = result.single()
            self.assertEqual(record["unique_count"], len(all_allocated),
                           "All allocated IDs should map to unique resources in DB")
            self.assertEqual(record["total_count"], len(all_allocated),
                           "Count should match")
            self.assertEqual(record["statuses"], ["allocated"],
                           "All allocated resources should have 'allocated' status")
        
        logger.info("✓ Test passed: Concurrent allocations prevented double-allocation")
    
    def test_atomic_allocation_with_location_filter(self):
        """
        Test atomic allocation with location filtering.
        """
        logger.info("\n=== Test: Atomic allocation with location filter ===")
        
        case_id = "test_case_004"
        resource_type = "police"
        
        # Create resources in different locations
        location_a_ids = []
        location_b_ids = []
        
        for i in range(3):
            resource_id = f"test_temp_police_locA_{i}"
            success = self.neo4j.create_resource(
                resource_id=resource_id,
                resource_type=resource_type,
                metadata={
                    "status": "available",
                    "location": "Location_A",
                    "unit_id": f"A-{i}"
                }
            )
            if success:
                location_a_ids.append(resource_id)
        
        for i in range(3):
            resource_id = f"test_temp_police_locB_{i}"
            success = self.neo4j.create_resource(
                resource_id=resource_id,
                resource_type=resource_type,
                metadata={
                    "status": "available",
                    "location": "Location_B",
                    "unit_id": f"B-{i}"
                }
            )
            if success:
                location_b_ids.append(resource_id)
        
        # Allocate from Location_A only
        allocated_ids = self.neo4j.allocate_resources_atomic(
            resource_type=resource_type,
            case_id=case_id,
            count=2,
            location="Location_A"
        )
        
        # Verify correct number allocated
        self.assertEqual(len(allocated_ids), 2, "Should allocate 2 resources")
        
        # Verify all allocated resources are from Location_A
        for alloc_id in allocated_ids:
            self.assertIn(alloc_id, location_a_ids,
                        "Allocated resource should be from Location_A")
        
        # Verify Location_B resources are still available
        with self.neo4j.driver.session() as session:
            result = session.run("""
                MATCH (r:Resource)
                WHERE r.resource_id IN $location_b_ids
                RETURN COUNT(*) AS count,
                       COLLECT(DISTINCT r.status) AS statuses
            """, {"location_b_ids": location_b_ids})
            record = result.single()
            self.assertEqual(record["count"], 3, "All Location_B resources should still exist")
            self.assertEqual(record["statuses"], ["available"],
                           "All Location_B resources should still be available")
        
        logger.info("✓ Test passed: Atomic allocation with location filter works correctly")


if __name__ == "__main__":
    # Run tests
    unittest.main(verbosity=2)
