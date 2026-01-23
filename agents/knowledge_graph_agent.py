"""Knowledge Graph Extraction Agent for Neo4j integration."""
import logging
import uuid
from typing import Dict, Any, List, Optional
from langchain.schema import HumanMessage, SystemMessage
from utils.config import config
from utils.llm_factory import get_llm
from kb.neo4j_store import Neo4jStore
from kb.kg_constants import CANONICAL_ENTITY_TYPES, ENTITY_TYPE_MAPPING
import json

logger = logging.getLogger(__name__)


class KnowledgeGraphAgent:
    """
    Agent that extracts entities and relationships from evidence
    and stores them in Neo4j knowledge graph.
    """
    
    def __init__(self, neo4j_store: Neo4jStore):
        """Initialize the knowledge graph agent."""
        self.llm = get_llm(model=config.FAST_MODEL, temperature=0.0)
        self.neo4j_store = neo4j_store
    
    def process_evidence(self, case_id: str, evidence_id: str, 
                        evidence_type: str, evidence_content: str,
                        metadata: Optional[Dict[str, Any]] = None) -> bool:
        """
        Process evidence to extract entities and relationships.
        
        Args:
            case_id: Case identifier
            evidence_id: Evidence identifier
            evidence_type: Type of evidence
            evidence_content: Content to analyze
            metadata: Additional metadata (including timestamp)
        
        Returns:
            True if successful, False otherwise
        """
        try:
            # Extract entities and relationships
            graph_data = self._extract_graph_data(evidence_content, evidence_type, metadata)
            
            if not graph_data:
                logger.warning(f"No graph data extracted from evidence {evidence_id}")
                return False
            
            # Store entities and relationships in Neo4j with evidence metadata
            success = self._store_in_neo4j(
                case_id, evidence_id, graph_data, metadata
            )
            
            if success:
                logger.info(f"✓ Stored knowledge graph for evidence {evidence_id}")
            
            return success
        except Exception as e:
            logger.error(f"Error processing evidence for knowledge graph: {e}")
            return False
    
    def _extract_graph_data(self, content: str, evidence_type: str,
                           metadata: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        """
        Extract entities and relationships from evidence content using standardized types.
        
        Returns:
            Dictionary with entities and relationships, or None if extraction fails
        """
        system_prompt = """You are a knowledge graph extraction expert for law enforcement evidence.
Extract entities and relationships from the provided evidence to build a structured knowledge graph.

**CRITICAL: You MUST ONLY use these entity types and relationships:**

✅ Allowed Entity Types (use exactly these):
- Case: (don't extract, provided separately)
- Event: Something that happened (robbery, explosion, arrest, surgery, fire, collapse, etc.)
- Person: Any human (victim, suspect, witness, doctor, caller, officer, etc.)
- Organization: Institution or group (hospital, police dept, fire brigade, school, company)
- Location: Physical place (building, street, park, hospital, house, store)
- Object: Physical item (gun, knife, laptop, vehicle, door, bomb, phone)
- Evidence: (don't extract, provided separately)
- Outcome: Result or impact (death, injury, hospitalization, damage, arrest, evacuation)

✅ Allowed Relationship Types (use ONLY these, EXACTLY as written):

Core Structural:
- PART_OF: Event → Case, Sub-event → Event
- HAS_EVENT: Case → Event
- SUPPORTED_BY: Case/Event ← Evidence
- DESCRIBES: Evidence → Event
- MENTIONS: Evidence → Any entity
- DERIVED_FROM: Evidence → Evidence

Person Participation & Roles:
- INVOLVED_IN: Person → Event
- WITNESSED: Person → Event
- REPORTED: Person → Event
- RESPONDED_TO: Person/Resource → Event
- VICTIM_OF: Person → Event
- SUSPECT_IN: Person → Event
- PERPETRATED: Person → Event
- RESCUED: Person → Person
- TREATED: Person(doctor) → Person(patient)
- ARRESTED: Person(officer) → Person(suspect)
- INTERVIEWED: Person(officer) → Person
- ESCORTED: Person(officer) → Person

Object / Weapon / Tool / Vehicle:
- USED_IN: Object → Event
- POSSESSED_BY: Object → Person
- OWNED_BY: Object → Person
- DAMAGED_IN: Object → Event
- DESTROYED_IN: Object → Event
- RECOVERED_FROM: Object → Location/Person
- LOCATED_AT: Object/Person → Location

Location & Movement:
- OCCURRED_AT: Event → Location
- PRESENT_AT: Person → Location
- TRANSPORTED_TO: Person/Object → Location
- EVACUATED_FROM: Person → Location
- SEARCH_CONDUCTED_AT: Organization/Person → Location

Medical-Specific:
- HAS_SYMPTOM: Person → Outcome
- DIAGNOSED_WITH: Person → Outcome
- CAUSED_BY: Outcome → Event/Object
- RESULTED_IN: Event → Outcome

Return a JSON object with:
{
  "entities": [
    {
      "id": "unique_id",
      "type": "event|person|organization|location|object|outcome",
      "name": "entity name or description",
      "properties": {
        "description": "detailed description",
        "temporal_context": "when observed/mentioned",
        "approx_age": "for person",
        "gender": "for person",
        "org_type": "for organization (police|hospital|school|company|govt|ngo|other)",
        "object_type": "for object (weapon|vehicle|tool|device|etc)",
        "outcome_type": "for outcome (death|injury|hospitalization|damage|arrest|evacuation|other)",
        "severity": "for outcome (low|medium|high|fatal)",
        "event_type": "for event (specific event name)"
      }
    }
  ],
  "relationships": [
    {
      "from": "entity_id",
      "to": "entity_id",
      "type": "USE_ONLY_ALLOWED_RELATIONSHIPS_ABOVE",
      "properties": {
        "temporal_context": "when did this relationship occur",
        "temporal_start": "start time if applicable",
        "temporal_end": "end time if applicable"
      }
    }
  ]
}

Guidelines:
1. Extract ONLY entities of allowed types (Event, Person, Organization, Location, Object, Outcome)
2. Use ONLY the allowed relationship types listed above (EXACTLY as written)
3. Include temporal information in properties when available
4. Use consistent entity IDs (lowercase with underscores)
5. Extract only what is explicitly stated or strongly implied
6. Map vehicle/weapon to Object type with appropriate object_type property
7. Map any result/impact to Outcome type

Examples:
- "Gun found at scene, belongs to John Doe"
  → gun (object, object_type: "weapon"), John Doe (person)
  → gun POSSESSED_BY John Doe

- "Robbery at Main Street, John Smith witnessed it"
  → robbery (event, event_type: "robbery"), Main Street (location), John Smith (person)
  → robbery OCCURRED_AT Main Street, John Smith WITNESSED robbery

- "Patient died from gunshot wound"
  → death (outcome, outcome_type: "death", severity: "fatal"), shooting (event, event_type: "shooting")
  → shooting RESULTED_IN death"""

        user_prompt = f"""Evidence Type: {evidence_type}

Evidence Content:
{content}"""

        if metadata:
            user_prompt += f"\n\nAdditional Metadata:\n{json.dumps(metadata, indent=2)}"
        
        user_prompt += "\n\nExtract entities and relationships as JSON using ONLY allowed types:"

        try:
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt)
            ]
            
            response = self.llm.invoke(messages)
            response_text = response.content.strip()
            
            # Parse JSON response
            if "```json" in response_text:
                response_text = response_text.split("```json")[1].split("```")[0].strip()
            elif "```" in response_text:
                response_text = response_text.split("```")[1].split("```")[0].strip()
            
            graph_data = json.loads(response_text)
            
            # Validate structure
            if "entities" not in graph_data or "relationships" not in graph_data:
                logger.warning("Invalid graph data structure")
                return None
            
            # Validate and map entity types to canonical types
            # Use shared constants from kg_constants module
            valid_entities = []
            for entity in graph_data["entities"]:
                entity_type = entity.get("type", "").lower().replace(" ", "").replace("-", "")
                
                # Check if it's in the allowed types
                if entity_type in CANONICAL_ENTITY_TYPES:
                    valid_entities.append(entity)
                    continue
                
                # Try to map the type using shared type mapping
                if entity_type in ENTITY_TYPE_MAPPING:
                    mapped_type = ENTITY_TYPE_MAPPING[entity_type]
                    if mapped_type is None:
                        # This type should not be extracted (Evidence, Case)
                        logger.warning(f"Skipping entity '{entity.get('name')}' with type '{entity.get('type')}' - "
                                     f"this should be handled as a container, not an entity")
                        continue
                    else:
                        logger.info(f"Mapped entity type '{entity.get('type')}' to '{mapped_type}' for '{entity.get('name')}'")
                        entity["type"] = mapped_type
                        valid_entities.append(entity)
                else:
                    # Unknown type - log error and skip (don't default to person)
                    logger.error(f"Unknown entity type: '{entity.get('type')}' for entity '{entity.get('name')}' - "
                               f"skipping this entity. Add to ENTITY_TYPE_MAPPING in kb/kg_constants.py "
                               f"mapping it to one of: {', '.join(sorted(CANONICAL_ENTITY_TYPES))}")
                    # Do NOT add this entity - it's better to skip than mislabel
            
            # Replace entities with validated list
            graph_data["entities"] = valid_entities
            
            logger.info(f"✓ Extracted {len(graph_data['entities'])} entities and "
                       f"{len(graph_data['relationships'])} relationships")
            
            return graph_data
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse graph extraction response: {e}")
            logger.debug(f"Response text: {response_text}")
            return None
        except Exception as e:
            logger.error(f"Error extracting graph data: {e}")
            return None
    
    def _store_in_neo4j(self, case_id: str, evidence_id: str,
                       graph_data: Dict[str, Any],
                       evidence_metadata: Optional[Dict[str, Any]] = None) -> bool:
        """
        Store extracted entities and relationships in Neo4j using new structure.
        
        CRITICAL: This method must be called AFTER the Case node is created in Neo4j.
        The case_id must refer to an existing Case node.
        
        Args:
            case_id: Case identifier (must exist as a Case node)
            evidence_id: Evidence identifier (should exist as Evidence node, or be a pseudo-ID for case summaries)
            graph_data: Extracted graph data
            evidence_metadata: Evidence metadata (including timestamp)
        
        Returns:
            True if successful, False otherwise
        """
        try:
            entities = graph_data.get("entities", [])
            relationships = graph_data.get("relationships", [])
            
            # Extract evidence timestamp for temporal tracking
            evidence_timestamp = None
            if evidence_metadata:
                evidence_timestamp = evidence_metadata.get("timestamp")
            
            # Check if evidence_id is a pseudo-ID (e.g., starts with "case_")
            # If so, we should NOT try to link entities to evidence
            is_pseudo_evidence = evidence_id.startswith("case_") or evidence_id == case_id
            
            # Create entities
            entity_map = {}
            for entity in entities:
                entity_id = entity.get("id")
                if not entity_id:
                    # Generate ID if not provided
                    entity_id = f"{entity.get('type', 'entity')}_{uuid.uuid4().hex[:8]}"
                
                # Enrich entity metadata with evidence timestamp
                entity_metadata = entity.get("properties", {}).copy()
                if evidence_timestamp:
                    entity_metadata["evidence_timestamp"] = evidence_timestamp
                entity_metadata["source_evidence_id"] = evidence_id
                
                success = self.neo4j_store.create_entity(
                    entity_id=entity_id,
                    entity_type=entity.get("type", "unknown"),
                    name=entity.get("name", "Unnamed"),
                    metadata=entity_metadata
                )
                
                if success:
                    entity_map[entity.get("id", entity_id)] = entity_id
                    
                    # Link entity to case with appropriate relationship
                    # Events use PART_OF, others use general PART_OF
                    entity_type = entity.get("type", "").lower()
                    if entity_type == "event":
                        self.neo4j_store.link_entity_to_case(entity_id, case_id, "PART_OF")
                    else:
                        # For non-event entities, link them to the case contextually
                        self.neo4j_store.link_entity_to_case(entity_id, case_id, "PART_OF")
                    
                    # CRITICAL FIX for Bug #3: Only link entity to evidence if evidence_id is NOT a pseudo-ID
                    # This prevents trying to link to non-existent Evidence nodes like "case_71e20338..."
                    if not is_pseudo_evidence:
                        # Link entity to real evidence using MENTIONS
                        self.neo4j_store.link_entity_to_evidence(entity_id, evidence_id)
                    else:
                        logger.debug(f"Skipping evidence link for pseudo-evidence {evidence_id}")
            
            # Create relationships
            for rel in relationships:
                from_id = entity_map.get(rel.get("from"))
                to_id = entity_map.get(rel.get("to"))
                rel_type = rel.get("type", "RELATED_TO")
                
                if from_id and to_id:
                    # Enrich relationship metadata with evidence timestamp
                    rel_metadata = rel.get("properties", {}).copy()
                    if evidence_timestamp:
                        rel_metadata["evidence_timestamp"] = evidence_timestamp
                    rel_metadata["source_evidence_id"] = evidence_id
                    
                    self.neo4j_store.create_relationship(
                        from_entity_id=from_id,
                        to_entity_id=to_id,
                        relationship_type=rel_type,
                        metadata=rel_metadata
                    )
            
            return True
        except Exception as e:
            logger.error(f"Error storing graph data in Neo4j: {e}")
            return False
    
    def extract_and_store_case_summary(self, case_id: str, case_description: str,
                                      metadata: Dict[str, Any]) -> bool:
        """
        Extract entities from case summary and create case node.
        
        Args:
            case_id: Case identifier
            case_description: Case description text
            metadata: Case metadata
        
        Returns:
            True if successful, False otherwise
        """
        try:
            # Create case node in Neo4j
            self.neo4j_store.create_case_node(case_id, metadata)
            
            # Extract entities from case description
            if case_description:
                graph_data = self._extract_graph_data(
                    case_description,
                    "case_summary",
                    metadata
                )
                
                if graph_data:
                    # Use a dummy evidence_id for case-level extraction
                    return self._store_in_neo4j(case_id, f"case_{case_id}", graph_data)
            
            return True
        except Exception as e:
            logger.error(f"Error extracting case summary graph: {e}")
            return False
