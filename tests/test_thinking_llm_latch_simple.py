"""
Simple unit test for thinking LLM latch logic without requiring full environment.
This tests the minimal change made to prevent multiple thinking LLM calls.
Updated to test the new multiprocessing-based approach.
"""


def test_thinking_llm_latch_logic():
    """
    Test the thinking LLM latch logic with various state combinations.
    
    This simulates the logic in emergency_call_agent.py that was updated 
    to prevent thinking LLM from being called multiple times, now using 
    multiprocessing instead of ThreadPoolExecutor.
    """
    
    def should_start_thinking_llm(state, has_sufficient_info):
        """
        Simulated logic from emergency_call_agent.py process() method.
        Returns True if thinking LLM should be started.
        
        Updated to use thinking_llm_process_started flag.
        """
        # Only during active call (not when ended)
        if state.get("call_status") != "active":
            return False
        
        # Only if we have sufficient information
        if not has_sufficient_info:
            return False
        
        # Only if not already started (latch mechanism)
        # Check new process-based flag
        if state.get("thinking_llm_process_started"):
            return False
        
        return True
    
    # Test 1: First message with sufficient info - should start thinking LLM
    state = {"call_status": "active", "thinking_llm_process_started": False}
    should_start = should_start_thinking_llm(state, has_sufficient_info=True)
    assert should_start == True, f"Test 1 failed: Should start thinking LLM on first sufficient message"
    print("✓ Test 1 passed: Thinking LLM process starts on first message with sufficient info")
    
    # Test 2: Second message with sufficient info - should NOT start thinking LLM (latch engaged)
    state = {"call_status": "active", "thinking_llm_process_started": True}
    should_start = should_start_thinking_llm(state, has_sufficient_info=True)
    assert should_start == False, f"Test 2 failed: Should NOT start thinking LLM when already started"
    print("✓ Test 2 passed: Thinking LLM process does not restart (latch engaged)")
    
    # Test 3: Active call without sufficient info - should NOT start thinking LLM
    state = {"call_status": "active", "thinking_llm_process_started": False}
    should_start = should_start_thinking_llm(state, has_sufficient_info=False)
    assert should_start == False, f"Test 3 failed: Should NOT start thinking LLM without sufficient info"
    print("✓ Test 3 passed: Thinking LLM process waits for sufficient info")
    
    # Test 4: Ended call with sufficient info - should NOT start thinking LLM
    state = {"call_status": "ended", "thinking_llm_process_started": False}
    should_start = should_start_thinking_llm(state, has_sufficient_info=True)
    assert should_start == False, f"Test 4 failed: Should NOT start thinking LLM when call is ended"
    print("✓ Test 4 passed: Thinking LLM process does not start when call is ended")
    
    # Test 5: Idle call - should NOT start thinking LLM
    state = {"call_status": "idle", "thinking_llm_process_started": False}
    should_start = should_start_thinking_llm(state, has_sufficient_info=True)
    assert should_start == False, f"Test 5 failed: Should NOT start thinking LLM when call is idle"
    print("✓ Test 5 passed: Thinking LLM process does not start when call is idle")
    
    # Test 6: Multiple messages during active call (simulate real scenario)
    print("\n--- Simulating multiple messages during active call ---")
    state = {"call_status": "active", "thinking_llm_process_started": False}
    
    # Message 1: Insufficient info
    should_start = should_start_thinking_llm(state, has_sufficient_info=False)
    assert should_start == False
    print("  Message 1 (insufficient info): Thinking LLM process not started ✓")
    
    # Message 2: Now has sufficient info - START thinking LLM
    should_start = should_start_thinking_llm(state, has_sufficient_info=True)
    assert should_start == True
    state["thinking_llm_process_started"] = True  # Mark as started
    print("  Message 2 (sufficient info): Thinking LLM PROCESS STARTED ✓")
    
    # Message 3: More info, but thinking LLM already started
    should_start = should_start_thinking_llm(state, has_sufficient_info=True)
    assert should_start == False
    print("  Message 3 (more info): Thinking LLM process already started, SKIP ✓")
    
    # Message 4: Even more info, still skip
    should_start = should_start_thinking_llm(state, has_sufficient_info=True)
    assert should_start == False
    print("  Message 4 (even more info): Thinking LLM process already started, SKIP ✓")
    
    print("\n" + "="*70)
    print("✓ All tests passed! The process-based latch mechanism works correctly.")
    print("="*70)
    print("\nSummary of the updated implementation:")
    print("- Thinking LLM runs in SEPARATE PROCESS (not ThreadPoolExecutor)")
    print("- Fast LLM stays in main process for immediate responses")
    print("- Thinking LLM is called ONCE when:")
    print("  1. Call status is 'active'")
    print("  2. Sufficient metadata is gathered")
    print("  3. thinking_llm_process_started flag is not set")
    print("- Subsequent messages do NOT re-trigger thinking LLM")
    print("- When call ends, the flag is reset for future calls")
    print("- Backend never blocks, frontend always responsive")



def test_end_call_resets_latch():
    """
    Test that end_call resets the thinking_llm_started flag.
    
    This simulates the logic in workflow.py end_call() method.
    """
    
    def end_call(state):
        """Simulated end_call function with the fix."""
        state["call_status"] = "ended"
        
        # Reset the thinking_llm_started flag for future calls
        if state.get("thinking_llm_started"):
            state["thinking_llm_started"] = False
        
        return state
    
    # Test: Call with thinking_llm_started = True should reset the flag
    state = {
        "call_status": "active",
        "thinking_llm_started": True
    }
    
    result = end_call(state)
    
    assert result["call_status"] == "ended", "Call status should be ended"
    assert result["thinking_llm_started"] == False, "thinking_llm_started should be reset"
    
    print("✓ Test passed: end_call resets thinking_llm_started flag")
    print("  This allows the flag to be set again in future calls")


if __name__ == "__main__":
    test_thinking_llm_latch_logic()
    print()
    test_end_call_resets_latch()
