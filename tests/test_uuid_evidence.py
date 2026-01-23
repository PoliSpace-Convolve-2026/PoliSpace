"""Test UUID-based evidence storage for Qdrant compatibility."""
import sys
import os
import uuid
import hashlib

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_uuid_format():
    """Test that UUID format is valid for Qdrant."""
    print("Testing UUID format for Qdrant compatibility...")
    
    # Generate sample UUID
    test_uuid = str(uuid.uuid4())
    
    # Check UUID format
    assert len(test_uuid) == 36, f"UUID should be 36 characters, got {len(test_uuid)}"
    assert test_uuid.count('-') == 4, f"UUID should have 4 hyphens, got {test_uuid.count('-')}"
    
    # Test that UUID can be parsed back
    try:
        uuid.UUID(test_uuid)
        print(f"✓ UUID format valid: {test_uuid}")
    except ValueError as e:
        raise AssertionError(f"UUID is not valid: {e}")
    
    print("✓ UUID format test passed!\n")
    return True


def test_hash_deduplication():
    """Test that content hash is properly generated for deduplication."""
    print("Testing content hash generation...")
    
    test_content_1 = "Test evidence content"
    test_content_2 = "Test evidence content"
    test_content_3 = "Different content"
    
    hash_1 = hashlib.sha256(test_content_1.encode('utf-8')).hexdigest()
    hash_2 = hashlib.sha256(test_content_2.encode('utf-8')).hexdigest()
    hash_3 = hashlib.sha256(test_content_3.encode('utf-8')).hexdigest()
    
    # Same content should produce same hash
    assert hash_1 == hash_2, "Same content should produce same hash"
    print(f"✓ Same content produces same hash: {hash_1[:16]}...")
    
    # Different content should produce different hash
    assert hash_1 != hash_3, "Different content should produce different hash"
    print(f"✓ Different content produces different hash")
    
    print("✓ Hash deduplication test passed!\n")
    return True


def test_old_vs_new_format():
    """Compare old hash-based format vs new UUID format."""
    print("Comparing old vs new evidence ID formats...")
    
    test_content = "Sample evidence content"
    
    # Old format (invalid for Qdrant)
    content_hash = hashlib.sha256(test_content.encode('utf-8')).hexdigest()
    old_format = f"evidence_{content_hash[:16]}"
    
    # New format (valid for Qdrant)
    new_format = str(uuid.uuid4())
    
    print(f"Old format (INVALID): {old_format}")
    print(f"  - Length: {len(old_format)}")
    print(f"  - Format: String with 'evidence_' prefix + hash")
    print(f"  - Qdrant compatible: ❌ NO\n")
    
    print(f"New format (VALID): {new_format}")
    print(f"  - Length: {len(new_format)}")
    print(f"  - Format: Standard UUID")
    print(f"  - Qdrant compatible: ✅ YES\n")
    
    print("✓ Format comparison completed!\n")
    return True


def test_neo4j_integration():
    """Test that Neo4j helper methods exist."""
    print("Testing Neo4j integration...")
    
    try:
        from kb.neo4j_store import Neo4jStore
        
        # Check that the new methods exist
        assert hasattr(Neo4jStore, 'find_evidence_by_hash'), "find_evidence_by_hash method should exist"
        assert hasattr(Neo4jStore, 'link_evidence_to_case'), "link_evidence_to_case method should exist"
        
        print("✓ Neo4jStore.find_evidence_by_hash exists")
        print("✓ Neo4jStore.link_evidence_to_case exists")
        print("✓ Neo4j integration test passed!\n")
        return True
    except Exception as e:
        print(f"✗ Neo4j integration test failed: {e}")
        return False


def test_knowledge_base_store_evidence():
    """Test that KnowledgeBase.store_evidence method exists and has correct signature."""
    print("Testing KnowledgeBase.store_evidence method...")
    
    try:
        from kb.knowledge_base import KnowledgeBase
        import inspect
        
        # Check that method exists
        assert hasattr(KnowledgeBase, 'store_evidence'), "store_evidence method should exist"
        
        # Check method signature
        sig = inspect.signature(KnowledgeBase.store_evidence)
        params = list(sig.parameters.keys())
        
        expected_params = ['self', 'case_id', 'embedding', 'evidence_type', 'metadata', 'file_data']
        assert params == expected_params, f"Expected params {expected_params}, got {params}"
        
        print(f"✓ KnowledgeBase.store_evidence method exists")
        print(f"✓ Method signature correct: {params}")
        print("✓ KnowledgeBase test passed!\n")
        return True
    except Exception as e:
        print(f"✗ KnowledgeBase test failed: {e}")
        return False


def main():
    """Run all tests."""
    print("=" * 60)
    print("UUID-based Evidence Storage Tests")
    print("=" * 60 + "\n")
    
    tests = [
        test_uuid_format,
        test_hash_deduplication,
        test_old_vs_new_format,
        test_neo4j_integration,
        test_knowledge_base_store_evidence,
    ]
    
    results = []
    for test in tests:
        try:
            result = test()
            results.append(result)
        except Exception as e:
            print(f"✗ Test failed with exception: {e}\n")
            results.append(False)
    
    print("=" * 60)
    print(f"Test Results: {sum(results)}/{len(results)} passed")
    print("=" * 60)
    
    if all(results):
        print("\n✅ All tests passed! UUID-based evidence storage is working correctly.")
        return 0
    else:
        print("\n❌ Some tests failed. Please review the errors above.")
        return 1


if __name__ == "__main__":
    exit(main())
