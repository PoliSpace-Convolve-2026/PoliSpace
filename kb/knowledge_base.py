"""Knowledge Base implementation using Qdrant for multimodal data storage."""
import uuid
import logging
import hashlib
from typing import List, Dict, Any, Optional, Union
from datetime import datetime

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance, VectorParams, PointStruct, 
    Filter, FieldCondition, MatchValue, MatchAny,
    PayloadSchemaType
)
import numpy as np

from utils.config import config
from kb.neo4j_store import Neo4jStore
from kb.minio_store import MinIOStore
from kb.sinkhorn import sinkhorn_similarity, batch_sinkhorn_similarity

logger = logging.getLogger(__name__)


class KnowledgeBase:
    """
    Knowledge Base using Qdrant for storing and retrieving multimodal evidence.
    Uses Jina Embeddings v4 API to maintain all data in the same latent space.
    
    Key features:
    - Uses retrieval.passage task for storing evidence
    - Uses retrieval.query task for searching
    - 1024-dimensional embeddings with matryoshka
    - Automatic input truncation for context length
    - Enriched metadata storage
    """
    
    def __init__(self):
        """Initialize Qdrant client and collections."""
        self.client = self._initialize_client()
        self._ensure_collections()
        # Initialize Neo4j store for knowledge graph and file storage
        self.neo4j_store = Neo4jStore()
        # Initialize MinIO store for evidence file storage (new architecture)
        self.minio_store = MinIOStore()
        
    def _initialize_client(self) -> QdrantClient:
        """Initialize Qdrant client based on configuration."""
        if config.QDRANT_URL:
            # Use Qdrant Cloud
            return QdrantClient(
                url=config.QDRANT_URL,
                api_key=config.QDRANT_API_KEY,
            )
        else:
            # Use local Qdrant
            return QdrantClient(
                host=config.QDRANT_HOST,
                port=config.QDRANT_PORT,
            )
    
    def _ensure_collections(self):
        """Ensure all required collections exist with proper indexes."""
        # Jina Embeddings v4 with matryoshka are 1024-dimensional
        embedding_size = config.EMBEDDING_DIMENSIONS
        
        collections = [
            config.CASES_COLLECTION,
            config.EVIDENCE_COLLECTION,
            config.PROTOCOLS_COLLECTION,
            config.RESOURCES_COLLECTION,
            config.INVESTIGATIONS_COLLECTION,
        ]
        
        for collection_name in collections:
            if not self.client.collection_exists(collection_name):
                self.client.create_collection(
                    collection_name=collection_name,
                    vectors_config=VectorParams(
                        size=embedding_size,
                        distance=Distance.COSINE
                    )
                )
                logger.info(f"Created collection: {collection_name}")
            
            # Create payload index for case_id field to support filtering
            # This is needed for scroll operations with filters on case_id
            try:
                self.client.create_payload_index(
                    collection_name=collection_name,
                    field_name="case_id",
                    field_schema=PayloadSchemaType.KEYWORD
                )
                logger.info(f"Created payload index for case_id in {collection_name}")
            except Exception as e:
                # Index might already exist, which is fine
                if "already exists" not in str(e).lower():
                    logger.debug(f"Payload index for case_id in {collection_name}: {e}")
            
            # CRITICAL: Create payload index for case_ids field (array) in evidence collection
            # This fixes Bug #2: "Index required but not found for case_ids"
            # Evidence can be linked to multiple cases, so we store case_ids as an array
            if collection_name == config.EVIDENCE_COLLECTION:
                try:
                    self.client.create_payload_index(
                        collection_name=collection_name,
                        field_name="case_ids",
                        field_schema=PayloadSchemaType.KEYWORD
                    )
                    logger.info(f"Created payload index for case_ids in {collection_name}")
                except Exception as e:
                    # Index might already exist, which is fine
                    if "already exists" not in str(e).lower():
                        logger.debug(f"Payload index for case_ids in {collection_name}: {e}")
            
            # CRITICAL: Create payload index for situation_type field in protocols collection
            # This is needed for filtering protocols by emergency type during resource allocation
            if collection_name == config.PROTOCOLS_COLLECTION:
                try:
                    self.client.create_payload_index(
                        collection_name=collection_name,
                        field_name="situation_type",
                        field_schema=PayloadSchemaType.KEYWORD
                    )
                    logger.info(f"Created payload index for situation_type in {collection_name}")
                except Exception as e:
                    # Index might already exist, which is fine
                    if "already exists" not in str(e).lower():
                        logger.debug(f"Payload index for situation_type in {collection_name}: {e}")
    
    def store_case(self, case_id: str, embedding: np.ndarray, metadata: Dict[str, Any]) -> str:
        """
        Store a case with its embedding and metadata.
        Uses case_id as point_id to ensure updates modify the same vector.
        
        Args:
            case_id: Unique identifier for the case (UUID string format)
            embedding: Jina v4 embedding vector (retrieval.passage task)
            metadata: Case metadata (call transcript, location, type, etc.)
            
        Returns:
            Point ID (same as case_id)
            
        Note:
            case_id is a UUID string generated by uuid.uuid4(), which is a valid
            Qdrant point ID format. This ensures the same case updates the same
            vector point instead of creating multiple vectors.
        """
        # Check if case already exists
        existing_case = self.get_case_data(case_id)
        
        # Enrich metadata with additional tracking information
        metadata["case_id"] = case_id
        metadata["type"] = "case"
        metadata["embedding_model"] = "jina-embeddings-v4"
        metadata["embedding_task"] = "retrieval.passage"
        
        # Preserve created_at if updating, otherwise set it
        if existing_case and "created_at" in existing_case:
            metadata["created_at"] = existing_case["created_at"]
        else:
            metadata["created_at"] = datetime.now().isoformat()
        
        # Set updated_at for tracking
        metadata["updated_at"] = datetime.now().isoformat()
        
        # Use case_id as point_id to ensure updates go to the same vector
        # Qdrant accepts UUID strings as valid point IDs
        self.client.upsert(
            collection_name=config.CASES_COLLECTION,
            points=[
                PointStruct(
                    id=case_id,  # Use case_id directly as point_id
                    vector=embedding.tolist(),
                    payload=metadata
                )
            ]
        )
        
        action = "Updated" if existing_case else "Stored"
        logger.info(f"{action} case {case_id} in KB")
        return case_id
    
    def store_evidence(
        self, 
        case_id: str, 
        embedding: np.ndarray, 
        evidence_type: str,
        metadata: Dict[str, Any],
        file_data: Optional[bytes] = None
    ) -> str:
        """
        Store evidence with MinIO-first architecture for minimal redundancy.
        
        New Flow (MinIO-based):
        1. Data comes → MinIO (file storage)
        2. MinIO → Qdrant (embedding + reference)
        3. MinIO → Neo4j (graph relationship + reference)
        
        Args:
            case_id: Associated case ID
            embedding: Jina v4 embedding (text and image in same space, retrieval.passage task)
            evidence_type: Type of evidence (text, image, audio, video, document, call_transcript)
            metadata: Evidence metadata (minimal info for Qdrant)
            file_data: Optional binary file data to store in MinIO
            
        Returns:
            Evidence ID (UUID format, valid for Qdrant)
        """
        # Compute hash for evidence deduplication
        # Hash based on content for text/transcript or file data for other types
        if file_data:
            content_hash = hashlib.sha256(file_data).hexdigest()
        else:
            # For text evidence without file_data, hash the description
            description = metadata.get("description", "")
            content_hash = hashlib.sha256(description.encode('utf-8')).hexdigest()
        
        # Check if evidence with this content hash already exists in Neo4j
        existing_evidence_id = self.neo4j_store.find_evidence_by_hash(content_hash)
        
        if existing_evidence_id:
            logger.info(f"Evidence with hash {content_hash[:16]}...(truncated) already exists as {existing_evidence_id}, updating case reference")
            # Evidence exists, just update the case reference in Qdrant
            try:
                existing = self.client.retrieve(
                    collection_name=config.EVIDENCE_COLLECTION,
                    ids=[existing_evidence_id]
                )
                if existing and existing[0]:
                    # Update case_ids if needed
                    if case_id not in existing[0].payload.get("case_ids", []):
                        case_ids = existing[0].payload.get("case_ids", [])
                        case_ids.append(case_id)
                        # Update the point
                        self.client.set_payload(
                            collection_name=config.EVIDENCE_COLLECTION,
                            payload={"case_ids": case_ids},
                            points=[existing_evidence_id]
                        )
                    # Also update Neo4j relationship
                    self.neo4j_store.link_evidence_to_case(existing_evidence_id, case_id)
                    return existing_evidence_id
            except Exception as e:
                logger.debug(f"Evidence not found in Qdrant, but exists in Neo4j: {e}")
        
        # Generate new UUID for evidence (valid Qdrant point ID)
        evidence_id = str(uuid.uuid4())
        
        # Step 1: Store file in MinIO if provided
        minio_path = None
        if file_data or evidence_type in ["text", "call_transcript"]:
            # For text/transcript, store the description as file data
            if not file_data and evidence_type in ["text", "call_transcript"]:
                file_data = metadata.get("description", "").encode("utf-8")
            
            # Store in MinIO
            content_type = metadata.get("mime_type", "application/octet-stream")
            minio_metadata = {
                "description": metadata.get("description", ""),
                "source": metadata.get("source", "unknown"),
                "timestamp": metadata.get("timestamp", datetime.now().isoformat()),
                "content_hash": content_hash
            }
            
            minio_path = self.minio_store.store_evidence_file(
                evidence_id=evidence_id,
                file_data=file_data,
                content_type=content_type,
                metadata=minio_metadata
            )
            
            if not minio_path:
                logger.error(f"Failed to store evidence in MinIO, falling back to Neo4j")
                # Fallback to old method if MinIO fails
                minio_path = None
        
        # Step 2: Store minimal embedding metadata in Qdrant with MinIO reference
        qdrant_metadata = {
            "case_ids": [case_id],  # Support multiple cases referencing same evidence
            "evidence_id": evidence_id,
            "evidence_type": evidence_type,
            "content_hash": content_hash,
            "timestamp": datetime.now().isoformat(),
            "embedding_model": "jina-embeddings-v4",
            "embedding_task": "retrieval.passage",
            "source": metadata.get("source", "unknown"),
            "description": metadata.get("description", "")[:200],  # Store only summary
            "confidence": metadata.get("confidence", 1.0),
            "minio_path": minio_path,  # Reference to MinIO storage
            "storage_type": "minio" if minio_path else "none"
        }
        
        self.client.upsert(
            collection_name=config.EVIDENCE_COLLECTION,
            points=[
                PointStruct(
                    id=evidence_id,  # UUID format, valid for Qdrant
                    vector=embedding.tolist(),
                    payload=qdrant_metadata
                )
            ]
        )
        
        # Step 3: Store reference in Neo4j (no redundant file data)
        if minio_path:
            # New MinIO-based storage
            neo4j_metadata = {
                "description": metadata.get("description", ""),
                "summary": metadata.get("description", "")[:200],
                "file_name": metadata.get("file_name"),
                "mime_type": metadata.get("mime_type"),
                "timestamp": metadata.get("timestamp", datetime.now().isoformat()),
                "source": metadata.get("source", "unknown"),
                "content_hash": content_hash
            }
            
            self.neo4j_store.store_evidence_reference(
                evidence_id=evidence_id,
                case_id=case_id,
                evidence_type=evidence_type,
                minio_path=minio_path,
                metadata=neo4j_metadata
            )
            logger.info(f"Stored {evidence_type} evidence {evidence_id} for case {case_id} (MinIO + Qdrant + Neo4j)")
        else:
            # Fallback: no file data or text-only
            neo4j_metadata = {
                "description": metadata.get("description", ""),
                "summary": metadata.get("description", "")[:200],
                "file_name": metadata.get("file_name"),
                "mime_type": metadata.get("mime_type"),
                "timestamp": metadata.get("timestamp", datetime.now().isoformat()),
                "source": metadata.get("source", "unknown"),
                "content_hash": content_hash
            }
            
            self.neo4j_store.store_evidence_reference(
                evidence_id=evidence_id,
                case_id=case_id,
                evidence_type=evidence_type,
                minio_path="none",  # No file stored
                metadata=neo4j_metadata
            )
            logger.info(f"Stored {evidence_type} evidence {evidence_id} for case {case_id} (metadata only)")
        
        return evidence_id
    
    def search_similar_cases(
        self, 
        query_embedding: np.ndarray, 
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None,
        exclude_case_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Search for similar cases using vector similarity.
        Query embedding should use retrieval.query task.
        
        Args:
            query_embedding: Query embedding vector (retrieval.query task)
            top_k: Number of results to return
            filters: Optional filters (e.g., case_type, location)
            exclude_case_id: Case ID to exclude from results (typically current case)
            
        Returns:
            List of similar cases with scores
        """
        conditions = []
        
        # Add exclude filter if case_id provided
        if exclude_case_id:
            from qdrant_client.models import FieldCondition, MatchValue
            conditions.append(
                FieldCondition(
                    key="case_id",
                    match=MatchValue(value=exclude_case_id),
                )
            )
        
        # Add additional filters
        if filters:
            for key, value in filters.items():
                conditions.append(
                    FieldCondition(key=key, match=MatchValue(value=value))
                )
        
        # Create filter with must_not for exclusion
        query_filter = None
        if conditions:
            if exclude_case_id:
                # First condition is exclusion, rest are inclusions
                query_filter = Filter(
                    must_not=[conditions[0]],
                    must=conditions[1:] if len(conditions) > 1 else []
                )
            else:
                query_filter = Filter(must=conditions)
        
        results = self.client.search(
            collection_name=config.CASES_COLLECTION,
            query_vector=query_embedding.tolist(),
            limit=top_k,
            query_filter=query_filter
        )
        
        return [
            {
                "id": result.id,
                "score": result.score,
                "metadata": result.payload
            }
            for result in results
        ]
    
    def search_similar_cases_multi_evidence(
        self,
        case_id: str,
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None,
        use_sinkhorn: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Search for similar cases using multi-evidence comparison with Sinkhorn algorithm.
        
        This method retrieves all evidence embeddings for the query case and all candidate
        cases, then uses Sinkhorn distance (optimal transport) to compute similarity based
        on the full set of evidence rather than just a single case embedding.
        
        Args:
            case_id: Query case ID
            top_k: Number of results to return
            filters: Optional filters (e.g., case_type, location)
            use_sinkhorn: If True, use Sinkhorn algorithm; if False, fallback to average embedding
        
        Returns:
            List of similar cases with Sinkhorn-based scores, sorted by similarity
        """
        # Get all evidence embeddings for query case
        query_evidence = self.search_evidence(case_id, top_k=100)
        
        if not query_evidence:
            logger.warning(f"No evidence found for case {case_id}, falling back to single embedding")
            # Fallback: get case embedding
            case_data = self.get_case_data(case_id)
            if not case_data:
                return []
            # Get case embedding from Qdrant
            results, _ = self.client.scroll(
                collection_name=config.CASES_COLLECTION,
                scroll_filter=Filter(
                    must=[FieldCondition(key="case_id", match=MatchValue(value=case_id))]
                ),
                limit=1,
                with_vectors=True
            )
            if not results:
                return []
            query_embedding = np.array(results[0].vector)
            return self.search_similar_cases(query_embedding, top_k, filters, case_id)
        
        # Get evidence embeddings from Qdrant
        query_embedding_ids = [ev["id"] for ev in query_evidence]
        query_points = self.client.retrieve(
            collection_name=config.EVIDENCE_COLLECTION,
            ids=query_embedding_ids,
            with_vectors=True
        )
        query_embeddings = np.array([point.vector for point in query_points])
        
        # Get all candidate cases (excluding query case)
        conditions = []
        if filters:
            for key, value in filters.items():
                conditions.append(
                    FieldCondition(key=key, match=MatchValue(value=value))
                )
        
        query_filter = Filter(
            must_not=[FieldCondition(key="case_id", match=MatchValue(value=case_id))],
            must=conditions if conditions else []
        )
        
        # Get all candidate cases
        all_cases, _ = self.client.scroll(
            collection_name=config.CASES_COLLECTION,
            scroll_filter=query_filter,
            limit=100  # Get many candidates for Sinkhorn comparison
        )
        
        if not all_cases:
            return []
        
        # For each candidate case, get its evidence embeddings and compute Sinkhorn similarity
        case_similarities = []
        
        for case in all_cases:
            candidate_case_id = case.payload.get("case_id")
            
            # Get evidence for this candidate case
            candidate_evidence = self.search_evidence(candidate_case_id, top_k=100)
            
            if not candidate_evidence:
                # No evidence, skip this case
                continue
            
            # Get evidence embeddings
            candidate_embedding_ids = [ev["id"] for ev in candidate_evidence]
            candidate_points = self.client.retrieve(
                collection_name=config.EVIDENCE_COLLECTION,
                ids=candidate_embedding_ids,
                with_vectors=True
            )
            candidate_embeddings = np.array([point.vector for point in candidate_points])
            
            # Compute similarity
            if use_sinkhorn and len(query_embeddings) > 0 and len(candidate_embeddings) > 0:
                # Use Sinkhorn distance
                similarity = sinkhorn_similarity(
                    query_embeddings,
                    candidate_embeddings,
                    epsilon=config.SINKHORN_EPSILON,
                    max_iter=config.SINKHORN_MAX_ITER
                )
            else:
                # Fallback: average embeddings and compute cosine similarity
                query_avg = np.mean(query_embeddings, axis=0)
                candidate_avg = np.mean(candidate_embeddings, axis=0)
                query_avg = query_avg / (np.linalg.norm(query_avg) + 1e-10)
                candidate_avg = candidate_avg / (np.linalg.norm(candidate_avg) + 1e-10)
                similarity = float(np.dot(query_avg, candidate_avg))
            
            case_similarities.append({
                "id": candidate_case_id,
                "score": similarity,
                "metadata": case.payload
            })
        
        # Sort by similarity (descending) and return top_k
        case_similarities.sort(key=lambda x: x["score"], reverse=True)
        
        logger.info(f"Found {len(case_similarities)} similar cases using {'Sinkhorn' if use_sinkhorn else 'average embedding'}")
        
        return case_similarities[:top_k]
    
    def search_evidence(
        self, 
        case_id: str, 
        query_embedding: Optional[np.ndarray] = None,
        evidence_type: Optional[str] = None,
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Search evidence for a specific case.
        Query embedding should use retrieval.query task.
        Now handles case_ids array format.
        
        Args:
            case_id: Case ID to search within
            query_embedding: Optional query vector for similarity search (retrieval.query task)
            evidence_type: Optional filter by evidence type
            top_k: Number of results
            
        Returns:
            List of evidence items
        """
        # Use case_ids array matching instead of direct case_id
        conditions = [
            FieldCondition(key="case_ids", match=MatchAny(any=[case_id]))
        ]
        
        if evidence_type:
            conditions.append(
                FieldCondition(key="evidence_type", match=MatchValue(value=evidence_type))
            )
        
        query_filter = Filter(must=conditions)
        
        if query_embedding is not None:
            # Similarity search
            results = self.client.search(
                collection_name=config.EVIDENCE_COLLECTION,
                query_vector=query_embedding.tolist(),
                limit=top_k,
                query_filter=query_filter
            )
        else:
            # Scroll through all matching evidence
            results, _ = self.client.scroll(
                collection_name=config.EVIDENCE_COLLECTION,
                scroll_filter=query_filter,
                limit=top_k
            )
        
        return [
            {
                "id": result.id,
                "score": getattr(result, 'score', None),
                "metadata": result.payload
            }
            for result in results
        ]
    
    def store_protocol(self, protocol_name: str, embedding: np.ndarray, metadata: Dict[str, Any]) -> str:
        """
        Store a police protocol procedure.
        Uses retrieval.passage task for protocol storage.
        """
        metadata["protocol_name"] = protocol_name
        metadata["type"] = "protocol"
        metadata["timestamp"] = datetime.now().isoformat()
        metadata["embedding_model"] = "jina-embeddings-v4"
        metadata["embedding_task"] = "retrieval.passage"
        
        point_id = str(uuid.uuid4())
        self.client.upsert(
            collection_name=config.PROTOCOLS_COLLECTION,
            points=[
                PointStruct(
                    id=point_id,
                    vector=embedding.tolist(),
                    payload=metadata
                )
            ]
        )
        return point_id
    
    def get_relevant_protocols(
        self, 
        query_embedding: np.ndarray, 
        situation_type: Optional[str] = None,
        top_k: int = 3
    ) -> List[Dict[str, Any]]:
        """
        Retrieve relevant protocols for a given situation.
        Query embedding should use retrieval.query task.
        """
        query_filter = None
        if situation_type:
            query_filter = Filter(
                must=[FieldCondition(key="situation_type", match=MatchValue(value=situation_type))]
            )
        
        results = self.client.search(
            collection_name=config.PROTOCOLS_COLLECTION,
            query_vector=query_embedding.tolist(),
            limit=top_k,
            query_filter=query_filter
        )
        
        return [
            {
                "id": result.id,
                "score": result.score,
                "protocol": result.payload
            }
            for result in results
        ]
    
    def search_similar_locations(
        self,
        query_embedding: np.ndarray,
        location_artifacts: Optional[str] = None,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Search for similar locations using vector similarity with confidence scoring.
        Used to find possible caller locations based on descriptive artifacts.
        
        Returns locations sorted by confidence score (highest first), allowing
        selection of the most probable location for emergency dispatch.
        
        Args:
            query_embedding: Embedding of location description from LLM extraction
            location_artifacts: Optional descriptive text (e.g., "near cycle stand, in front of coffee shop")
            top_k: Number of similar locations to return (sorted by confidence, highest first)
        
        Returns:
            List of similar locations with confidence scores (0-1 scale, higher is better)
        """
        if not self.client.collection_exists(config.LOCATIONS_COLLECTION):
            logger.warning("Locations collection does not exist")
            return []
        
        try:
            results = self.client.search(
                collection_name=config.LOCATIONS_COLLECTION,
                query_vector=query_embedding.tolist(),
                limit=top_k
            )
            
            locations = []
            for result in results:
                location = {
                    "location_id": result.id,
                    "confidence": result.score,
                    "name": result.payload.get("name"),
                    "latitude": result.payload.get("latitude"),
                    "longitude": result.payload.get("longitude"),
                    "category": result.payload.get("category"),
                    "description": result.payload.get("description"),
                    "full_description": result.payload.get("full_description"),
                    "payload": result.payload
                }
                locations.append(location)
            
            logger.info(f"Found {len(locations)} similar locations for query")
            return locations
            
        except Exception as e:
            logger.error(f"Error searching similar locations: {e}")
            return []
    
    def get_most_probable_location(
        self,
        location_artifacts: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get the most probable location with maximum confidence based on caller's description.
        
        Uses vector similarity search to find the location that best matches the
        descriptive artifacts from the call. Returns the location with the highest
        confidence score for accurate emergency service dispatch.
        
        Args:
            location_artifacts: Descriptive text extracted from call 
                               (e.g., "near the coffee shop on 5th avenue")
        
        Returns:
            Most probable location with coordinates and confidence score, or None if not found.
            Includes: name, latitude, longitude, confidence (0-1 scale)
        """
        from kb.embeddings import JinaEmbedder
        
        # Create query embedding
        embedder = JinaEmbedder()
        query_embedding = embedder.embed_query(location_artifacts)
        
        # Search for similar locations
        similar_locations = self.search_similar_locations(
            query_embedding=query_embedding,
            location_artifacts=location_artifacts,
            top_k=1
        )
        
        if similar_locations:
            most_probable = similar_locations[0]
            logger.info(
                f"Most probable location: {most_probable['name']} "
                f"({most_probable['latitude']}, {most_probable['longitude']}) "
                f"with confidence {most_probable['confidence']:.3f}"
            )
            return most_probable
        
        return None
    
    def store_investigation_update(
        self, 
        case_id: str, 
        investigator_id: str,
        embedding: np.ndarray, 
        metadata: Dict[str, Any]
    ) -> str:
        """
        Store investigation findings and updates.
        Uses retrieval.passage task for investigation storage.
        """
        metadata["case_id"] = case_id
        metadata["investigator_id"] = investigator_id
        metadata["timestamp"] = datetime.now().isoformat()
        metadata["embedding_model"] = "jina-embeddings-v4"
        metadata["embedding_task"] = "retrieval.passage"
        
        point_id = str(uuid.uuid4())
        self.client.upsert(
            collection_name=config.INVESTIGATIONS_COLLECTION,
            points=[
                PointStruct(
                    id=point_id,
                    vector=embedding.tolist(),
                    payload=metadata
                )
            ]
        )
        return point_id
    
    def get_case_investigation_history(self, case_id: str) -> List[Dict[str, Any]]:
        """Retrieve all investigation updates for a case."""
        results, _ = self.client.scroll(
            collection_name=config.INVESTIGATIONS_COLLECTION,
            scroll_filter=Filter(
                must=[FieldCondition(key="case_id", match=MatchValue(value=case_id))]
            ),
            limit=100
        )
        
        return [
            {
                "id": result.id,
                "data": result.payload
            }
            for result in results
        ]
    
    def list_all_cases(self, limit: int = 100) -> List[Dict[str, Any]]:
        """
        List all cases in the system.
        
        Args:
            limit: Maximum number of cases to return
            
        Returns:
            List of cases with their metadata
        """
        results, _ = self.client.scroll(
            collection_name=config.CASES_COLLECTION,
            limit=limit,
            with_payload=True,
            with_vectors=False
        )
        
        return [
            {
                "id": result.id,
                "case_id": result.payload.get("case_id"),
                "emergency_type": result.payload.get("emergency_type", "unknown"),
                "urgency_level": result.payload.get("urgency_level", "unknown"),
                "location": result.payload.get("location", "unknown"),
                "created_at": result.payload.get("created_at", "unknown"),
                "updated_at": result.payload.get("updated_at", result.payload.get("created_at", "unknown")),
                "description": result.payload.get("description", "")[:200]  # First 200 chars
            }
            for result in results
        ]
    
    def get_case_data(self, case_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve all data for a specific case."""
        results, _ = self.client.scroll(
            collection_name=config.CASES_COLLECTION,
            scroll_filter=Filter(
                must=[FieldCondition(key="case_id", match=MatchValue(value=case_id))]
            ),
            limit=1
        )
        
        if results:
            return results[0].payload
        return None
    
    # ==================== Neo4j Integration Methods ====================
    
    def get_evidence_file(self, evidence_id: str) -> Optional[tuple]:
        """
        Retrieve evidence file from MinIO (preferred) or Neo4j (fallback).
        
        Args:
            evidence_id: Evidence identifier
        
        Returns:
            Tuple of (file_data, metadata) or None
        """
        if not evidence_id:
            logger.error("Empty evidence_id provided")
            return None
            
        # First, try to get MinIO reference from Qdrant
        try:
            evidence_records = self.client.retrieve(
                collection_name=config.EVIDENCE_COLLECTION,
                ids=[evidence_id]
            )
            
            if evidence_records and len(evidence_records) > 0 and evidence_records[0]:
                payload = evidence_records[0].payload
                minio_path = payload.get("minio_path")
                storage_type = payload.get("storage_type", "none")
                
                # Try MinIO first if path exists
                if minio_path and storage_type == "minio":
                    try:
                        result = self.minio_store.get_evidence_file(evidence_id)
                        if result:
                            logger.info(f"Retrieved evidence from MinIO: {evidence_id}")
                            return result
                        else:
                            logger.warning(f"Failed to retrieve from MinIO, trying Neo4j fallback")
                    except Exception as minio_err:
                        logger.warning(f"MinIO retrieval error: {minio_err}, trying Neo4j fallback")
                
                # If we have Qdrant metadata but no file, check Neo4j
                try:
                    neo4j_result = self.neo4j_store.get_evidence_file(evidence_id)
                    if neo4j_result:
                        logger.info(f"Retrieved evidence from Neo4j: {evidence_id}")
                        return neo4j_result
                except Exception as neo4j_err:
                    logger.warning(f"Neo4j retrieval error: {neo4j_err}")
                
                # Last resort: return metadata-only from Qdrant
                logger.warning(f"No file data found, returning metadata only for {evidence_id}")
                return (None, payload)
            
        except Exception as e:
            logger.warning(f"Error checking Qdrant for evidence {evidence_id}: {e}")
        
        # Fallback to Neo4j (old storage method) if not in Qdrant
        try:
            logger.info(f"Retrieving evidence from Neo4j (fallback): {evidence_id}")
            result = self.neo4j_store.get_evidence_file(evidence_id)
            if result:
                return result
        except Exception as e:
            logger.error(f"Neo4j fallback failed for {evidence_id}: {e}")
        
        logger.error(f"Evidence {evidence_id} not found in any storage")
        return None
    
    def get_case_evidence_list(self, case_id: str) -> List[Dict[str, Any]]:
        """
        Get list of all evidence for a case from Neo4j.
        
        Args:
            case_id: Case identifier
        
        Returns:
            List of evidence metadata (without file data)
        """
        return self.neo4j_store.get_case_evidence(case_id)
    
    def get_case_knowledge_graph(self, case_id: str) -> Dict[str, Any]:
        """
        Get knowledge graph for a case from Neo4j.
        
        Args:
            case_id: Case identifier
        
        Returns:
            Graph data with nodes and edges
        """
        return self.neo4j_store.get_case_graph(case_id)
    
    def get_all_knowledge_graph(self) -> Dict[str, Any]:
        """
        Get complete knowledge graph from Neo4j.
        
        Returns:
            Complete graph with all nodes and edges
        """
        return self.neo4j_store.get_all_graph_data()
