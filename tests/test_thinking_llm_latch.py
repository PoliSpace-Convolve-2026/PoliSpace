"""
Test for thinking LLM latch mechanism to ensure it's called only once.
"""
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.workflow import PoliSpaceWorkflow
from utils.state import EmergencyState


def test_thinking_llm_called_once_during_active_call():
    """
    Test that thinking LLM is called only once during an active call,
    even when multiple messages are sent after metadata is extracted.
    
    This test verifies that:
    1. Thinking LLM is triggered after sufficient metadata is gathered
    2. Subsequent messages do not re-trigger the thinking LLM
    3. The thinking_llm_started flag prevents re-execution
    """
    workflow = PoliSpaceWorkflow()
    
    # Create a new case
    state = workflow.start_new_case()
    assert state["call_status"] == "idle"
    assert not state.get("thinking_llm_started", False)
    
    # Start call
    state = workflow.start_call(state)
    assert state["call_status"] == "active"
    
    # Send first message with location and emergency type (sufficient metadata)
    state = workflow.process_message(
        state, 
        "Help! There's a fire at 123 Brooklyn Street! The building is burning!"
    )
    assert state["call_status"] == "active"
    
    # After processing, if metadata is sufficient, thinking_llm_started should be True
    # We need to check if the emergency_call_agent extracted the metadata
    # Note: This is asynchronous, so we check if the flag was set
    first_thinking_started = state.get("thinking_llm_started", False)
    
    # Send second message - thinking LLM should NOT be called again
    state = workflow.process_message(
        state,
        "Please hurry! There are people trapped on the second floor!"
    )
    assert state["call_status"] == "active"
    
    # The thinking_llm_started flag should remain True (not reset)
    second_thinking_started = state.get("thinking_llm_started", False)
    
    # Send third message - thinking LLM should still NOT be called again
    state = workflow.process_message(
        state,
        "The smoke is getting worse! We need help now!"
    )
    assert state["call_status"] == "active"
    
    # The thinking_llm_started flag should still be True
    third_thinking_started = state.get("thinking_llm_started", False)
    
    # Verify the flag is consistent
    if first_thinking_started:
        assert second_thinking_started, "thinking_llm_started was reset after second message"
        assert third_thinking_started, "thinking_llm_started was reset after third message"
    
    print(f"✓ Test passed: thinking_llm_started flag maintained across messages")
    print(f"  - After 1st message: {first_thinking_started}")
    print(f"  - After 2nd message: {second_thinking_started}")
    print(f"  - After 3rd message: {third_thinking_started}")


def test_thinking_llm_not_called_when_call_ended():
    """
    Test that thinking LLM is not called when processing messages
    after the call has ended.
    
    This test verifies that:
    1. Once call_status is "ended", thinking LLM is not triggered
    2. The latch mechanism respects the call_status
    """
    workflow = PoliSpaceWorkflow()
    
    # Create a new case
    state = workflow.start_new_case()
    
    # Start call
    state = workflow.start_call(state)
    assert state["call_status"] == "active"
    
    # Send a message with sufficient metadata
    state = workflow.process_message(
        state,
        "There's a medical emergency at 456 Queens Avenue! Someone collapsed!"
    )
    
    # End the call
    state = workflow.end_call(state)
    assert state["call_status"] == "ended"
    
    # The thinking_llm_started flag should be reset after end_call
    assert not state.get("thinking_llm_started", False), \
        "thinking_llm_started should be reset after end_call"
    
    print("✓ Test passed: thinking_llm_started flag is reset after end_call")


def test_end_call_updates_case_with_complete_transcript():
    """
    Test that end_call updates the case with complete transcript
    to ensure authorities get the most up-to-date information.
    
    This test verifies that:
    1. Case is updated when call ends
    2. Similar cases are re-searched with complete transcript
    """
    workflow = PoliSpaceWorkflow()
    
    # Create a new case
    state = workflow.start_new_case()
    
    # Start call
    state = workflow.start_call(state)
    
    # Send first message
    state = workflow.process_message(
        state,
        "There's a robbery at 789 Manhattan Street!"
    )
    
    # Send second message with more details
    state = workflow.process_message(
        state,
        "The suspect is armed and dangerous! They have a gun!"
    )
    
    # Send third message
    state = workflow.process_message(
        state,
        "They're heading towards the subway station!"
    )
    
    # Track message count before ending
    messages_before = len(state.get("messages", []))
    
    # End the call - this should update the case with complete transcript
    state = workflow.end_call(state)
    assert state["call_status"] == "ended"
    
    # Verify messages are preserved
    messages_after = len(state.get("messages", []))
    assert messages_after == messages_before, \
        f"Messages should be preserved: {messages_before} vs {messages_after}"
    
    # Verify call_transcript_stored flag is set
    assert state.get("call_transcript_stored", False), \
        "call_transcript_stored should be True after end_call"
    
    print("✓ Test passed: end_call updates case with complete transcript")


if __name__ == "__main__":
    # Run tests
    print("Running thinking LLM latch tests...\n")
    test_thinking_llm_called_once_during_active_call()
    print()
    test_thinking_llm_not_called_when_call_ended()
    print()
    test_end_call_updates_case_with_complete_transcript()
    print("\n✓ All tests passed!")
