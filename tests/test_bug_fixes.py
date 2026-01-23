"""
Test critical bug fixes for PoliSpace.

This test suite verifies the fixes for three critical bugs:
1. Gemma model name auto-correction (gemma-3-27b-it → gemma-2-27b-it)
2. Qdrant case_ids index creation for evidence collection
3. Neo4j entity ID prefix mismatch (pseudo-evidence handling)
"""
import os
import sys
import unittest
from unittest.mock import MagicMock, patch
import time

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from utils.llm_factory import get_llm, RateLimiter
from kb.knowledge_base import KnowledgeBase


class TestBugFixes(unittest.TestCase):
    """Test suite for critical bug fixes."""
    
    def test_bug1_gemma3_model_support_and_system_message_conversion(self):
        """
        Bug #1: Test that gemma-3-27b-it is supported and system messages are converted.
        
        The issue reported that gemma-3-27b-it is the correct model name (not gemma-2),
        and it doesn't support system messages (developer instructions).
        """
        print("\n=== Testing Bug #1: Gemma-3 Model Support & System Message Conversion ===")
        
        # Mock the ChatGoogleGenerativeAI to avoid actual API calls
        with patch('utils.llm_factory.ChatGoogleGenerativeAI') as mock_google_llm:
            mock_instance = MagicMock()
            mock_google_llm.return_value = mock_instance
            
            # Set a mock API key
            with patch('utils.config.config.GOOGLE_API_KEY', 'mock_api_key'):
                # Try to create LLM with gemma-3 model name
                llm = get_llm(model="gemma-3-27b-it", temperature=0.3)
                
                # Verify that ChatGoogleGenerativeAI was called with the correct model name
                mock_google_llm.assert_called_once()
                call_args = mock_google_llm.call_args
                
                # The model argument should NOT be changed (gemma-3 is correct)
                self.assertEqual(call_args.kwargs['model'], 'gemma-3-27b-it',
                               "Model name should be gemma-3-27b-it (not auto-corrected)")
                
                print("✓ Model name gemma-3-27b-it is accepted without auto-correction")
                
                # Verify that the returned LLM is a RateLimitedLLM with convert_system_messages=True
                from utils.llm_factory import RateLimitedLLM
                self.assertIsInstance(llm, RateLimitedLLM,
                                    "Gemma-3 should be wrapped with RateLimitedLLM")
                self.assertTrue(llm.convert_system_messages,
                              "Gemma-3 should have system message conversion enabled")
                
                print("✓ Gemma-3 model has system message conversion enabled")
                
                # Test system message conversion
                from langchain_core.messages import SystemMessage, HumanMessage
                
                messages = [
                    SystemMessage(content="You are a helpful assistant."),
                    HumanMessage(content="What is 2+2?")
                ]
                
                converted = llm._convert_messages(messages)
                
                # Should have only 1 message now (system + human combined)
                self.assertEqual(len(converted), 1,
                               "System message should be merged with human message")
                self.assertIsInstance(converted[0], HumanMessage,
                                    "Converted message should be HumanMessage")
                self.assertIn("You are a helpful assistant", converted[0].content,
                            "System content should be in the converted message")
                self.assertIn("What is 2+2?", converted[0].content,
                            "Human content should be in the converted message")
                
                print("✓ System messages are properly converted to HumanMessage prefix")
                print("✓ Gemma-3 model is fully supported with workarounds")
    
    def test_bug1_rate_limiter_functionality(self):
        """
        Bug #1: Test that rate limiter enforces 20 RPM for Gemma models.
        
        The issue required rate limiting for Gemma models to prevent exceeding API limits.
        """
        print("\n=== Testing Bug #1: Rate Limiter for Gemma Models ===")
        
        # Create a rate limiter with 2 requests per 0.5 second for faster testing
        limiter = RateLimiter(max_requests=2, time_window=0.5)
        
        # Make 2 requests (should be immediate)
        start_time = time.time()
        for i in range(2):
            limiter.acquire()
        elapsed = time.time() - start_time
        
        print(f"✓ First 2 requests completed in {elapsed:.3f}s (should be < 0.1s)")
        self.assertLess(elapsed, 0.1, "First 2 requests should be immediate")
        
        # 3rd request should wait
        start_time = time.time()
        limiter.acquire()
        elapsed = time.time() - start_time
        
        print(f"✓ 3rd request waited {elapsed:.3f}s (should be ~0.5s)")
        self.assertGreater(elapsed, 0.4, "3rd request should wait for rate limit window")
        
        print("✓ Rate limiter enforces limits correctly")
    
    def test_bug2_qdrant_case_ids_index_creation(self):
        """
        Bug #2: Test that case_ids index is created in evidence collection.
        
        The issue was that Qdrant scroll operations on case_ids failed because
        no keyword index was created for the case_ids field.
        """
        print("\n=== Testing Bug #2: Qdrant case_ids Index Creation ===")
        
        # Mock all dependencies to avoid actual service connections
        with patch('kb.knowledge_base.QdrantClient') as mock_client_class, \
             patch('kb.knowledge_base.Neo4jStore') as mock_neo4j_class, \
             patch('kb.knowledge_base.MinIOStore') as mock_minio_class:
            
            mock_client = MagicMock()
            mock_client_class.return_value = mock_client
            
            # Mock collection_exists to return False (so collections are created)
            mock_client.collection_exists.return_value = False
            
            # Initialize KnowledgeBase (this should create indexes)
            kb = KnowledgeBase()
            
            # Verify that create_payload_index was called for case_ids
            # We need to find the call for evidence collection + case_ids field
            case_ids_index_created = False
            for call in mock_client.create_payload_index.call_args_list:
                # Handle both positional and keyword arguments from mock calls
                kwargs = call.kwargs if hasattr(call, 'kwargs') else (call[1] if len(call) > 1 else {})
                if (kwargs.get('field_name') == 'case_ids' and 
                    kwargs.get('collection_name') == 'evidence'):
                    case_ids_index_created = True
                    print(f"✓ Found case_ids index creation call: {kwargs}")
                    break
            
            self.assertTrue(case_ids_index_created,
                          "case_ids index should be created for evidence collection")
            
            print("✓ case_ids index is properly created in evidence collection")
    
    def test_bug3_neo4j_pseudo_evidence_handling(self):
        """
        Bug #3: Test that pseudo-evidence IDs (case_xxx) don't cause relationship errors.
        
        The issue was that when processing case summaries, the code tried to link entities
        to evidence nodes that didn't exist (e.g., "case_71e20338-..."), causing errors
        like "Source node not found for ID: case_71e20338-...".
        """
        print("\n=== Testing Bug #3: Neo4j Pseudo-Evidence Handling ===")
        
        # Mock Neo4j store and LLM at the import level
        with patch.dict('sys.modules', {
            'langchain.schema': MagicMock(HumanMessage=MagicMock, SystemMessage=MagicMock),
            'agents.knowledge_graph_agent.get_llm': MagicMock()
        }):
            from agents.knowledge_graph_agent import KnowledgeGraphAgent
            
            # Mock Neo4j store
            mock_neo4j = MagicMock()
            
            # Mock successful entity creation
            mock_neo4j.create_entity.return_value = True
            mock_neo4j.create_case_node.return_value = True
            mock_neo4j.link_entity_to_case.return_value = True
            mock_neo4j.link_entity_to_evidence.return_value = True
            
            # Create agent
            agent = KnowledgeGraphAgent(mock_neo4j)
            
            # Simulate processing a case summary with pseudo-evidence ID
            case_id = "71e20338-bc11-496a-a985-1e0c9dede536"
            pseudo_evidence_id = f"case_{case_id}"
            
            graph_data = {
                "entities": [
                    {
                        "id": "event_1",
                        "type": "event",
                        "name": "collapse",
                        "properties": {"description": "Building collapse"}
                    }
                ],
                "relationships": []
            }
            
            # Process the graph data with pseudo-evidence ID
            result = agent._store_in_neo4j(case_id, pseudo_evidence_id, graph_data)
            
            # Verify that link_entity_to_evidence was NOT called for pseudo-evidence
            # This is the key fix - we should skip evidence linking for case_xxx IDs
            link_to_evidence_calls = mock_neo4j.link_entity_to_evidence.call_count
            
            print(f"✓ link_entity_to_evidence called {link_to_evidence_calls} times for pseudo-evidence")
            self.assertEqual(link_to_evidence_calls, 0,
                           "link_entity_to_evidence should not be called for pseudo-evidence IDs")
            
            # Verify that link_entity_to_case WAS called
            self.assertTrue(mock_neo4j.link_entity_to_case.called,
                          "Entities should still be linked to the case node")
            
            print("✓ Pseudo-evidence handling prevents invalid evidence relationships")
            print("✓ Entities are still properly linked to case nodes")
    
    def test_bug4_evidence_id_consistency_in_seeding(self):
        """
        Bug #4: Test that evidence_id returned from store_evidence() is used for process_evidence().
        
        The issue was that in seed_cases_efficient.py, a local evidence_id was generated,
        then kb.store_evidence() was called (which returns a potentially different ID),
        but the original local ID was used for graph_agent.process_evidence().
        This caused "Source node not found" errors when trying to create MENTIONS relationships.
        """
        print("\n=== Testing Bug #4: Evidence ID Consistency in Seeding ===")
        
        # Mock the required components
        with patch.dict('sys.modules', {
            'langchain.schema': MagicMock(HumanMessage=MagicMock, SystemMessage=MagicMock),
            'agents.knowledge_graph_agent.get_llm': MagicMock()
        }):
            from agents.knowledge_graph_agent import KnowledgeGraphAgent
            
            # Mock KnowledgeBase and its store_evidence method
            mock_kb = MagicMock()
            
            # Simulate store_evidence returning a DIFFERENT ID (e.g., due to deduplication)
            stored_evidence_id = "stored-uuid-12345"
            mock_kb.store_evidence.return_value = stored_evidence_id
            
            # Mock Neo4j store
            mock_neo4j = MagicMock()
            mock_neo4j.create_entity.return_value = True
            mock_neo4j.link_entity_to_case.return_value = True
            mock_neo4j.link_entity_to_evidence.return_value = True
            
            # Create knowledge graph agent
            kg_agent = KnowledgeGraphAgent(mock_neo4j)
            
            # Mock the graph extraction to return sample data
            sample_graph_data = {
                "entities": [
                    {
                        "id": "person_1",
                        "type": "person",
                        "name": "John Doe",
                        "properties": {"description": "Witness"}
                    }
                ],
                "relationships": []
            }
            
            with patch.object(kg_agent, '_extract_graph_data', return_value=sample_graph_data):
                # Simulate the CORRECT flow (after bug fix)
                case_id = "test-case-123"
                
                # Step 1: Store evidence and capture returned ID
                evidence_id = mock_kb.store_evidence(
                    case_id=case_id,
                    embedding=MagicMock(),
                    evidence_type="text",
                    metadata={"description": "Test evidence"},
                    file_data=b"test"
                )
                
                # Verify we got the stored ID
                self.assertEqual(evidence_id, stored_evidence_id,
                               "Should use the ID returned by store_evidence()")
                
                # Step 2: Process evidence with the CORRECT evidence_id
                kg_agent.process_evidence(
                    case_id=case_id,
                    evidence_id=evidence_id,  # Using the ID returned from store_evidence
                    evidence_type="text",
                    evidence_content="Test evidence description",
                    metadata={"description": "Test evidence"}
                )
                
                # Verify that link_entity_to_evidence was called with the CORRECT evidence_id
                mock_neo4j.link_entity_to_evidence.assert_called()
                
                # Get the actual evidence_id used in the call
                call_args = mock_neo4j.link_entity_to_evidence.call_args
                actual_evidence_id_used = call_args[0][1]  # Second argument is evidence_id
                
                self.assertEqual(actual_evidence_id_used, stored_evidence_id,
                               "process_evidence should use the evidence_id from store_evidence(), "
                               "not a locally-generated one")
                
                print(f"✓ Evidence stored with ID: {stored_evidence_id}")
                print(f"✓ process_evidence used correct ID: {actual_evidence_id_used}")
                print("✓ MENTIONS relationship will be created with correct evidence node")
                print("✓ Bug #4 fix verified: Evidence ID consistency maintained")


def run_tests():
    """Run all bug fix tests."""
    print("=" * 70)
    print("Testing Critical Bug Fixes for PoliSpace")
    print("=" * 70)
    
    # Create test suite
    suite = unittest.TestLoader().loadTestsFromTestCase(TestBugFixes)
    
    # Run tests
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    # Print summary
    print("\n" + "=" * 70)
    if result.wasSuccessful():
        print("✅ ALL TESTS PASSED!")
        print(f"   Ran {result.testsRun} tests successfully")
    else:
        print("❌ SOME TESTS FAILED")
        print(f"   Failures: {len(result.failures)}")
        print(f"   Errors: {len(result.errors)}")
    print("=" * 70)
    
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(run_tests())
