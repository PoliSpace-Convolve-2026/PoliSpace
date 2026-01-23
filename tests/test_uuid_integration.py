"""Integration test for UUID-based evidence storage with mocked Qdrant and Neo4j."""
import sys
import os
import uuid
import hashlib
import numpy as np

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class MockQdrantClient:
    """Mock Qdrant client for testing."""
    
    def __init__(self):
        self.collections = {}
        self.points = {}
    
    def collection_exists(self, collection_name):
        return collection_name in self.collections
    
    def create_collection(self, collection_name, vectors_config):
        self.collections[collection_name] = {
            "vectors_config": vectors_config,
            "points": {}
        }
    
    def create_payload_index(self, collection_name, field_name, field_schema):
        pass
    
    def upsert(self, collection_name, points):
        """Store points in mock storage."""
        if collection_name not in self.collections:
            self.collections[collection_name] = {"points": {}}
        
        for point in points:
            point_id = point.id
            # Validate point ID format (UUID or integer)
            try:
                if isinstance(point_id, str):
                    # Try to parse as UUID
                    uuid.UUID(point_id)
                elif not isinstance(point_id, int):
                    raise ValueError(f"Invalid point ID type: {type(point_id)}")
            except ValueError as e:
                raise ValueError(f"Invalid point ID format: {point_id}") from e
            
            self.collections[collection_name]["points"][point_id] = {
                "id": point_id,
                "vector": point.vector,
                "payload": point.payload
            }
    
    def retrieve(self, collection_name, ids, with_vectors=False):
        """Retrieve points by IDs."""
        if collection_name not in self.collections:
            return []
        
        results = []
        for point_id in ids:
            if point_id in self.collections[collection_name]["points"]:
                point = self.collections[collection_name]["points"][point_id]
                
                # Create a mock result object
                class MockResult:
                    def __init__(self, point_data):
                        self.id = point_data["id"]
                        self.payload = point_data["payload"]
                        if with_vectors:
                            self.vector = point_data["vector"]
                
                results.append(MockResult(point))
        
        return results
    
    def set_payload(self, collection_name, payload, points):
        """Update payload for points."""
        if collection_name not in self.collections:
            return
        
        for point_id in points:
            if point_id in self.collections[collection_name]["points"]:
                self.collections[collection_name]["points"][point_id]["payload"].update(payload)


class MockNeo4jStore:
    """Mock Neo4j store for testing."""
    
    def __init__(self):
        self.evidence = {}
        self.case_links = {}
    
    def find_evidence_by_hash(self, content_hash):
        """Find evidence by content hash."""
        for evidence_id, evidence_data in self.evidence.items():
            if evidence_data.get("content_hash") == content_hash:
                return evidence_id
        return None
    
    def store_evidence_file(self, evidence_id, case_id, evidence_type, file_data, metadata):
        """Store evidence file."""
        self.evidence[evidence_id] = {
            "evidence_id": evidence_id,
            "case_id": case_id,
            "evidence_type": evidence_type,
            "file_data": file_data,
            "metadata": metadata,
            "content_hash": metadata.get("content_hash")
        }
        return True
    
    def link_evidence_to_case(self, evidence_id, case_id):
        """Link evidence to case."""
        if case_id not in self.case_links:
            self.case_links[case_id] = []
        if evidence_id not in self.case_links[case_id]:
            self.case_links[case_id].append(evidence_id)
        return True


def test_uuid_evidence_storage():
    """Test UUID-based evidence storage with mocked backends."""
    print("Testing UUID-based evidence storage integration...")
    
    # Create mock clients
    mock_qdrant = MockQdrantClient()
    mock_neo4j = MockNeo4jStore()
    
    # Test data
    case_id = str(uuid.uuid4())
    evidence_content = "This is test evidence content"
    embedding = np.random.rand(1024)
    
    # Compute content hash
    content_hash = hashlib.sha256(evidence_content.encode('utf-8')).hexdigest()
    
    print(f"\n1. First storage - should create new evidence")
    print(f"   Case ID: {case_id}")
    print(f"   Content hash: {content_hash[:16]}...")
    
    # Check if evidence already exists (should be None)
    existing_id = mock_neo4j.find_evidence_by_hash(content_hash)
    assert existing_id is None, "Evidence should not exist yet"
    print("   ✓ Evidence does not exist yet")
    
    # Generate new UUID for evidence
    evidence_id = str(uuid.uuid4())
    print(f"   Generated UUID: {evidence_id}")
    
    # Validate UUID format
    try:
        uuid.UUID(evidence_id)
        print("   ✓ UUID format is valid")
    except ValueError:
        raise AssertionError("UUID format is invalid")
    
    # Create mock collection
    from qdrant_client.models import Distance, VectorParams, PointStruct
    
    mock_qdrant.create_collection(
        collection_name="evidence",
        vectors_config=VectorParams(size=1024, distance=Distance.COSINE)
    )
    
    # Store in Qdrant
    metadata = {
        "case_ids": [case_id],
        "evidence_id": evidence_id,
        "evidence_type": "text",
        "content_hash": content_hash,
        "description": evidence_content
    }
    
    mock_qdrant.upsert(
        collection_name="evidence",
        points=[PointStruct(id=evidence_id, vector=embedding.tolist(), payload=metadata)]
    )
    print("   ✓ Stored in Qdrant with UUID point ID")
    
    # Store in Neo4j
    neo4j_metadata = {
        "description": evidence_content,
        "content_hash": content_hash
    }
    
    mock_neo4j.store_evidence_file(
        evidence_id=evidence_id,
        case_id=case_id,
        evidence_type="text",
        file_data=evidence_content.encode('utf-8'),
        metadata=neo4j_metadata
    )
    print("   ✓ Stored in Neo4j with content hash")
    
    # Verify storage
    retrieved = mock_qdrant.retrieve(collection_name="evidence", ids=[evidence_id])
    assert len(retrieved) == 1, "Should retrieve one evidence"
    assert retrieved[0].id == evidence_id, "Evidence ID should match"
    assert retrieved[0].payload["content_hash"] == content_hash, "Content hash should match"
    print("   ✓ Retrieved from Qdrant successfully")
    
    print(f"\n2. Second storage of same content - should detect duplicate")
    
    # Try to store same content again
    existing_id = mock_neo4j.find_evidence_by_hash(content_hash)
    assert existing_id == evidence_id, f"Should find existing evidence: {evidence_id}"
    print(f"   ✓ Found existing evidence by hash: {existing_id}")
    
    # Update case reference
    new_case_id = str(uuid.uuid4())
    print(f"   Linking to new case: {new_case_id}")
    
    retrieved = mock_qdrant.retrieve(collection_name="evidence", ids=[existing_id])
    current_case_ids = retrieved[0].payload.get("case_ids", [])
    if new_case_id not in current_case_ids:
        current_case_ids.append(new_case_id)
        mock_qdrant.set_payload(
            collection_name="evidence",
            payload={"case_ids": current_case_ids},
            points=[existing_id]
        )
    print("   ✓ Updated case reference in Qdrant")
    
    mock_neo4j.link_evidence_to_case(existing_id, new_case_id)
    print("   ✓ Linked evidence to new case in Neo4j")
    
    # Verify deduplication
    retrieved = mock_qdrant.retrieve(collection_name="evidence", ids=[existing_id])
    assert new_case_id in retrieved[0].payload["case_ids"], "New case should be in case_ids"
    assert len(retrieved[0].payload["case_ids"]) == 2, "Should have 2 cases"
    print(f"   ✓ Evidence linked to {len(retrieved[0].payload['case_ids'])} cases")
    
    print(f"\n3. Test invalid point ID format (old hash-based)")
    
    # Try to store with old format (should fail)
    old_format_id = f"evidence_{content_hash[:16]}"
    print(f"   Old format ID: {old_format_id}")
    
    try:
        mock_qdrant.upsert(
            collection_name="evidence",
            points=[PointStruct(id=old_format_id, vector=embedding.tolist(), payload=metadata)]
        )
        raise AssertionError("Should have failed with invalid point ID format")
    except ValueError as e:
        print(f"   ✓ Correctly rejected invalid format: {e}")
    
    print("\n✅ All integration tests passed!")
    return True


def main():
    """Run integration test."""
    print("=" * 60)
    print("UUID-based Evidence Storage Integration Test")
    print("=" * 60 + "\n")
    
    try:
        test_uuid_evidence_storage()
        return 0
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit(main())
