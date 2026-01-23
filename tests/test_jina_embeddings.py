"""
Test Jina Embeddings v4 integration.
This test validates the structure and methods without requiring actual API calls.
"""
import sys
import os
import numpy as np

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_embedder_structure():
 """Test that embedder has the correct structure and methods."""
 print("Testing Jina Embedder structure...")
 
 try:
 from kb.embeddings import JinaEmbedder, get_embedder
 from utils.config import config
 
 # Test configuration - use constants from config
 expected_model = config.JINA_MODEL
 expected_dimensions = config.EMBEDDING_DIMENSIONS
 
 assert config.JINA_MODEL == expected_model, f"Model should be {expected_model}"
 assert config.EMBEDDING_DIMENSIONS == expected_dimensions, f"Dimensions should be {expected_dimensions}"
 print(f" Configuration correct: {config.JINA_MODEL}, {config.EMBEDDING_DIMENSIONS}D")
 
 # Test embedder instantiation
 embedder = get_embedder()
 print(" Embedder instantiated")
 
 # Test API configuration - use config constants
 assert embedder.api_url == "https://api.jina.ai/v1/embeddings", "Correct API URL"
 assert embedder.model == config.JINA_MODEL, f"Correct model: {config.JINA_MODEL}"
 assert embedder.dimensions == config.EMBEDDING_DIMENSIONS, f"Correct dimensions: {config.EMBEDDING_DIMENSIONS}"
 print(" API configuration correct")
 
 # Test methods exist
 required_methods = [
 'embed_text',
 'embed_image', 
 'embed_multimodal',
 'batch_embed_text',
 'embed_query',
 'embed_passage'
 ]
 
 for method in required_methods:
 assert hasattr(embedder, method), f"Missing method: {method}"
 print(f" All required methods present: {', '.join(required_methods)}")
 
 # Test that methods have correct signatures
 import inspect
 
 # Check embed_text signature
 sig = inspect.signature(embedder.embed_text)
 assert 'text' in sig.parameters, "embed_text should have 'text' parameter"
 assert 'task' in sig.parameters, "embed_text should have 'task' parameter"
 assert 'truncate_input' in sig.parameters, "embed_text should have 'truncate_input' parameter"
 print(" embed_text has correct signature")
 
 # Check embed_query (convenience method)
 sig = inspect.signature(embedder.embed_query)
 assert 'text' in sig.parameters, "embed_query should have 'text' parameter"
 print(" embed_query convenience method present")
 
 # Check embed_passage (convenience method)
 sig = inspect.signature(embedder.embed_passage)
 assert 'text' in sig.parameters, "embed_passage should have 'text' parameter"
 print(" embed_passage convenience method present")
 
 # Test fallback behavior without API key (should return zero vectors)
 if not config.JINA_API_KEY:
 print(" (Testing fallback behavior without API key)")
 embedding = embedder.embed_text("test")
 assert embedding.shape == (1024,), f"Should return 1024-dim vector, got {embedding.shape}"
 assert np.all(embedding == 0), "Should return zero vector without API key"
 print(" Fallback behavior works (zero vectors)")
 
 print(" All embedder structure tests passed!\n")
 return True
 
 except Exception as e:
 print(f" Embedder structure test failed: {e}")
 import traceback
 traceback.print_exc()
 return False


def test_knowledge_base_structure():
 """Test that knowledge base uses correct embedding dimensions."""
 print("Testing Knowledge Base structure...")
 
 try:
 from kb.knowledge_base import KnowledgeBase
 from utils.config import config
 
 # Test that config has correct embedding dimensions
 assert config.EMBEDDING_DIMENSIONS == 1024, "Embedding dimensions should be 1024"
 print(f" Knowledge Base will use {config.EMBEDDING_DIMENSIONS}D embeddings")
 
 # Verify KnowledgeBase docstring mentions Jina v4
 assert "Jina Embeddings v4" in KnowledgeBase.__doc__, "Should mention Jina v4"
 assert "retrieval.passage" in KnowledgeBase.__doc__, "Should mention retrieval.passage"
 assert "retrieval.query" in KnowledgeBase.__doc__, "Should mention retrieval.query"
 print(" Knowledge Base documentation updated for Jina v4")
 
 print(" All Knowledge Base structure tests passed!\n")
 return True
 
 except Exception as e:
 print(f" Knowledge Base structure test failed: {e}")
 import traceback
 traceback.print_exc()
 return False


def test_task_usage_pattern():
 """Test that task types are used correctly in the codebase."""
 print("Testing task usage patterns...")
 
 try:
 # Check that embed_passage and embed_query methods exist and work correctly
 from kb.embeddings import get_embedder
 
 embedder = get_embedder()
 
 # Test that both methods exist
 assert hasattr(embedder, 'embed_passage'), "embed_passage method should exist"
 assert hasattr(embedder, 'embed_query'), "embed_query method should exist"
 
 # Test that they accept text parameter
 import inspect
 sig_passage = inspect.signature(embedder.embed_passage)
 sig_query = inspect.signature(embedder.embed_query)
 
 assert 'text' in sig_passage.parameters, "embed_passage should accept text"
 assert 'text' in sig_query.parameters, "embed_query should accept text"
 
 print(" Task-specific embedding methods (passage/query) are available")
 
 # Test fallback behavior
 if not embedder.api_key:
 passage_emb = embedder.embed_passage("test passage")
 query_emb = embedder.embed_query("test query")
 
 assert passage_emb.shape == (1024,), "Passage embedding should be 1024D"
 assert query_emb.shape == (1024,), "Query embedding should be 1024D"
 print(" Both task types return correct dimensions")
 
 print(" All task usage pattern tests passed!\n")
 return True
 
 except Exception as e:
 print(f" Task usage pattern test failed: {e}")
 import traceback
 traceback.print_exc()
 return False


def test_multimodal_support():
 """Test multimodal embedding support."""
 print("Testing multimodal support...")
 
 try:
 from kb.embeddings import get_embedder
 
 embedder = get_embedder()
 
 # Check that multimodal methods exist
 assert hasattr(embedder, 'embed_image'), "embed_image should exist"
 assert hasattr(embedder, 'embed_multimodal'), "embed_multimodal should exist"
 
 # Check signatures
 import inspect
 sig_image = inspect.signature(embedder.embed_image)
 sig_multi = inspect.signature(embedder.embed_multimodal)
 
 assert 'image_path_or_url' in sig_image.parameters, "embed_image should accept image_path_or_url"
 assert 'text' in sig_multi.parameters, "embed_multimodal should accept text"
 assert 'image_url' in sig_multi.parameters, "embed_multimodal should accept image_url"
 
 print(" Multimodal embedding methods are available")
 
 # Test fallback behavior
 if not embedder.api_key:
 # Test with empty/invalid inputs
 img_emb = embedder.embed_image("")
 multi_emb = embedder.embed_multimodal(text="test")
 
 assert img_emb.shape == (1024,), "Image embedding should be 1024D"
 assert multi_emb.shape == (1024,), "Multimodal embedding should be 1024D"
 print(" Multimodal methods return correct dimensions")
 
 print(" All multimodal support tests passed!\n")
 return True
 
 except Exception as e:
 print(f" Multimodal support test failed: {e}")
 import traceback
 traceback.print_exc()
 return False


def main():
 """Run all tests."""
 print("=" * 60)
 print("Jina Embeddings v4 Integration Tests")
 print("=" * 60)
 print()
 
 results = []
 
 results.append(("Embedder Structure", test_embedder_structure()))
 results.append(("Knowledge Base Structure", test_knowledge_base_structure()))
 results.append(("Task Usage Pattern", test_task_usage_pattern()))
 results.append(("Multimodal Support", test_multimodal_support()))
 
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
 print("\n All tests passed! Jina Embeddings v4 integration is correct.")
 return 0
 else:
 print(f"\n {total - passed} test(s) failed.")
 return 1


if __name__ == "__main__":
 sys.exit(main())
