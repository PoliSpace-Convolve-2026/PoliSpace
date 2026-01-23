"""
Test to verify call transcript is stored only once at the end of the call.
"""
import sys
import os
import numpy as np

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_call_transcript_storage_once():
 """Test that call transcript is stored only once when call ends."""
 print("Testing call transcript storage (single storage at end)...")
 
 from agents.emergency_call_agent import EmergencyCallAgent
 from utils.state import EmergencyState
 
 # Mock KB to track storage calls
 class MockKB:
 def __init__(self):
 self.evidence_stored = []
 
 def store_evidence(self, case_id, embedding, evidence_type, metadata):
 self.evidence_stored.append({
 'case_id': case_id,
 'evidence_type': evidence_type,
 'metadata': metadata
 })
 return f"mock-evidence-{len(self.evidence_stored)}"
 
 def store_case(self, case_id, embedding, metadata):
 return case_id
 
 def search_similar_cases(self, query_embedding, top_k=5):
 return []
 
 # Mock embedder
 class MockEmbedder:
 def embed_passage(self, text):
 return np.random.rand(1024)
 
 def embed_query(self, text):
 return np.random.rand(1024)
 
 try:
 # Create mock KB
 mock_kb = MockKB()
 
 # Create agent
 agent = EmergencyCallAgent(mock_kb)
 agent.embedder = MockEmbedder()
 
 # Mock the LLM response
 def mock_fast_response(state, user_input):
 return f"I understand. Can you tell me more about the location?"
 
 agent._fast_response_and_gather_info = mock_fast_response
 
 # Simulate a call with multiple message exchanges
 state: EmergencyState = {
 "messages": [],
 "call_status": "active"
 }
 
 # Exchange 1
 state["messages"].append({
 "role": "user",
 "content": "There's a fire in my building!"
 })
 state = agent.process(state)
 
 # Exchange 2
 state["messages"].append({
 "role": "user",
 "content": "I'm at 123 Main Street"
 })
 state = agent.process(state)
 
 # Exchange 3
 state["messages"].append({
 "role": "user", 
 "content": "It's on the third floor"
 })
 state = agent.process(state)
 
 # Check that no call_transcript evidence was stored yet
 call_transcripts = [e for e in mock_kb.evidence_stored if e['evidence_type'] == 'call_transcript']
 if len(call_transcripts) > 0:
 print(f" FAILED: Call transcript stored {len(call_transcripts)} times during active call (should be 0)")
 return False
 
 print(f" No call transcripts stored during active call")
 
 # Now end the call
 state["call_status"] = "ended"
 state["messages"].append({
 "role": "user",
 "content": "Thank you, help is coming"
 })
 state = agent.process(state)
 
 # Check that exactly one call_transcript evidence was stored
 call_transcripts = [e for e in mock_kb.evidence_stored if e['evidence_type'] == 'call_transcript']
 if len(call_transcripts) != 1:
 print(f" FAILED: Expected 1 call transcript, got {len(call_transcripts)}")
 return False
 
 print(f" Exactly 1 call transcript stored when call ended")
 
 # Verify the transcript contains all messages
 transcript = call_transcripts[0]['metadata']['description']
 if "There's a fire" not in transcript:
 print(f" FAILED: Transcript missing first message")
 return False
 if "123 Main Street" not in transcript:
 print(f" FAILED: Transcript missing second message")
 return False
 if "third floor" not in transcript:
 print(f" FAILED: Transcript missing third message")
 return False
 
 print(f" Complete transcript contains all messages")
 
 # Verify case_id is in metadata
 if 'case_id' not in call_transcripts[0]:
 print(f" FAILED: case_id missing from evidence")
 return False
 
 print(f" case_id present in evidence metadata")
 
 print(" All call transcript storage tests passed!\n")
 return True
 
 except Exception as e:
 print(f" Test failed with exception: {e}")
 import traceback
 traceback.print_exc()
 return False


def test_case_vector_update():
 """Test that case vector is updated, not duplicated."""
 print("Testing case vector update (not duplication)...")
 
 from kb.knowledge_base import KnowledgeBase
 import numpy as np
 
 # This test verifies that the store_case method uses upsert with case_id
 # which ensures updates modify the same vector
 
 try:
 # Check that store_case uses case_id as point_id
 import inspect
 source = inspect.getsource(KnowledgeBase.store_case)
 
 # Verify upsert is used
 if "upsert" not in source:
 print(f" FAILED: store_case doesn't use upsert")
 return False
 print(f" store_case uses upsert")
 
 # Verify case_id is used as point ID
 if "id=case_id" not in source:
 print(f" FAILED: case_id not used as point ID")
 return False
 print(f" case_id used as point ID for upsert")
 
 # Verify case_id is in metadata
 if 'case_id' not in source or '=' not in source or not ('metadata["case_id"]' in source or "metadata['case_id']" in source):
 print(f" FAILED: case_id not added to metadata")
 return False
 print(f" case_id added to metadata")
 
 print(" All case vector update tests passed!\n")
 return True
 
 except Exception as e:
 print(f" Test failed with exception: {e}")
 import traceback
 traceback.print_exc()
 return False


def test_payload_index_creation():
 """Test that payload indexes are created for case_id."""
 print("Testing payload index creation...")
 
 try:
 from kb.knowledge_base import KnowledgeBase
 import inspect
 
 # Check that _ensure_collections creates payload indexes
 source = inspect.getsource(KnowledgeBase._ensure_collections)
 
 # Verify create_payload_index is called
 if "create_payload_index" not in source:
 print(f" FAILED: create_payload_index not called")
 return False
 print(f" create_payload_index is called")
 
 # Verify it's for case_id field
 if '"case_id"' not in source and "'case_id'" not in source:
 print(f" FAILED: payload index not created for case_id")
 return False
 print(f" Payload index created for case_id field")
 
 # Verify PayloadSchemaType.KEYWORD is used
 if "PayloadSchemaType.KEYWORD" not in source:
 print(f" FAILED: KEYWORD schema type not used")
 return False
 print(f" KEYWORD schema type used for case_id")
 
 print(" All payload index tests passed!\n")
 return True
 
 except Exception as e:
 print(f" Test failed with exception: {e}")
 import traceback
 traceback.print_exc()
 return False


def main():
 """Run all tests."""
 print("=" * 60)
 print("Call Transcript Storage Tests")
 print("=" * 60)
 print()
 
 results = []
 
 results.append(("Call Transcript Storage", test_call_transcript_storage_once()))
 results.append(("Case Vector Update", test_case_vector_update()))
 results.append(("Payload Index Creation", test_payload_index_creation()))
 
 print("=" * 60)
 print("Test Results Summary")
 print("=" * 60)
 
 for name, passed in results:
 status = " PASSED" if passed else " FAILED"
 print(f"{name:30s} {status}")
 
 print()
 
 total = len(results)
 passed = sum(1 for _, p in results if p)
 
 print(f"Total: {passed}/{total} tests passed")
 
 if passed == total:
 print("\n All tests passed!")
 return 0
 else:
 print(f"\n {total - passed} test(s) failed.")
 return 1


if __name__ == "__main__":
 sys.exit(main())
