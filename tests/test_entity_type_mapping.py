"""Test entity type mapping improvements."""
import os
import sys

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kb.kg_constants import CANONICAL_ENTITY_TYPES, ENTITY_TYPE_MAPPING, ALLOWED_RELATIONSHIPS


def test_entity_type_mapping():
    """Test that entity type mapping works correctly."""
    print("="*60)
    print("Testing Entity Type Mapping")
    print("="*60)
    
    # Test cases
    test_entities = [
        {"type": "FireEvent", "name": "House Fire", "expected": "event"},
        {"type": "CrimeEvent", "name": "Armed Robbery", "expected": "event"},
        {"type": "firearm", "name": "Handgun", "expected": "object"},
        {"type": "Evidence", "name": "911 Call Recording", "expected": None},  # Should be skipped
        {"type": "Person", "name": "John Doe", "expected": "person"},
        {"type": "weapon", "name": "Knife", "expected": "object"},
        {"type": "collapse", "name": "Building Collapse", "expected": "event"},
        {"type": "injury", "name": "Gunshot Wound", "expected": "outcome"},
    ]
    
    passed = 0
    failed = 0
    
    for test in test_entities:
        entity_type = test["type"].lower().replace(" ", "").replace("-", "")
        entity_name = test["name"]
        expected = test["expected"]
        
        # Check if it's in the allowed types (using shared constants)
        if entity_type in CANONICAL_ENTITY_TYPES:
            result = entity_type
        # Try to map the type (using shared constants)
        elif entity_type in ENTITY_TYPE_MAPPING:
            result = ENTITY_TYPE_MAPPING[entity_type]
        else:
            result = "unknown"
        
        if result == expected:
            print(f" PASS: {test['type']} → {result} ('{entity_name}')")
            passed += 1
        else:
            print(f" FAIL: {test['type']} → {result}, expected {expected} ('{entity_name}')")
            failed += 1
    
    print("\n" + "="*60)
    print(f"Results: {passed} passed, {failed} failed")
    print("="*60)
    
    return failed == 0


def test_relationship_types():
    """Test that relationship types are properly handled."""
    print("\n" + "="*60)
    print("Testing Relationship Type Handling")
    print("="*60)
    
    # Use shared constants from kg_constants module
    
    # Test relationships that were previously problematic
    test_relationships = [
        "COMMITTED",
        "USED_WEAPON",
        "STARTED_IN",
        "TRAPPED_IN",
        "EXPERIENCED",
        "PART_OF",
        "MENTIONS",
        "OCCURRED_AT",
    ]
    
    passed = 0
    failed = 0
    
    for rel_type in test_relationships:
        if rel_type in ALLOWED_RELATIONSHIPS:
            print(f" PASS: {rel_type} is allowed")
            passed += 1
        else:
            print(f" FAIL: {rel_type} is NOT allowed (would be downgraded)")
            failed += 1
    
    print("\n" + "="*60)
    print(f"Results: {passed} passed, {failed} failed")
    print(f"Total allowed relationships: {len(ALLOWED_RELATIONSHIPS)}")
    print("="*60)
    
    return failed == 0


if __name__ == "__main__":
    print("\n Running Entity Type and Relationship Tests\n")
    
    test1_passed = test_entity_type_mapping()
    test2_passed = test_relationship_types()
    
    if test1_passed and test2_passed:
        print("\n All tests passed!")
        sys.exit(0)
    else:
        print("\n Some tests failed!")
        sys.exit(1)
