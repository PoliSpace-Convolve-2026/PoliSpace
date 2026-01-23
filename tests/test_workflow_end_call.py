"""
Test for workflow end_call behavior to ensure it doesn't re-run after completion.
"""
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.workflow import PoliSpaceWorkflow
from utils.state import EmergencyState


def test_end_call_does_not_rerun_workflow():
    """
    Test that calling end_call multiple times does not re-run the workflow.
    
    This test verifies that:
    1. First end_call triggers the full workflow
    2. Subsequent end_calls do not re-trigger the workflow
    3. The workflow_complete flag prevents re-execution
    """
    workflow = PoliSpaceWorkflow()
    
    # Create a new case
    state = workflow.start_new_case()
    assert state["call_status"] == "idle"
    assert not state["workflow_complete"]
    
    # Start call
    state = workflow.start_call(state)
    assert state["call_status"] == "active"
    
    # Send a message to trigger metadata extraction
    state = workflow.process_message(state, "There's a crime at Brooklyn Street, someone is hurt!")
    assert state["call_status"] == "active"
    
    # End call - this should trigger the full workflow
    state = workflow.end_call(state)
    
    # After workflow completes, these should be set
    assert state["call_status"] == "ended"
    assert state["workflow_complete"] == True
    
    # Store initial state for comparison
    initial_investigation_count = len(state.get("investigation_updates", []))
    initial_actions_count = len(state.get("actions_taken", []))
    
    # Call end_call again - this should NOT re-run the workflow
    state_after_second_call = workflow.end_call(state)
    
    # Verify workflow was not re-executed
    assert state_after_second_call["workflow_complete"] == True
    assert state_after_second_call["call_status"] == "ended"
    
    # Investigation updates and actions should not have increased
    # (they would increase if workflow ran again)
    second_investigation_count = len(state_after_second_call.get("investigation_updates", []))
    second_actions_count = len(state_after_second_call.get("actions_taken", []))
    
    # The counts should be the same - no additional workflow execution
    assert second_investigation_count == initial_investigation_count, \
        f"Investigation updates increased from {initial_investigation_count} to {second_investigation_count}"
    assert second_actions_count == initial_actions_count, \
        f"Actions taken increased from {initial_actions_count} to {second_actions_count}"
    
    print("✓ Test passed: end_call does not re-run workflow after completion")


def test_route_from_call_logic():
    """
    Test the _route_from_call logic directly.
    
    This ensures the routing function properly checks workflow_complete flag.
    """
    workflow = PoliSpaceWorkflow()
    
    # Test 1: Active call should route to "continue"
    state = {"call_status": "active", "workflow_complete": False}
    route = workflow._route_from_call(state)
    assert route == "continue", f"Expected 'continue' for active call, got '{route}'"
    
    # Test 2: Ended call without completed workflow should route to "trigger"
    state = {"call_status": "ended", "workflow_complete": False}
    route = workflow._route_from_call(state)
    assert route == "trigger", f"Expected 'trigger' for ended call, got '{route}'"
    
    # Test 3: Ended call with completed workflow should route to "continue"
    state = {"call_status": "ended", "workflow_complete": True}
    route = workflow._route_from_call(state)
    assert route == "continue", f"Expected 'continue' for completed workflow, got '{route}'"
    
    # Test 4: Idle call should route to "continue"
    state = {"call_status": "idle", "workflow_complete": False}
    route = workflow._route_from_call(state)
    assert route == "continue", f"Expected 'continue' for idle call, got '{route}'"
    
    print("✓ Test passed: _route_from_call routing logic is correct")


if __name__ == "__main__":
    # Run tests
    test_route_from_call_logic()
    test_end_call_does_not_rerun_workflow()
    print("\n✓ All tests passed!")
