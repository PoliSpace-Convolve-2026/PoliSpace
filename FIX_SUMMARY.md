# Fix Summary: Multiple Workflow Executions on end_call

## Problem
When the user tried to end a call, the system would:
1. Execute the full workflow (trigger → alert → investigate → summarize)
2. If end_call was invoked again (due to retries or user clicking multiple times), it would re-run the entire workflow
3. This caused:
   - Investigators to be called multiple times
   - Resource allocation to be attempted repeatedly
   - Frontend and backend to hang due to excessive processing

## Root Cause
The routing logic in `agents/workflow.py` only checked:
```python
if state.get("call_status") == "ended":
    return "trigger"  # Always triggers workflow
```

This meant every time end_call was invoked with call_status="ended", the workflow would run again.

## Solution
Added a check for the `workflow_complete` flag:
```python
if state.get("call_status") == "ended" and not state.get("workflow_complete"):
    return "trigger"  # Only triggers if workflow hasn't completed
return "continue"      # Skip if already complete
```

Now:
- **First end_call**: Routes to "trigger", runs full workflow, sets workflow_complete=True
- **Subsequent end_calls**: Routes to "continue", skips workflow execution

## Changes Made
### File: agents/workflow.py
**Line 99**: Added `and not state.get("workflow_complete")` condition to the routing check

This is a minimal, surgical change that leverages the existing workflow_complete flag (already set by summary_agent.py).

## Tests
Created comprehensive tests in `tests/test_routing_logic.py` that verify:
- Active calls route to "continue"
- Ended calls without completed workflow route to "trigger"
- **Ended calls with completed workflow route to "continue" (THE FIX)**
- Edge cases with missing flags

## Security & Review
✅ CodeQL scan: 0 vulnerabilities found
✅ Code review: Passed with minor style suggestions (addressed)
✅ Tests: All passing

## Impact
This fix prevents:
- Multiple investigator module executions
- Repeated resource allocation attempts
- Frontend hanging during end_call operations
- Backend overload from redundant workflow processing

The user can now safely click "end call" multiple times without triggering duplicate workflows.
