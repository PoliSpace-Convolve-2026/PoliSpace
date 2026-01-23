"""
Knowledge Graph Constants and Configurations.

This module defines the canonical entity types and relationship types
used throughout the PoliSpace knowledge graph system.
"""

# ============================================================================
# ENTITY TYPE MAPPINGS
# ============================================================================

# Canonical entity types (allowed in Neo4j)
CANONICAL_ENTITY_TYPES = {
    "event",
    "person", 
    "organization",
    "location",
    "object",
    "outcome"
}

# Entity type mapping - maps various LLM outputs to canonical types
# This prevents entities from being mislabeled due to LLM variation
ENTITY_TYPE_MAPPING = {
    # Event types - various ways LLMs might output event types
    "fireevent": "event",
    "fire_event": "event",
    "crimeevent": "event",
    "crime_event": "event",
    "medicalevent": "event",
    "medical_event": "event",
    "accidentevent": "event",
    "accident_event": "event",
    "terrorismevent": "event",
    "terrorism_event": "event",
    "naturaldisasterevent": "event",
    "natural_disaster_event": "event",
    "robbery": "event",
    "fire": "event",
    "explosion": "event",
    "collapse": "event",
    "arrest": "event",
    "surgery": "event",
    "shooting": "event",
    "stabbing": "event",
    "assault": "event",
    "burglary": "event",
    "theft": "event",
    "emergency": "event",
    "incident": "event",
    
    # Object types - weapons, vehicles, tools, devices
    "weapon": "object",
    "firearm": "object",
    "gun": "object",
    "knife": "object",
    "vehicle": "object",
    "car": "object",
    "truck": "object",
    "tool": "object",
    "device": "object",
    "improvised": "object",
    "explosive": "object",
    "bomb": "object",
    "equipment": "object",
    
    # Outcome types - results and impacts
    "condition": "outcome",
    "injury": "outcome",
    "death": "outcome",
    "hospitalization": "outcome",
    "damage": "outcome",
    "destruction": "outcome",
    "evacuation": "outcome",
    
    # Container types - these should NOT be extracted as entities
    "evidence": None,  # Evidence is a container, not an entity
    "case": None,      # Case is the top-level container
}


# ============================================================================
# RELATIONSHIP TYPES
# ============================================================================

# Comprehensive set of allowed relationship types in the knowledge graph
# Organized by category for maintainability
ALLOWED_RELATIONSHIPS = {
    # Core structural relationships
    "PART_OF",          # Event → Case, Sub-event → Event
    "HAS_EVENT",        # Case → Event
    "SUPPORTED_BY",     # Case/Event ← Evidence
    "DESCRIBES",        # Evidence → Event
    "MENTIONS",         # Evidence → Any entity
    "DERIVED_FROM",     # Evidence → Evidence
    
    # Person participation and roles
    "INVOLVED_IN",      # Person → Event
    "WITNESSED",        # Person → Event
    "REPORTED",         # Person → Event
    "RESPONDED_TO",     # Person/Resource → Event
    "VICTIM_OF",        # Person → Event
    "SUSPECT_IN",       # Person → Event
    "PERPETRATED",      # Person → Event
    "RESCUED",          # Person → Person
    "TREATED",          # Person(doctor) → Person(patient)
    "ARRESTED",         # Person(officer) → Person(suspect)
    "INTERVIEWED",      # Person(officer) → Person
    "ESCORTED",         # Person(officer) → Person
    "COMMITTED",        # Person → Event/Crime
    "TRAPPED_IN",       # Person → Location/Event
    "EXPERIENCED",      # Person → Event/Outcome
    "CALLED",           # Person → Organization/Person
    "CONTACTED",        # Person → Person/Organization
    
    # Object relationships - weapons, tools, vehicles
    "USED_IN",          # Object → Event
    "POSSESSED_BY",     # Object → Person
    "OWNED_BY",         # Object → Person
    "DAMAGED_IN",       # Object → Event
    "DESTROYED_IN",     # Object → Event
    "RECOVERED_FROM",   # Object → Location/Person
    "LOCATED_AT",       # Object/Person → Location
    "USED_WEAPON",      # Person → Object (weapon)
    "FOUND_AT",         # Object → Location
    
    # Location and movement relationships
    "OCCURRED_AT",      # Event → Location
    "PRESENT_AT",       # Person → Location
    "TRANSPORTED_TO",   # Person/Object → Location
    "EVACUATED_FROM",   # Person → Location
    "SEARCH_CONDUCTED_AT",  # Organization/Person → Location
    "STARTED_IN",       # Event → Location
    "MOVED_TO",         # Person/Object → Location
    "ESCAPED_FROM",     # Person → Location
    
    # Medical relationships
    "HAS_SYMPTOM",      # Person → Outcome
    "DIAGNOSED_WITH",   # Person → Outcome
    "CAUSED_BY",        # Outcome → Event/Object
    "RESULTED_IN",      # Event → Outcome
    
    # Organization relationships
    "EMPLOYED_BY",      # Person → Organization
    "MEMBER_OF",        # Person → Organization
    "OPERATES_AT",      # Organization → Location
    "MANAGES",          # Person/Organization → Resource/Location
    
    # Generic fallback relationships (use sparingly)
    "RELATED_TO",       # Generic relationship
    "ASSOCIATED_WITH",  # Generic association
    "CONNECTED_TO",     # Generic connection
}


# ============================================================================
# NODE ID PROPERTIES
# ============================================================================

# Map of entity labels to their ID property names
# Used for relationship creation and node matching
ENTITY_ID_PROPERTIES = {
    "Person": "person_id",
    "Event": "event_id",
    "Location": "location_id",
    "Object": "object_id",
    "Organization": "org_id",
    "Outcome": "outcome_id",
    "Resource": "resource_id",
    "Evidence": "evidence_id",
    "Case": "case_id",
}

# List of all ID properties for Cypher queries
ALL_ID_PROPERTIES = list(ENTITY_ID_PROPERTIES.values())
