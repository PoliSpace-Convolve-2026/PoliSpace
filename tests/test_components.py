"""
Quick test to verify PoliSpace components work correctly.
This test does NOT require Qdrant or OpenAI to be configured.
"""
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def test_imports():
 """Test that all modules can be imported."""
 print("Testing imports...")
 
 try:
 from utils.config import config
 print(" Config imported")
 except Exception as e:
 print(f" Config import failed: {e}")
 return False
 
 try:
 from utils.state import EmergencyState, UrgencyLevel, Role
 print(" State module imported")
 except Exception as e:
 print(f" State import failed: {e}")
 return False
 
 try:
 from kb.embeddings import JinaEmbedder
 print(" Embeddings module imported")
 except Exception as e:
 print(f" Embeddings import failed: {e}")
 return False
 
 try:
 from agents.base_agent import BaseAgent
 print(" Base agent imported")
 except Exception as e:
 print(f" Base agent import failed: {e}")
 return False
 
 print(" All imports successful!\n")
 return True


def test_embeddings():
 """Test embedding generation."""
 print("Testing embeddings...")
 
 try:
 from kb.embeddings import get_embedder
 
 embedder = get_embedder()
 print(" Embedder initialized")
 
 # Test text embedding
 text = "Emergency medical situation"
 embedding = embedder.embed_text(text)
 
 if embedding.shape[0] == 1024:
 print(f" Text embedding generated (shape: {embedding.shape})")
 else:
 print(f" Wrong embedding dimension: {embedding.shape}")
 return False
 
 # Test batch embedding
 texts = ["Fire emergency", "Crime in progress", "Traffic accident"]
 embeddings = embedder.batch_embed_text(texts)
 
 if embeddings.shape == (3, 1024):
 print(f" Batch embeddings generated (shape: {embeddings.shape})")
 else:
 print(f" Wrong batch embedding shape: {embeddings.shape}")
 return False
 
 print(" All embedding tests passed!\n")
 return True
 
 except Exception as e:
 print(f" Embedding test failed: {e}")
 import traceback
 traceback.print_exc()
 return False


def test_state_schema():
 """Test state schema."""
 print("Testing state schema...")
 
 try:
 from utils.state import EmergencyState, UrgencyLevel, EmergencyType, Role
 
 # Create a test state
 state: EmergencyState = {
 "case_id": "test-123",
 "timestamp": "2026-01-15T10:00:00",
 "emergency_type": EmergencyType.MEDICAL,
 "urgency_level": UrgencyLevel.HIGH,
 "messages": [],
 "actions_taken": [],
 }
 
 print(f" State created with case_id: {state['case_id']}")
 print(f" Emergency type: {state['emergency_type']}")
 print(f" Urgency level: {state['urgency_level']}")
 
 # Test role constants
 roles = [Role.SUPERINTENDENT, Role.DETECTIVE, Role.CONSTABLE]
 print(f" Roles available: {len(roles)}")
 
 print(" All state schema tests passed!\n")
 return True
 
 except Exception as e:
 print(f" State schema test failed: {e}")
 import traceback
 traceback.print_exc()
 return False


def test_agent_structure():
 """Test agent structure (without KB or LLM)."""
 print("Testing agent structure...")
 
 try:
 from agents.base_agent import BaseAgent
 from utils.state import EmergencyState
 
 # Mock KB
 class MockKB:
 pass
 
 # Create a simple test agent
 class TestAgent(BaseAgent):
 def process(self, state: EmergencyState) -> EmergencyState:
 state["current_agent"] = self.name
 return state
 
 kb = MockKB()
 agent = TestAgent("TestAgent", kb)
 
 print(f" Test agent created: {agent.name}")
 
 # Test processing
 state: EmergencyState = {
 "case_id": "test-456",
 "messages": []
 }
 
 result = agent.process(state)
 
 if result["current_agent"] == "TestAgent":
 print(" Agent processing works")
 else:
 print(" Agent processing failed")
 return False
 
 print(" All agent structure tests passed!\n")
 return True
 
 except Exception as e:
 print(f" Agent structure test failed: {e}")
 import traceback
 traceback.print_exc()
 return False


def main():
 """Run all tests."""
 print("=" * 60)
 print("PoliSpace Component Tests")
 print("=" * 60)
 print()
 
 results = []
 
 results.append(("Imports", test_imports()))
 results.append(("Embeddings", test_embeddings()))
 results.append(("State Schema", test_state_schema()))
 results.append(("Agent Structure", test_agent_structure()))
 
 print("=" * 60)
 print("Test Results Summary")
 print("=" * 60)
 
 for name, passed in results:
 status = " PASSED" if passed else " FAILED"
 print(f"{name:20s} {status}")
 
 print()
 
 total = len(results)
 passed = sum(1 for _, p in results if p)
 
 print(f"Total: {passed}/{total} tests passed")
 
 if passed == total:
 print("\n All tests passed! PoliSpace components are working correctly.")
 return 0
 else:
 print(f"\n {total - passed} test(s) failed.")
 return 1


if __name__ == "__main__":
 sys.exit(main())
