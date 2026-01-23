"""Test script for validating the case matching system enhancements."""
import sys
import os
import logging

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def test_imports():
    """Test that all new modules can be imported."""
    logger.info("Testing imports...")
    
    try:
        from utils.llm_factory import get_llm, get_fast_llm, get_thoughtful_llm
        logger.info("✓ LLM factory imports successful")
    except Exception as e:
        logger.error(f"✗ LLM factory import failed: {e}")
        return False
    
    try:
        from kb.sinkhorn import sinkhorn_similarity, sinkhorn_distance, compute_cost_matrix
        logger.info("✓ Sinkhorn algorithm imports successful")
    except Exception as e:
        logger.error(f"✗ Sinkhorn import failed: {e}")
        return False
    
    try:
        from kb.knowledge_base import KnowledgeBase
        logger.info("✓ KnowledgeBase import successful")
    except Exception as e:
        logger.error(f"✗ KnowledgeBase import failed: {e}")
        return False
    
    return True


def test_sinkhorn_algorithm():
    """Test the Sinkhorn algorithm with sample embeddings."""
    logger.info("\nTesting Sinkhorn algorithm...")
    
    try:
        import numpy as np
        from kb.sinkhorn import sinkhorn_similarity, sinkhorn_distance, compute_cost_matrix
        
        # Create sample embeddings (3 vectors of dimension 4)
        embeddings_a = np.random.rand(3, 4)
        embeddings_b = np.random.rand(4, 4)
        
        # Normalize embeddings
        embeddings_a = embeddings_a / np.linalg.norm(embeddings_a, axis=1, keepdims=True)
        embeddings_b = embeddings_b / np.linalg.norm(embeddings_b, axis=1, keepdims=True)
        
        # Test cost matrix computation
        cost_matrix = compute_cost_matrix(embeddings_a, embeddings_b)
        assert cost_matrix.shape == (3, 4), "Cost matrix has wrong shape"
        logger.info(f"✓ Cost matrix computed: shape {cost_matrix.shape}")
        
        # Test Sinkhorn distance
        distance = sinkhorn_distance(embeddings_a, embeddings_b, epsilon=0.05)
        assert 0 <= distance <= 2.0, f"Distance out of range: {distance}"
        logger.info(f"✓ Sinkhorn distance: {distance:.4f}")
        
        # Test Sinkhorn similarity
        similarity = sinkhorn_similarity(embeddings_a, embeddings_b, epsilon=0.05)
        assert 0 <= similarity <= 1.0, f"Similarity out of range: {similarity}"
        logger.info(f"✓ Sinkhorn similarity: {similarity:.4f}")
        
        # Test with identical embeddings (should have high similarity)
        same_embeddings = np.random.rand(3, 4)
        same_embeddings = same_embeddings / np.linalg.norm(same_embeddings, axis=1, keepdims=True)
        similarity_same = sinkhorn_similarity(same_embeddings, same_embeddings, epsilon=0.05)
        logger.info(f"✓ Self-similarity (should be ~1.0): {similarity_same:.4f}")
        
        return True
        
    except Exception as e:
        logger.error(f"✗ Sinkhorn algorithm test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_llm_factory():
    """Test LLM factory (without making actual API calls)."""
    logger.info("\nTesting LLM factory...")
    
    try:
        from utils.llm_factory import get_llm
        from utils.config import config
        
        # Test that factory can create LLM instances (won't make API calls)
        logger.info(f"Current LLM provider: {config.LLM_PROVIDER}")
        logger.info(f"Fast model: {config.FAST_MODEL}")
        logger.info(f"Thoughtful model: {config.THOUGHTFUL_MODEL}")
        
        # Note: We can't actually instantiate without API keys
        logger.info("✓ LLM factory configuration loaded successfully")
        
        return True
        
    except Exception as e:
        logger.error(f"✗ LLM factory test failed: {e}")
        return False


def test_config():
    """Test configuration."""
    logger.info("\nTesting configuration...")
    
    try:
        from utils.config import config
        
        # Check Sinkhorn parameters
        assert hasattr(config, 'SINKHORN_EPSILON'), "Missing SINKHORN_EPSILON"
        assert hasattr(config, 'SINKHORN_MAX_ITER'), "Missing SINKHORN_MAX_ITER"
        logger.info(f"✓ Sinkhorn epsilon: {config.SINKHORN_EPSILON}")
        logger.info(f"✓ Sinkhorn max iterations: {config.SINKHORN_MAX_ITER}")
        
        # Check LLM provider
        assert hasattr(config, 'LLM_PROVIDER'), "Missing LLM_PROVIDER"
        logger.info(f"✓ LLM provider: {config.LLM_PROVIDER}")
        
        return True
        
    except Exception as e:
        logger.error(f"✗ Configuration test failed: {e}")
        return False


def main():
    """Run all tests."""
    logger.info("="*60)
    logger.info("PoliSpace Enhancement Tests")
    logger.info("="*60)
    
    results = {
        "Imports": test_imports(),
        "Configuration": test_config(),
        "Sinkhorn Algorithm": test_sinkhorn_algorithm(),
        "LLM Factory": test_llm_factory(),
    }
    
    logger.info("\n" + "="*60)
    logger.info("Test Results Summary")
    logger.info("="*60)
    
    for test_name, passed in results.items():
        status = "✓ PASSED" if passed else "✗ FAILED"
        logger.info(f"{test_name}: {status}")
    
    all_passed = all(results.values())
    
    if all_passed:
        logger.info("\n✅ All tests passed!")
        return 0
    else:
        logger.error("\n❌ Some tests failed!")
        return 1


if __name__ == "__main__":
    sys.exit(main())
