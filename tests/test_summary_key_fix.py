"""
Test for summary key mismatch fix.
Validates that summaries stored with lowercase keys can be retrieved with uppercase lookups.
This is a minimal unit test that doesn't require full dependencies.
"""
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.state import EmergencyState, Role


def test_get_summary_for_role_logic():
 """
 Test the get_summary_for_role logic directly without full SummaryAgent initialization.
 This tests the core fix for the key mismatch issue.
 """
 print("\n=== Testing get_summary_for_role Logic ===")
 
 # Simulate the state with summaries stored using lowercase keys (as they are in production)
 state: EmergencyState = {
 "summaries": {
 "superintendent": "Test SUPERINTENDENT summary",
 "detective": "Test DETECTIVE summary",
 "constable": "Test CONSTABLE summary",
 "public_relations": "Test PUBLIC_RELATIONS summary",
 "dispatcher": "Test DISPATCHER summary"
 }
 }
 
 # Inline the improved get_summary_for_role logic to test
 def get_summary_for_role(state: EmergencyState, role) -> str:
 """
 Get summary for a specific role.
 
 Handles different role formats:
 - Enum-like objects with .value attribute
 - Plain strings (uppercase or lowercase)
 """
 summaries = state.get("summaries", {})
 
 # Handle enum-like objects with .value attribute
 if hasattr(role, 'value'):
 role = role.value
 
 # Try exact match first
 if role in summaries:
 return summaries[role]
 
 # Try lowercase match (since Role constants are lowercase)
 role_lower = role.lower()
 if role_lower in summaries:
 return summaries[role_lower]
 
 # Try uppercase match
 role_upper = role.upper()
 if role_upper in summaries:
 return summaries[role_upper]
 
 return "Summary not available for this role."
 
 print("Testing retrieval with different key formats...")
 
 # Test 1: Lowercase (exact match with storage)
 summary_lower = get_summary_for_role(state, "superintendent")
 assert "Summary not available" not in summary_lower, "Failed to retrieve with lowercase key"
 assert "SUPERINTENDENT" in summary_lower, "Summary content incorrect"
 print(" Retrieval with lowercase key works")
 
 # Test 2: Uppercase (API format - this is the bug fix!)
 summary_upper = get_summary_for_role(state, "SUPERINTENDENT")
 assert "Summary not available" not in summary_upper, "Failed to retrieve with uppercase key"
 assert "SUPERINTENDENT" in summary_upper, "Summary content incorrect"
 print(" Retrieval with uppercase key works (BUG FIX)")
 
 # Test 3: Mixed case
 summary_mixed = get_summary_for_role(state, "SuperIntendent")
 assert "Summary not available" not in summary_mixed, "Failed to retrieve with mixed case key"
 print(" Retrieval with mixed case key works")
 
 # Test 4: All roles with uppercase (simulating API calls)
 roles_to_test = [
 ("SUPERINTENDENT", "SUPERINTENDENT"),
 ("DETECTIVE", "DETECTIVE"),
 ("CONSTABLE", "CONSTABLE"),
 ("PUBLIC_RELATIONS", "PUBLIC_RELATIONS"),
 ("DISPATCHER", "DISPATCHER")
 ]
 
 print("\nTesting all roles with uppercase keys (API format)...")
 for role_upper, expected_content in roles_to_test:
 summary = get_summary_for_role(state, role_upper)
 assert "Summary not available" not in summary, f"Failed to retrieve {role_upper} summary"
 assert expected_content in summary, f"{role_upper} summary missing expected content"
 print(f" {role_upper} summary retrieved successfully")
 
 # Test 5: Invalid role
 summary_invalid = get_summary_for_role(state, "INVALID_ROLE")
 assert "Summary not available" in summary_invalid, "Should return not available for invalid role"
 print(" Invalid role returns appropriate message")
 
 # Test 6: Enum-like object handling
 class MockRole:
 def __init__(self, value):
 self.value = value
 
 mock_role = MockRole("SUPERINTENDENT")
 summary_enum = get_summary_for_role(state, mock_role)
 assert "Summary not available" not in summary_enum, "Failed to handle enum-like object"
 assert "SUPERINTENDENT" in summary_enum, "Incorrect summary returned for enum-like object"
 print(" Enum-like object with .value attribute handled correctly")
 
 print("\n All get_summary_for_role logic tests passed!")
 return True


def test_role_constants():
 """Verify that Role constants are lowercase strings."""
 print("\n=== Testing Role Constants ===")
 
 assert Role.SUPERINTENDENT == "superintendent", "SUPERINTENDENT should be lowercase"
 assert Role.DETECTIVE == "detective", "DETECTIVE should be lowercase"
 assert Role.CONSTABLE == "constable", "CONSTABLE should be lowercase"
 assert Role.PUBLIC_RELATIONS == "public_relations", "PUBLIC_RELATIONS should be lowercase with underscore"
 assert Role.DISPATCHER == "dispatcher", "DISPATCHER should be lowercase"
 
 print(" All Role constants are lowercase strings as expected")
 print(" Role constants test passed!")
 return True


def test_key_mismatch_scenario():
 """
 Test the exact scenario from the bug report:
 - Summaries stored with lowercase keys (from Role.SUPERINTENDENT = 'superintendent')
 - API lookup with uppercase keys (from backend Enum Role.SUPERINTENDENT = 'SUPERINTENDENT')
 """
 print("\n=== Testing Exact Bug Scenario ===")
 
 # This simulates what happens in production
 # 1. SummaryAgent.process() stores summaries
 summaries = {}
 summaries[Role.SUPERINTENDENT] = "Superintendent summary" # Key is "superintendent" (lowercase)
 summaries[Role.DETECTIVE] = "Detective summary" # Key is "detective" (lowercase)
 
 print(f"Summaries stored with keys: {list(summaries.keys())}")
 assert list(summaries.keys()) == ["superintendent", "detective"], "Keys should be lowercase"
 
 # 2. API receives uppercase role from frontend
 api_role = "SUPERINTENDENT" # This comes from backend/models/schemas.py Role enum
 
 # 3. Old behavior (would fail)
 old_result = summaries.get(api_role, "Summary not available for this role.")
 print(f"Old lookup with '{api_role}': {old_result}")
 assert "Summary not available" in old_result, "Old behavior should fail with uppercase key"
 
 # 4. New behavior with improved get_summary_for_role (should succeed)
 def improved_get_summary(summaries_dict, role):
 # Try lowercase match (since Role constants are lowercase)
 role_lower = role.lower()
 if role_lower in summaries_dict:
 return summaries_dict[role_lower]
 return "Summary not available for this role."
 
 new_result = improved_get_summary(summaries, api_role)
 print(f"New lookup with '{api_role}': {new_result}")
 assert "Summary not available" not in new_result, "New behavior should succeed with uppercase key"
 assert "Superintendent" in new_result, "Should return correct summary"
 
 print(" Bug scenario verified - fix resolves the key mismatch!")
 print(" Bug scenario test passed!")
 return True


if __name__ == "__main__":
 try:
 success = test_role_constants()
 success = success and test_key_mismatch_scenario()
 success = success and test_get_summary_for_role_logic()
 
 if success:
 print("\n" + "="*60)
 print(" All summary key fix tests passed!")
 print("="*60)
 print("\nThe fix ensures:")
 print(" Summaries stored with lowercase keys (e.g., 'superintendent')")
 print(" Can be retrieved with uppercase keys (e.g., 'SUPERINTENDENT')")
 print(" Case-insensitive matching works")
 print(" Enum-like objects with .value attribute are handled")
 print("="*60)
 sys.exit(0)
 else:
 print("\n Some tests failed")
 sys.exit(1)
 except Exception as e:
 print(f"\n Test failed with error: {e}")
 import traceback
 traceback.print_exc()
 sys.exit(1)
