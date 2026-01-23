"""Neo4j Knowledge Graph Store for PoliSpace."""
import logging
import uuid
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime
import base64

from neo4j import GraphDatabase
from neo4j.exceptions import ServiceUnavailable

from utils.config import config
from kb.kg_constants import ALLOWED_RELATIONSHIPS, ALL_ID_PROPERTIES

logger = logging.getLogger(__name__)


class Neo4jStore:
    """
    Neo4j Knowledge Graph Store for entities, relationships, and evidence files.
    
    Key features:
    - Store actual evidence files (images, audio, text) as base64 in Neo4j
    - Store entities extracted from evidence
    - Store relationships between entities
    - Link entities to cases and evidence
    - Query graph for visualization and analysis
    """
    
    def __init__(self):
        """Initialize Neo4j driver."""
        self.driver = None
        self._initialize_driver()
        self._create_constraints()
    
    def _initialize_driver(self):
        """Initialize Neo4j driver with retry logic."""
        try:
            self.driver = GraphDatabase.driver(
                config.NEO4J_URI,
                auth=(config.NEO4J_USER, config.NEO4J_PASSWORD)
            )
            # Test connection
            with self.driver.session() as session:
                session.run("RETURN 1")
            logger.info("Neo4j connection established successfully")
        except ServiceUnavailable as e:
            logger.error(f"Failed to connect to Neo4j: {e}")
            logger.warning("Neo4j features will be unavailable")
        except Exception as e:
            logger.error(f"Error initializing Neo4j: {e}")
            logger.warning("Neo4j features will be unavailable")
    
    def _create_constraints(self):
        """Create uniqueness constraints and indexes for all entity types."""
        if not self.driver:
            return
        
        # Constraints for each entity type (as per issue requirements)
        constraints = [
            # Core entities
            "CREATE CONSTRAINT case_id_unique IF NOT EXISTS FOR (c:Case) REQUIRE c.case_id IS UNIQUE",
            "CREATE CONSTRAINT event_id_unique IF NOT EXISTS FOR (e:Event) REQUIRE e.event_id IS UNIQUE",
            "CREATE CONSTRAINT evidence_id_unique IF NOT EXISTS FOR (ev:Evidence) REQUIRE ev.evidence_id IS UNIQUE",
            "CREATE CONSTRAINT person_id_unique IF NOT EXISTS FOR (p:Person) REQUIRE p.person_id IS UNIQUE",
            "CREATE CONSTRAINT organization_id_unique IF NOT EXISTS FOR (o:Organization) REQUIRE o.org_id IS UNIQUE",
            "CREATE CONSTRAINT location_id_unique IF NOT EXISTS FOR (l:Location) REQUIRE l.location_id IS UNIQUE",
            "CREATE CONSTRAINT object_id_unique IF NOT EXISTS FOR (obj:Object) REQUIRE obj.object_id IS UNIQUE",
            "CREATE CONSTRAINT outcome_id_unique IF NOT EXISTS FOR (out:Outcome) REQUIRE out.outcome_id IS UNIQUE",
            "CREATE CONSTRAINT resource_id_unique IF NOT EXISTS FOR (r:Resource) REQUIRE r.resource_id IS UNIQUE",
            
            # Indexes for efficient queries
            "CREATE INDEX person_name_index IF NOT EXISTS FOR (p:Person) ON (p.name)",
            "CREATE INDEX organization_name_index IF NOT EXISTS FOR (o:Organization) ON (o.name)",
            "CREATE INDEX location_name_index IF NOT EXISTS FOR (l:Location) ON (l.name)",
            "CREATE INDEX resource_type_index IF NOT EXISTS FOR (r:Resource) ON (r.type)",
            "CREATE INDEX resource_status_index IF NOT EXISTS FOR (r:Resource) ON (r.status)",
            "CREATE INDEX evidence_content_hash_index IF NOT EXISTS FOR (ev:Evidence) ON (ev.content_hash)",
        ]
        
        try:
            with self.driver.session() as session:
                for constraint in constraints:
                    try:
                        session.run(constraint)
                    except Exception as e:
                        # Constraint might already exist
                        logger.debug(f"Constraint creation note: {e}")
            logger.info("Neo4j constraints and indexes created")
        except Exception as e:
            logger.error(f"Error creating constraints: {e}")
    
    def close(self):
        """Close Neo4j driver."""
        if self.driver:
            self.driver.close()
    
    @staticmethod
    def _build_node_match_conditions(node_var: str, id_param: str) -> str:
        """
        Build WHERE clause for matching nodes by any ID property.
        Uses ALL_ID_PROPERTIES from kg_constants for consistency.
        
        Args:
            node_var: Node variable name (e.g., 'a', 'b')
            id_param: Parameter name (e.g., 'from_id', 'to_id')
        
        Returns:
            WHERE clause string
        """
        # Dynamically build OR conditions for all ID properties
        conditions = [f"{node_var}.{prop} = ${id_param}" for prop in ALL_ID_PROPERTIES]
        return " OR ".join(conditions)
    
    # ==================== Case Management ====================
    
    def create_case_node(self, case_id: str, metadata: Dict[str, Any]) -> bool:
        """
        Create a Case node in Neo4j following the standardized structure.
        
        Args:
            case_id: Unique case identifier
            metadata: Case metadata including:
                - title: short name
                - domain: (crime|medical|fire|terrorism|accident|civil|other)
                - status: (open|closed|ongoing)
                - priority: (low|medium|high)
                - summary: short description
        
        Returns:
            True if successful, False otherwise
        """
        if not self.driver:
            return False
        
        try:
            # Map old emergency_type to domain
            domain_map = {
                "crime": "crime",
                "medical": "medical",
                "fire": "fire",
                "terrorism": "terrorism",
                "accident": "accident",
                "natural_disaster": "other",
                "other": "other"
            }
            
            # Map urgency_level to priority
            priority_map = {
                "critical": "high",
                "high": "high",
                "medium": "medium",
                "low": "low"
            }
            
            with self.driver.session() as session:
                query = """
                MERGE (c:Case {case_id: $case_id})
                SET c.title = $title,
                    c.domain = $domain,
                    c.status = $status,
                    c.priority = $priority,
                    c.summary = $summary,
                    c.created_at = $created_at,
                    c.updated_at = datetime()
                RETURN c.case_id
                """
                result = session.run(query, {
                    "case_id": case_id,
                    "title": metadata.get("title", f"{metadata.get('emergency_type', 'Case')} at {metadata.get('location', 'Unknown')}"),
                    "domain": domain_map.get(metadata.get("emergency_type", "other"), "other"),
                    "status": metadata.get("status", "open"),
                    "priority": priority_map.get(metadata.get("urgency_level", "medium"), "medium"),
                    "summary": metadata.get("description", metadata.get("summary", "")),
                    "created_at": metadata.get("created_at", datetime.now().isoformat())
                })
                result.single()
                logger.info(f"Created/updated Case node: {case_id}")
                return True
        except Exception as e:
            logger.error(f"Error creating case node: {e}")
            return False
    
    # ==================== Evidence Storage ====================
    
    def store_evidence_reference(self, evidence_id: str, case_id: str, 
                           evidence_type: str, minio_path: str,
                           metadata: Dict[str, Any]) -> bool:
        """
        Store evidence reference in Neo4j (MinIO-based architecture).
        File data is stored in MinIO, only reference and metadata in Neo4j.
        
        Args:
            evidence_id: Unique evidence identifier (UUID format)
            case_id: Associated case ID
            evidence_type: Type (text|image|audio|video|report|transcript)
            minio_path: MinIO storage path (bucket/object_name)
            metadata: Evidence metadata including:
                - source: where evidence came from
                - timestamp: when evidence was collected
                - summary: brief description
                - content_hash: SHA256 hash for deduplication
        
        Returns:
            True if successful, False otherwise
        """
        if not self.driver:
            return False
        
        try:
            with self.driver.session() as session:
                # Create Evidence node with MinIO reference and link to Case
                query = """
                MATCH (c:Case {case_id: $case_id})
                MERGE (e:Evidence {evidence_id: $evidence_id})
                SET e.type = $evidence_type,
                    e.source = $source,
                    e.timestamp = $timestamp,
                    e.summary = $summary,
                    e.minio_path = $minio_path,
                    e.file_name = $file_name,
                    e.mime_type = $mime_type,
                    e.content_hash = $content_hash,
                    e.storage_type = 'minio',
                    e.created_at = datetime()
                MERGE (c)-[:SUPPORTED_BY]->(e)
                RETURN e.evidence_id
                """
                result = session.run(query, {
                    "evidence_id": evidence_id,
                    "case_id": case_id,
                    "evidence_type": evidence_type,
                    "source": metadata.get("source", "unknown"),
                    "timestamp": metadata.get("timestamp", datetime.now().isoformat()),
                    "summary": metadata.get("description", metadata.get("summary", "")),
                    "minio_path": minio_path,
                    "file_name": metadata.get("file_name"),
                    "mime_type": metadata.get("mime_type"),
                    "content_hash": metadata.get("content_hash")
                })
                result.single()
                logger.info(f"Stored evidence reference in Neo4j: {evidence_id} → {minio_path}")
                return True
        except Exception as e:
            logger.error(f"Error storing evidence reference: {e}")
            return False
    
    def store_evidence_file(self, evidence_id: str, case_id: str, 
                           evidence_type: str, file_data: Optional[bytes],
                           metadata: Dict[str, Any]) -> bool:
        """
        DEPRECATED: Use store_evidence_reference with MinIO instead.
        
        Store evidence file in Neo4j with metadata following standardized structure.
        This method is kept for backward compatibility but stores base64 data.
        
        Args:
            evidence_id: Unique evidence identifier (UUID format)
            case_id: Associated case ID
            evidence_type: Type (text|image|audio|video|report|transcript)
            file_data: Binary file data (will be base64 encoded)
            metadata: Evidence metadata including:
                - source: where evidence came from
                - timestamp: when evidence was collected
                - summary: brief description
                - storage_ref: reference to external storage if applicable
                - content_hash: SHA256 hash for deduplication
        
        Returns:
            True if successful, False otherwise
        """
        logger.warning("store_evidence_file is deprecated. Use store_evidence_reference with MinIO.")
        if not self.driver:
            return False
        
        try:
            # Encode file data if present
            encoded_data = None
            if file_data:
                encoded_data = base64.b64encode(file_data).decode('utf-8')
            
            with self.driver.session() as session:
                # Create Evidence node and link to Case with SUPPORTED_BY relationship
                query = """
                MATCH (c:Case {case_id: $case_id})
                MERGE (e:Evidence {evidence_id: $evidence_id})
                SET e.type = $evidence_type,
                    e.source = $source,
                    e.timestamp = $timestamp,
                    e.summary = $summary,
                    e.storage_ref = $storage_ref,
                    e.file_data = $file_data,
                    e.file_name = $file_name,
                    e.mime_type = $mime_type,
                    e.content_hash = $content_hash,
                    e.storage_type = 'base64',
                    e.created_at = datetime()
                MERGE (c)-[:SUPPORTED_BY]->(e)
                RETURN e.evidence_id
                """
                result = session.run(query, {
                    "evidence_id": evidence_id,
                    "case_id": case_id,
                    "evidence_type": evidence_type,
                    "source": metadata.get("source", "unknown"),
                    "timestamp": metadata.get("timestamp", datetime.now().isoformat()),
                    "summary": metadata.get("description", metadata.get("summary", "")),
                    "storage_ref": metadata.get("storage_ref"),
                    "file_data": encoded_data,
                    "file_name": metadata.get("file_name"),
                    "mime_type": metadata.get("mime_type"),
                    "content_hash": metadata.get("content_hash")
                })
                result.single()
                logger.info(f"Stored evidence file: {evidence_id} for case {case_id}")
                return True
        except Exception as e:
            logger.error(f"Error storing evidence file: {e}")
            return False
    
    def get_evidence_file(self, evidence_id: str) -> Optional[Tuple[bytes, Dict[str, Any]]]:
        """
        Retrieve evidence file from Neo4j.
        
        Args:
            evidence_id: Evidence identifier
        
        Returns:
            Tuple of (file_data, metadata) or None if not found
        """
        if not self.driver:
            return None
        
        try:
            with self.driver.session() as session:
                query = """
                MATCH (e:Evidence {evidence_id: $evidence_id})
                RETURN e.file_data AS file_data,
                       e.type AS evidence_type,
                       e.summary AS summary,
                       e.file_name AS file_name,
                       e.mime_type AS mime_type,
                       e.timestamp AS timestamp,
                       e.source AS source
                """
                result = session.run(query, {"evidence_id": evidence_id})
                record = result.single()
                
                if not record:
                    return None
                
                # Decode file data
                file_data = None
                if record["file_data"]:
                    file_data = base64.b64decode(record["file_data"])
                
                metadata = {
                    "evidence_type": record["evidence_type"],
                    "summary": record["summary"],
                    "description": record["summary"],  # For backward compatibility
                    "file_name": record["file_name"],
                    "mime_type": record["mime_type"],
                    "timestamp": record["timestamp"],
                    "source": record["source"]
                }
                
                return file_data, metadata
        except Exception as e:
            logger.error(f"Error retrieving evidence file: {e}")
            return None
    
    def get_case_evidence(self, case_id: str) -> List[Dict[str, Any]]:
        """
        Get all evidence for a case.
        
        Args:
            case_id: Case identifier
        
        Returns:
            List of evidence metadata (without file data for efficiency)
        """
        if not self.driver:
            return []
        
        try:
            with self.driver.session() as session:
                # Updated to use SUPPORTED_BY relationship
                query = """
                MATCH (c:Case {case_id: $case_id})-[:SUPPORTED_BY]->(e:Evidence)
                RETURN e.evidence_id AS evidence_id,
                       e.type AS evidence_type,
                       e.summary AS summary,
                       e.file_name AS file_name,
                       e.mime_type AS mime_type,
                       e.timestamp AS timestamp,
                       e.source AS source
                ORDER BY e.timestamp
                """
                result = session.run(query, {"case_id": case_id})
                
                evidence_list = []
                for record in result:
                    evidence_list.append({
                        "evidence_id": record["evidence_id"],
                        "evidence_type": record["evidence_type"],
                        "description": record["summary"],  # For backward compatibility
                        "summary": record["summary"],
                        "file_name": record["file_name"],
                        "mime_type": record["mime_type"],
                        "timestamp": record["timestamp"],
                        "source": record["source"]
                    })
                
                return evidence_list
        except Exception as e:
            logger.error(f"Error getting case evidence: {e}")
            return []
    
    def find_evidence_by_hash(self, content_hash: str) -> Optional[str]:
        """
        Find evidence by content hash for deduplication.
        
        Args:
            content_hash: SHA256 hash of evidence content
        
        Returns:
            Evidence ID (UUID) if found, None otherwise
        """
        if not self.driver:
            return None
        
        try:
            with self.driver.session() as session:
                query = """
                MATCH (e:Evidence {content_hash: $content_hash})
                RETURN e.evidence_id AS evidence_id
                LIMIT 1
                """
                result = session.run(query, {"content_hash": content_hash})
                record = result.single()
                
                if record:
                    return record["evidence_id"]
                return None
        except Exception as e:
            # Use warning for database errors, as they might indicate connection issues
            # Not finding evidence is expected, but connection/query errors are not
            if "not found" in str(e).lower() or "no results" in str(e).lower():
                logger.debug(f"Evidence not found by hash (expected): {e}")
            else:
                logger.warning(f"Database error finding evidence by hash: {e}")
            return None
    
    def link_evidence_to_case(self, evidence_id: str, case_id: str) -> bool:
        """
        Link existing evidence to a case using SUPPORTED_BY relationship.
        
        Args:
            evidence_id: Evidence identifier
            case_id: Case identifier
        
        Returns:
            True if successful, False otherwise
        """
        if not self.driver:
            return False
        
        try:
            with self.driver.session() as session:
                query = """
                MATCH (c:Case {case_id: $case_id})
                MATCH (e:Evidence {evidence_id: $evidence_id})
                MERGE (c)-[:SUPPORTED_BY]->(e)
                RETURN e.evidence_id
                """
                result = session.run(query, {
                    "evidence_id": evidence_id,
                    "case_id": case_id
                })
                
                if result.single():
                    logger.info(f"Linked evidence {evidence_id} to case {case_id}")
                    return True
                return False
        except Exception as e:
            logger.error(f"Error linking evidence to case: {e}")
            return False
    
    # ==================== Entity and Relationship Management ====================
    
    # Allowed entity types as per issue requirements:
    # Case, Event, Person, Organization, Location, Object, Evidence, Outcome, Resource
    
    def create_event(self, event_id: str, event_type: str, metadata: Dict[str, Any]) -> bool:
        """Create an Event node (something that happened in time)."""
        if not self.driver:
            return False
        
        try:
            with self.driver.session() as session:
                query = """
                MERGE (e:Event {event_id: $event_id})
                SET e.type = $event_type,
                    e.description = $description,
                    e.start_time = $start_time,
                    e.end_time = $end_time,
                    e.confidence = $confidence,
                    e.created_at = COALESCE(e.created_at, datetime()),
                    e.updated_at = datetime()
                RETURN e.event_id
                """
                result = session.run(query, {
                    "event_id": event_id,
                    "event_type": event_type,
                    "description": metadata.get("description", ""),
                    "start_time": metadata.get("start_time", metadata.get("temporal_start")),
                    "end_time": metadata.get("end_time", metadata.get("temporal_end")),
                    "confidence": metadata.get("confidence", 1.0)
                })
                result.single()
                logger.info(f"Created Event: {event_id} ({event_type})")
                return True
        except Exception as e:
            logger.error(f"Error creating event: {e}")
            return False
    
    def create_person(self, person_id: str, name: str, metadata: Dict[str, Any]) -> bool:
        """Create a Person node."""
        if not self.driver:
            return False
        
        try:
            with self.driver.session() as session:
                query = """
                MERGE (p:Person {person_id: $person_id})
                SET p.name = $name,
                    p.approx_age = $approx_age,
                    p.gender = $gender,
                    p.description = $description,
                    p.is_anonymous = $is_anonymous,
                    p.created_at = COALESCE(p.created_at, datetime()),
                    p.updated_at = datetime()
                RETURN p.person_id
                """
                result = session.run(query, {
                    "person_id": person_id,
                    "name": name or "Unknown",
                    "approx_age": metadata.get("approx_age", metadata.get("age")),
                    "gender": metadata.get("gender"),
                    "description": metadata.get("description", ""),
                    "is_anonymous": metadata.get("is_anonymous", name is None)
                })
                result.single()
                logger.info(f"Created Person: {person_id} ({name})")
                return True
        except Exception as e:
            logger.error(f"Error creating person: {e}")
            return False
    
    def create_organization(self, org_id: str, name: str, org_type: str, metadata: Dict[str, Any]) -> bool:
        """Create an Organization node."""
        if not self.driver:
            return False
        
        try:
            with self.driver.session() as session:
                query = """
                MERGE (o:Organization {org_id: $org_id})
                SET o.name = $name,
                    o.type = $org_type,
                    o.description = $description,
                    o.created_at = COALESCE(o.created_at, datetime()),
                    o.updated_at = datetime()
                RETURN o.org_id
                """
                result = session.run(query, {
                    "org_id": org_id,
                    "name": name,
                    "org_type": org_type,
                    "description": metadata.get("description", "")
                })
                result.single()
                logger.info(f"Created Organization: {org_id} ({name})")
                return True
        except Exception as e:
            logger.error(f"Error creating organization: {e}")
            return False
    
    def create_location(self, location_id: str, name: str, metadata: Dict[str, Any]) -> bool:
        """Create a Location node."""
        if not self.driver:
            return False
        
        try:
            with self.driver.session() as session:
                query = """
                MERGE (l:Location {location_id: $location_id})
                SET l.name = $name,
                    l.address = $address,
                    l.lat = $lat,
                    l.lon = $lon,
                    l.description = $description,
                    l.created_at = COALESCE(l.created_at, datetime()),
                    l.updated_at = datetime()
                RETURN l.location_id
                """
                result = session.run(query, {
                    "location_id": location_id,
                    "name": name,
                    "address": metadata.get("address"),
                    "lat": metadata.get("lat", metadata.get("latitude")),
                    "lon": metadata.get("lon", metadata.get("longitude")),
                    "description": metadata.get("description", "")
                })
                result.single()
                logger.info(f"Created Location: {location_id} ({name})")
                return True
        except Exception as e:
            logger.error(f"Error creating location: {e}")
            return False
    
    def create_object(self, object_id: str, object_type: str, metadata: Dict[str, Any]) -> bool:
        """Create an Object node (weapon, vehicle, tool, device, etc.)."""
        if not self.driver:
            return False
        
        try:
            with self.driver.session() as session:
                query = """
                MERGE (obj:Object {object_id: $object_id})
                SET obj.type = $object_type,
                    obj.description = $description,
                    obj.serial_number = $serial_number,
                    obj.confidence = $confidence,
                    obj.created_at = COALESCE(obj.created_at, datetime()),
                    obj.updated_at = datetime()
                RETURN obj.object_id
                """
                result = session.run(query, {
                    "object_id": object_id,
                    "object_type": object_type,
                    "description": metadata.get("description", ""),
                    "serial_number": metadata.get("serial_number"),
                    "confidence": metadata.get("confidence", 1.0)
                })
                result.single()
                logger.info(f"Created Object: {object_id} ({object_type})")
                return True
        except Exception as e:
            logger.error(f"Error creating object: {e}")
            return False
    
    def create_outcome(self, outcome_id: str, outcome_type: str, metadata: Dict[str, Any]) -> bool:
        """Create an Outcome node (death, injury, hospitalization, damage, arrest, etc.)."""
        if not self.driver:
            return False
        
        try:
            with self.driver.session() as session:
                query = """
                MERGE (out:Outcome {outcome_id: $outcome_id})
                SET out.type = $outcome_type,
                    out.severity = $severity,
                    out.description = $description,
                    out.created_at = COALESCE(out.created_at, datetime()),
                    out.updated_at = datetime()
                RETURN out.outcome_id
                """
                result = session.run(query, {
                    "outcome_id": outcome_id,
                    "outcome_type": outcome_type,
                    "severity": metadata.get("severity", "medium"),
                    "description": metadata.get("description", "")
                })
                result.single()
                logger.info(f"Created Outcome: {outcome_id} ({outcome_type})")
                return True
        except Exception as e:
            logger.error(f"Error creating outcome: {e}")
            return False
    
    def create_resource(self, resource_id: str, resource_type: str, metadata: Dict[str, Any]) -> bool:
        """
        Create a Resource node (police, ambulance, fire_truck, swat, bomb_squad, etc.).
        
        Args:
            resource_id: Unique resource identifier
            resource_type: Type of resource
            metadata: Resource metadata including location, status, etc.
        """
        if not self.driver:
            return False
        
        try:
            with self.driver.session() as session:
                query = """
                MERGE (r:Resource {resource_id: $resource_id})
                SET r.type = $resource_type,
                    r.status = $status,
                    r.location = $location,
                    r.lat = $lat,
                    r.lon = $lon,
                    r.unit_id = $unit_id,
                    r.capacity = $capacity,
                    r.created_at = COALESCE(r.created_at, datetime()),
                    r.updated_at = datetime()
                RETURN r.resource_id
                """
                result = session.run(query, {
                    "resource_id": resource_id,
                    "resource_type": resource_type,
                    "status": metadata.get("status", "available"),
                    "location": metadata.get("location", "unknown"),
                    "lat": metadata.get("lat", metadata.get("latitude")),
                    "lon": metadata.get("lon", metadata.get("longitude")),
                    "unit_id": metadata.get("unit_id"),
                    "capacity": metadata.get("capacity", 1)
                })
                result.single()
                logger.info(f"Created Resource: {resource_id} ({resource_type})")
                return True
        except Exception as e:
            logger.error(f"Error creating resource: {e}")
            return False
    
    def create_entity(self, entity_id: str, entity_type: str, 
                     name: str, metadata: Dict[str, Any]) -> bool:
        """
        Create or update an entity in the knowledge graph.
        Routes to appropriate typed method based on entity_type.
        
        Args:
            entity_id: Unique entity identifier
            entity_type: Entity type (must be one of the allowed types)
            name: Entity name
            metadata: Additional entity properties
        
        Returns:
            True if successful, False otherwise
        """
        # Map entity_type to specific creation method
        type_map = {
            "event": lambda: self.create_event(entity_id, metadata.get("event_type", "unknown"), metadata),
            "person": lambda: self.create_person(entity_id, name, metadata),
            "organization": lambda: self.create_organization(entity_id, name, metadata.get("org_type", "other"), metadata),
            "location": lambda: self.create_location(entity_id, name, metadata),
            "object": lambda: self.create_object(entity_id, metadata.get("object_type", entity_type), metadata),
            "weapon": lambda: self.create_object(entity_id, "weapon", metadata),
            "vehicle": lambda: self.create_object(entity_id, "vehicle", metadata),
            "outcome": lambda: self.create_outcome(entity_id, metadata.get("outcome_type", entity_type), metadata),
            "resource": lambda: self.create_resource(entity_id, metadata.get("resource_type", entity_type), metadata),
        }
        
        create_func = type_map.get(entity_type.lower())
        if create_func:
            return create_func()
        else:
            # Default fallback for unknown types
            logger.warning(f"Unknown entity type: {entity_type}, creating as generic entity")
            return self.create_person(entity_id, name, metadata)  # Fallback
    
    def create_relationship(self, from_entity_id: str, to_entity_id: str,
                          relationship_type: str, metadata: Dict[str, Any] = None) -> bool:
        """
        Create a relationship between two entities (works with any node type).
        Only uses standardized relationships from the issue requirements.
        
        Standardized Relationships:
        Core: PART_OF, HAS_EVENT, SUPPORTED_BY, DESCRIBES, MENTIONS, DERIVED_FROM
        Person: INVOLVED_IN, WITNESSED, REPORTED, RESPONDED_TO, VICTIM_OF, SUSPECT_IN, 
                PERPETRATED, RESCUED, TREATED, ARRESTED, INTERVIEWED, ESCORTED
        Object: USED_IN, POSSESSED_BY, OWNED_BY, DAMAGED_IN, DESTROYED_IN, 
                RECOVERED_FROM, LOCATED_AT
        Location: OCCURRED_AT, PRESENT_AT, TRANSPORTED_TO, EVACUATED_FROM, 
                  SEARCH_CONDUCTED_AT
        Medical: HAS_SYMPTOM, DIAGNOSED_WITH, CAUSED_BY, RESULTED_IN
        
        Args:
            from_entity_id: Source entity ID
            to_entity_id: Target entity ID
            relationship_type: Type of relationship (must be from standardized list)
            metadata: Relationship properties (including temporal info)
        
        Returns:
            True if successful, False otherwise
        """
        if not self.driver:
            return False
        
        if metadata is None:
            metadata = {}
        
        try:
            # Sanitize relationship type - only allow alphanumeric and underscore
            import re
            sanitized_type = re.sub(r'[^A-Z0-9_]', '', relationship_type.upper())
            if not sanitized_type:
                sanitized_type = "RELATED_TO"
            
            # Use comprehensive set of allowed relationships from kg_constants
            # This prevents relationship downgrading and preserves semantic meaning
            
            # Only log warning if truly non-standard, but DON'T downgrade
            if sanitized_type not in ALLOWED_RELATIONSHIPS:
                logger.warning(f"Using non-standard relationship type: {sanitized_type} - "
                             f"consider adding to ALLOWED_RELATIONSHIPS in kb/kg_constants.py")
                # DON'T map to RELATED_TO - preserve the original semantic meaning
                # This fixes the "relationship downgrading destroys meaning" issue
            
            # Extract key temporal fields for direct property storage
            temporal_context = metadata.get("temporal_context")
            temporal_start = metadata.get("temporal_start")
            temporal_end = metadata.get("temporal_end")
            evidence_timestamp = metadata.get("evidence_timestamp")
            source_evidence_id = metadata.get("source_evidence_id")
            
            # Keep other properties as JSON
            import json
            properties_json = json.dumps(metadata)
            
            with self.driver.session() as session:
                # Build dynamic WHERE clauses using shared constants
                from_where = self._build_node_match_conditions('a', 'from_id')
                to_where = self._build_node_match_conditions('b', 'to_id')
                
                # First, check if both nodes exist for better error reporting
                check_query = f"""
                OPTIONAL MATCH (a)
                WHERE {from_where}
                OPTIONAL MATCH (b)
                WHERE {to_where}
                RETURN a IS NOT NULL as from_exists, 
                       b IS NOT NULL as to_exists,
                       labels(a) as from_labels,
                       labels(b) as to_labels
                """
                check_result = session.run(check_query, {
                    "from_id": from_entity_id,
                    "to_id": to_entity_id
                })
                check_record = check_result.single()
                
                if not check_record:
                    logger.error(f"Could not query nodes for relationship validation")
                    return False
                
                from_exists = check_record["from_exists"]
                to_exists = check_record["to_exists"]
                
                if not from_exists:
                    logger.error(f"Source node not found for ID: {from_entity_id}. "
                               f"Cannot create relationship {sanitized_type}. "
                               f"Ensure the node is created before creating relationships.")
                    return False
                
                if not to_exists:
                    logger.error(f"Target node not found for ID: {to_entity_id}. "
                               f"Cannot create relationship {sanitized_type}. "
                               f"Ensure the node is created before creating relationships.")
                    return False
                
                # Log the node labels for debugging
                from_labels = check_record["from_labels"]
                to_labels = check_record["to_labels"]
                logger.debug(f"Creating relationship: {from_entity_id} ({from_labels}) "
                           f"-[{sanitized_type}]-> {to_entity_id} ({to_labels})")
                
                # Both nodes exist, now create the relationship
                # Use dynamic WHERE clauses from helper method
                query = f"""
                MATCH (a)
                WHERE {from_where}
                MATCH (b)
                WHERE {to_where}
                MERGE (a)-[r:{sanitized_type}]->(b)
                SET r.properties = $properties,
                    r.temporal_context = $temporal_context,
                    r.temporal_start = $temporal_start,
                    r.temporal_end = $temporal_end,
                    r.evidence_timestamp = $evidence_timestamp,
                    r.source_evidence_id = $source_evidence_id,
                    r.created_at = COALESCE(r.created_at, datetime()),
                    r.updated_at = datetime()
                RETURN r
                """
                
                result = session.run(query, {
                    "from_id": from_entity_id,
                    "to_id": to_entity_id,
                    "properties": properties_json,
                    "temporal_context": temporal_context,
                    "temporal_start": temporal_start,
                    "temporal_end": temporal_end,
                    "evidence_timestamp": evidence_timestamp,
                    "source_evidence_id": source_evidence_id
                })
                
                if result.single():
                    logger.info(f"✓ Created relationship: {from_entity_id} -[{sanitized_type}]-> {to_entity_id}")
                    return True
                else:
                    logger.warning(f"Relationship creation returned no result for {from_entity_id} -> {to_entity_id}")
                    return False
        except Exception as e:
            logger.error(f"Error creating relationship: {e}")
            return False
    
    def link_entity_to_case(self, entity_id: str, case_id: str, relationship_type: str = "PART_OF") -> bool:
        """
        Link an entity to a case using appropriate relationship.
        
        Args:
            entity_id: Entity identifier
            case_id: Case identifier
            relationship_type: Type of relationship (defaults to PART_OF for events, entities)
        
        Returns:
            True if successful, False otherwise
        """
        # Use the standardized create_relationship method
        return self.create_relationship(entity_id, case_id, relationship_type, {})
    
    def link_entity_to_evidence(self, entity_id: str, evidence_id: str) -> bool:
        """
        Link an entity to evidence using MENTIONS relationship.
        
        Args:
            entity_id: Entity identifier
            evidence_id: Evidence identifier
        
        Returns:
            True if successful, False otherwise
        """
        # Use MENTIONS relationship (Evidence MENTIONS Entity)
        return self.create_relationship(evidence_id, entity_id, "MENTIONS", {})
    
    # ==================== Resource Management ====================
    
    def get_available_resources(self, resource_type: Optional[str] = None, 
                               location: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Get available resources, optionally filtered by type and location.
        
        Args:
            resource_type: Optional filter by resource type
            location: Optional filter by location proximity
        
        Returns:
            List of available resources
        """
        if not self.driver:
            return []
        
        try:
            with self.driver.session() as session:
                # Build query with optional filters
                where_clauses = ["r.status = 'available'"]
                params = {}
                
                if resource_type:
                    where_clauses.append("r.type = $resource_type")
                    params["resource_type"] = resource_type
                
                if location:
                    where_clauses.append("r.location = $location")
                    params["location"] = location
                
                where_str = " AND ".join(where_clauses)
                
                query = f"""
                MATCH (r:Resource)
                WHERE {where_str}
                RETURN r.resource_id AS resource_id,
                       r.type AS type,
                       r.status AS status,
                       r.location AS location,
                       r.unit_id AS unit_id,
                       r.capacity AS capacity,
                       r.lat AS lat,
                       r.lon AS lon
                ORDER BY r.location, r.type
                """
                
                result = session.run(query, params)
                
                resources = []
                for record in result:
                    resources.append({
                        "resource_id": record["resource_id"],
                        "type": record["type"],
                        "status": record["status"],
                        "location": record["location"],
                        "unit_id": record["unit_id"],
                        "capacity": record["capacity"],
                        "lat": record.get("lat"),
                        "lon": record.get("lon")
                    })
                
                # Improved diagnostic logging
                resource_count = len(resources)
                sample_ids = [r["resource_id"] for r in resources[:5]]
                logger.debug(
                    f"get_available_resources returned {resource_count} resources "
                    f"(type={resource_type}, location={location}). "
                    f"Sample IDs: {sample_ids}"
                )
                
                return resources
        except Exception as e:
            logger.error(f"Error getting available resources: {e}")
            return []
    
    def allocate_resource(self, resource_id: str, case_id: str, 
                         event_id: Optional[str] = None) -> bool:
        """
        Allocate a resource to a case/event and update its status.
        Stores allocation metadata on the RESPONDED_TO relationship, not on Resource node.
        
        Args:
            resource_id: Resource identifier
            case_id: Case identifier
            event_id: Optional event identifier for more specific allocation
        
        Returns:
            True if successful, False otherwise
        """
        if not self.driver:
            return False
        
        try:
            with self.driver.session() as session:
                # Ensure Case node exists (robustness fix for missing Case)
                if case_id:
                    merge_case_query = """
                    MERGE (c:Case {case_id: $case_id})
                    ON CREATE SET c.created_at = datetime(), 
                                  c.status = 'open',
                                  c.auto_created = true
                    RETURN c.case_id
                    """
                    session.run(merge_case_query, {"case_id": case_id})
                    logger.debug(f"Ensured Case node exists: {case_id}")
                
                # Update resource status and create relationship with allocation metadata
                if event_id:
                    query = """
                    MATCH (r:Resource {resource_id: $resource_id})
                    MATCH (e:Event {event_id: $event_id})
                    MATCH (c:Case {case_id: $case_id})
                    WHERE r.status = 'available'
                    SET r.status = 'allocated'
                    MERGE (r)-[rel:RESPONDED_TO]->(c)
                    SET rel.case_id = $case_id,
                        rel.event_id = $event_id,
                        rel.allocated_at = datetime()
                    MERGE (r)-[rel2:RESPONDED_TO]->(e)
                    SET rel2.case_id = $case_id,
                        rel2.event_id = $event_id,
                        rel2.allocated_at = datetime()
                    RETURN r.resource_id
                    """
                    params = {
                        "resource_id": resource_id,
                        "case_id": case_id,
                        "event_id": event_id
                    }
                else:
                    query = """
                    MATCH (r:Resource {resource_id: $resource_id})
                    MATCH (c:Case {case_id: $case_id})
                    WHERE r.status = 'available'
                    SET r.status = 'allocated'
                    MERGE (r)-[rel:RESPONDED_TO]->(c)
                    SET rel.case_id = $case_id,
                        rel.allocated_at = datetime()
                    RETURN r.resource_id
                    """
                    params = {
                        "resource_id": resource_id,
                        "case_id": case_id
                    }
                
                result = session.run(query, params)
                record = result.single()
                if record:
                    logger.info(f"Allocated resource {resource_id} to case {case_id}")
                    return True
                else:
                    # Diagnostic logging when allocation fails
                    logger.warning(
                        f"Resource {resource_id} not available for allocation to case {case_id}. "
                        f"Params: {params}"
                    )
                    # Check current resource status for diagnostics
                    diag_query = """
                    MATCH (r:Resource {resource_id: $resource_id})
                    RETURN r.resource_id, r.status, r.type
                    """
                    diag_result = session.run(diag_query, {"resource_id": resource_id})
                    diag_record = diag_result.single()
                    if diag_record:
                        logger.warning(
                            f"Resource {resource_id} current state: "
                            f"status={diag_record['status']}, "
                            f"type={diag_record.get('type')}"
                        )
                    else:
                        logger.warning(f"Resource {resource_id} not found in database")
                    return False
        except Exception as e:
            logger.error(f"Error allocating resource: {e}")
            return False
    
    def allocate_resources_atomic(
        self, 
        resource_type: str, 
        case_id: str, 
        count: int, 
        location: Optional[str] = None
    ) -> List[str]:
        """
        Atomically allocate multiple resources of the same type to a case.
        This method prevents race conditions by doing the selection and allocation
        in a single transaction with proper locking.
        Stores allocation metadata on RESPONDED_TO relationship, not on Resource node.
        
        Args:
            resource_type: Type of resource to allocate (e.g., "ambulance", "police")
            case_id: Case identifier to allocate resources to
            count: Number of resources to allocate
            location: Optional location filter for proximity-based allocation
        
        Returns:
            List of allocated resource_ids (may be empty if no resources available)
        """
        if not self.driver:
            return []
        
        if count <= 0:
            return []
        
        try:
            with self.driver.session() as session:
                # Ensure Case node exists (robustness fix)
                merge_case_query = """
                MERGE (c:Case {case_id: $case_id})
                ON CREATE SET c.created_at = datetime(), 
                              c.status = 'open',
                              c.auto_created = true
                RETURN c.case_id
                """
                session.run(merge_case_query, {"case_id": case_id})
                logger.debug(f"Ensured Case node exists for atomic allocation: {case_id}")
                
                # Build query with optional location filter
                # Note: We construct WHERE clause with static strings only (no user input)
                params = {
                    "resource_type": resource_type,
                    "case_id": case_id,
                    "count": count
                }
                
                # Atomic allocation query: MATCH, SET, and MERGE in single transaction
                # Store allocation metadata on relationship, not on Resource node
                if location:
                    params["location"] = location
                    query = """
                    MATCH (r:Resource)
                    WHERE r.status = 'available' 
                      AND r.type = $resource_type
                      AND r.location = $location
                    WITH r
                    LIMIT $count
                    MATCH (c:Case {case_id: $case_id})
                    SET r.status = 'allocated'
                    MERGE (r)-[rel:RESPONDED_TO]->(c)
                    SET rel.case_id = $case_id,
                        rel.allocated_at = datetime()
                    RETURN r.resource_id AS resource_id
                    """
                else:
                    query = """
                    MATCH (r:Resource)
                    WHERE r.status = 'available' 
                      AND r.type = $resource_type
                    WITH r
                    LIMIT $count
                    MATCH (c:Case {case_id: $case_id})
                    SET r.status = 'allocated'
                    MERGE (r)-[rel:RESPONDED_TO]->(c)
                    SET rel.case_id = $case_id,
                        rel.allocated_at = datetime()
                    RETURN r.resource_id AS resource_id
                    """
                
                result = session.run(query, params)
                allocated_ids = [record["resource_id"] for record in result]
                
                logger.info(
                    f"Atomically allocated {len(allocated_ids)}/{count} {resource_type} "
                    f"resources to case {case_id}"
                )
                if len(allocated_ids) < count:
                    logger.warning(
                        f"Could only allocate {len(allocated_ids)}/{count} {resource_type} "
                        f"resources (limited availability)"
                    )
                
                return allocated_ids
        except Exception as e:
            logger.error(f"Error in atomic resource allocation: {e}")
            return []
    
    def release_resource(self, resource_id: str) -> bool:
        """
        Release a resource back to available status.
        Idempotent operation that clears relationship metadata and succeeds even if already released.
        
        Args:
            resource_id: Resource identifier
        
        Returns:
            True if successful, False otherwise
        """
        if not self.driver:
            return False
        
        try:
            with self.driver.session() as session:
                # Clear relationship metadata and set resource status to available
                # Also remove any old allocated_to_case properties for backward compatibility
                query = """
                MATCH (r:Resource {resource_id: $resource_id})
                SET r.status = 'available',
                    r.released_at = datetime(),
                    r.allocated_to_case = null,
                    r.allocated_to_event = null
                WITH r
                OPTIONAL MATCH (r)-[rel:RESPONDED_TO]->(:Case)
                WHERE rel.case_id IS NOT NULL
                REMOVE rel.case_id, rel.event_id, rel.allocated_at
                RETURN r.resource_id
                """
                result = session.run(query, {"resource_id": resource_id})
                if result.single():
                    logger.info(f"Released resource {resource_id}")
                    return True
                return False
        except Exception as e:
            logger.error(f"Error releasing resource: {e}")
            return False
    
    def release_resources_for_case(self, case_id: str) -> int:
        """
        Release all resources allocated to a specific case.
        Clears relationship metadata and sets resources to available status.
        
        Args:
            case_id: Case identifier
        
        Returns:
            Count of released resources
        """
        if not self.driver:
            return 0
        
        try:
            with self.driver.session() as session:
                query = """
                MATCH (r:Resource)-[rel:RESPONDED_TO]->(c:Case {case_id: $case_id})
                WHERE r.status = 'allocated' AND rel.case_id = $case_id
                SET r.status = 'available',
                    r.released_at = datetime(),
                    r.allocated_to_case = null,
                    r.allocated_to_event = null
                REMOVE rel.case_id, rel.event_id, rel.allocated_at
                RETURN count(r) AS count
                """
                result = session.run(query, {"case_id": case_id})
                record = result.single()
                count = record["count"] if record else 0
                logger.info(f"Released {count} resources for case {case_id}")
                return count
        except Exception as e:
            logger.error(f"Error releasing resources for case {case_id}: {e}")
            return 0
    
    def release_expired_allocations(self, minutes: int = 3) -> int:
        """
        Release resources with expired allocations (older than specified minutes).
        Safety-net reclaim function for resources that were not properly released.
        
        Args:
            minutes: Age threshold in minutes for considering allocations as expired
        
        Returns:
            Count of reclaimed resources
        """
        if not self.driver:
            return 0
        
        try:
            with self.driver.session() as session:
                query = """
                MATCH (r:Resource)-[rel:RESPONDED_TO]->(:Case)
                WHERE r.status = 'allocated' 
                  AND rel.allocated_at IS NOT NULL
                  AND duration.between(rel.allocated_at, datetime()).minutes >= $minutes
                SET r.status = 'available',
                    r.released_at = datetime(),
                    r.allocated_to_case = null,
                    r.allocated_to_event = null
                REMOVE rel.case_id, rel.event_id, rel.allocated_at
                RETURN count(r) AS count
                """
                result = session.run(query, {"minutes": minutes})
                record = result.single()
                count = record["count"] if record else 0
                if count > 0:
                    logger.warning(f"Reclaimed {count} expired resource allocations (older than {minutes} minutes)")
                return count
        except Exception as e:
            logger.error(f"Error releasing expired allocations: {e}")
            return 0
    
    def get_case_resources(self, case_id: str) -> List[Dict[str, Any]]:
        """
        Get all resources allocated to a case.
        
        Args:
            case_id: Case identifier
        
        Returns:
            List of allocated resources
        """
        if not self.driver:
            return []
        
        try:
            with self.driver.session() as session:
                query = """
                MATCH (r:Resource)-[:RESPONDED_TO]->(c:Case {case_id: $case_id})
                RETURN r.resource_id AS resource_id,
                       r.type AS type,
                       r.status AS status,
                       r.location AS location,
                       r.unit_id AS unit_id,
                       r.allocated_at AS allocated_at
                ORDER BY r.allocated_at
                """
                result = session.run(query, {"case_id": case_id})
                
                resources = []
                for record in result:
                    resources.append({
                        "resource_id": record["resource_id"],
                        "type": record["type"],
                        "status": record["status"],
                        "location": record["location"],
                        "unit_id": record["unit_id"],
                        "allocated_at": record["allocated_at"]
                    })
                
                return resources
        except Exception as e:
            logger.error(f"Error getting case resources: {e}")
            return []
    
    # ==================== Query and Visualization ====================
    
    def get_case_graph(self, case_id: str) -> Dict[str, Any]:
        """
        Get the complete knowledge graph for a case with new structure.
        
        Args:
            case_id: Case identifier
        
        Returns:
            Graph data with nodes and edges
        """
        if not self.driver:
            return {"nodes": [], "edges": []}
        
        try:
            with self.driver.session() as session:
                # Updated query to work with new entity types
                query = """
                MATCH (c:Case {case_id: $case_id})
                OPTIONAL MATCH (c)-[:SUPPORTED_BY]->(ev:Evidence)
                OPTIONAL MATCH (c)<-[:PART_OF]-(e:Event)
                OPTIONAL MATCH (c)<-[rel]-(n)
                WHERE (n:Person OR n:Location OR n:Object OR n:Organization OR 
                       n:Outcome OR n:Resource)
                WITH c, collect(DISTINCT ev) as evidence, 
                     collect(DISTINCT e) as events,
                     collect(DISTINCT n) as related_entities
                OPTIONAL MATCH path = (a)-[r]->(b)
                WHERE (a:Person OR a:Event OR a:Location OR a:Object OR a:Organization OR 
                       a:Outcome OR a:Resource OR a:Evidence)
                  AND (b:Person OR b:Event OR b:Location OR b:Object OR b:Organization OR 
                       b:Outcome OR b:Resource OR b:Evidence OR b:Case)
                  AND (a IN related_entities + events + evidence OR a = c)
                  AND (b IN related_entities + events + evidence OR b = c)
                RETURN c, evidence, events, related_entities,
                       collect(DISTINCT {
                           from_id: COALESCE(startNode(r).person_id, startNode(r).event_id, 
                                           startNode(r).location_id, startNode(r).object_id,
                                           startNode(r).org_id, startNode(r).outcome_id,
                                           startNode(r).resource_id, startNode(r).evidence_id,
                                           startNode(r).case_id),
                           to_id: COALESCE(endNode(r).person_id, endNode(r).event_id, 
                                         endNode(r).location_id, endNode(r).object_id,
                                         endNode(r).org_id, endNode(r).outcome_id,
                                         endNode(r).resource_id, endNode(r).evidence_id,
                                         endNode(r).case_id),
                           type: type(r)
                       }) as relationships
                """
                result = session.run(query, {"case_id": case_id})
                record = result.single()
                
                if not record:
                    return {"nodes": [], "edges": []}
                
                nodes = []
                edges = []
                
                # Add case node
                case_node = record["c"]
                nodes.append({
                    "id": case_id,
                    "label": f"Case: {case_node.get('domain', case_node.get('emergency_type', 'Unknown'))}",
                    "type": "case",
                    "properties": dict(case_node)
                })
                
                # Add evidence nodes
                for ev in record["evidence"]:
                    if ev:
                        ev_dict = dict(ev)
                        nodes.append({
                            "id": ev_dict.get("evidence_id"),
                            "label": f"Evidence: {ev_dict.get('type', 'Unknown')}",
                            "type": "evidence",
                            "properties": ev_dict
                        })
                        # Evidence SUPPORTED_BY relationship
                        edges.append({
                            "from": case_id,
                            "to": ev_dict.get("evidence_id"),
                            "type": "SUPPORTED_BY"
                        })
                
                # Add event nodes
                for event in record["events"]:
                    if event:
                        event_dict = dict(event)
                        nodes.append({
                            "id": event_dict.get("event_id"),
                            "label": f"Event: {event_dict.get('type', 'Unknown')}",
                            "type": "event",
                            "properties": event_dict
                        })
                
                # Add related entity nodes
                for entity in record["related_entities"]:
                    if entity:
                        entity_dict = dict(entity)
                        # Determine entity type and ID
                        entity_id = None
                        entity_type = "unknown"
                        entity_name = "Unknown"
                        
                        if "person_id" in entity_dict:
                            entity_id = entity_dict["person_id"]
                            entity_type = "person"
                            entity_name = entity_dict.get("name", "Unknown Person")
                        elif "event_id" in entity_dict:
                            entity_id = entity_dict["event_id"]
                            entity_type = "event"
                            entity_name = entity_dict.get("type", "Unknown Event")
                        elif "location_id" in entity_dict:
                            entity_id = entity_dict["location_id"]
                            entity_type = "location"
                            entity_name = entity_dict.get("name", "Unknown Location")
                        elif "object_id" in entity_dict:
                            entity_id = entity_dict["object_id"]
                            entity_type = "object"
                            entity_name = entity_dict.get("type", "Unknown Object")
                        elif "org_id" in entity_dict:
                            entity_id = entity_dict["org_id"]
                            entity_type = "organization"
                            entity_name = entity_dict.get("name", "Unknown Org")
                        elif "outcome_id" in entity_dict:
                            entity_id = entity_dict["outcome_id"]
                            entity_type = "outcome"
                            entity_name = entity_dict.get("type", "Unknown Outcome")
                        elif "resource_id" in entity_dict:
                            entity_id = entity_dict["resource_id"]
                            entity_type = "resource"
                            entity_name = entity_dict.get("type", "Unknown Resource")
                        
                        if entity_id:
                            nodes.append({
                                "id": entity_id,
                                "label": f"{entity_type.title()}: {entity_name}",
                                "type": entity_type,
                                "properties": entity_dict
                            })
                
                # Add relationships
                for rel in record["relationships"]:
                    if rel and rel["from_id"] and rel["to_id"]:
                        edges.append({
                            "from": rel["from_id"],
                            "to": rel["to_id"],
                            "type": rel["type"]
                        })
                
                return {"nodes": nodes, "edges": edges}
        except Exception as e:
            logger.error(f"Error getting case graph: {e}")
            return {"nodes": [], "edges": []}
    
    def get_all_graph_data(self) -> Dict[str, Any]:
        """
        Get all graph data for visualization.
        
        Returns:
            Complete graph with all nodes and edges
        """
        if not self.driver:
            return {"nodes": [], "edges": []}
        
        try:
            with self.driver.session() as session:
                query = """
                MATCH (n)
                OPTIONAL MATCH (n)-[r]->(m)
                RETURN collect(DISTINCT n) as nodes,
                       collect(DISTINCT {from: id(startNode(r)), to: id(endNode(r)), type: type(r), start_id: startNode(r).entity_id, end_id: endNode(r).entity_id, start_case: startNode(r).case_id, end_case: endNode(r).case_id, start_ev: startNode(r).evidence_id, end_ev: endNode(r).evidence_id}) as relationships
                """
                result = session.run(query)
                record = result.single()
                
                if not record:
                    return {"nodes": [], "edges": []}
                
                nodes = []
                edges = []
                
                # Process nodes
                for node in record["nodes"]:
                    if node:
                        node_dict = dict(node)
                        node_id = (node_dict.get("case_id") or 
                                 node_dict.get("entity_id") or 
                                 node_dict.get("evidence_id"))
                        
                        if node_id:
                            label_parts = []
                            if "case_id" in node_dict:
                                label_parts = ["Case", node_dict.get("emergency_type", "Unknown")]
                                node_type = "case"
                            elif "entity_id" in node_dict:
                                label_parts = [node_dict.get("type", "Entity"), node_dict.get("name", "Unknown")]
                                node_type = "entity"
                            elif "evidence_id" in node_dict:
                                label_parts = ["Evidence", node_dict.get("evidence_type", "Unknown")]
                                node_type = "evidence"
                            else:
                                continue
                            
                            nodes.append({
                                "id": node_id,
                                "label": ": ".join(label_parts),
                                "type": node_type,
                                "properties": node_dict
                            })
                
                # Process edges
                for rel in record["relationships"]:
                    if rel and rel.get("type"):
                        # Determine from and to IDs
                        from_id = (rel.get("start_id") or 
                                 rel.get("start_case") or 
                                 rel.get("start_ev"))
                        to_id = (rel.get("end_id") or 
                               rel.get("end_case") or 
                               rel.get("end_ev"))
                        
                        if from_id and to_id:
                            edges.append({
                                "from": from_id,
                                "to": to_id,
                                "type": rel["type"]
                            })
                
                return {"nodes": nodes, "edges": edges}
        except Exception as e:
            logger.error(f"Error getting all graph data: {e}")
            return {"nodes": [], "edges": []}
