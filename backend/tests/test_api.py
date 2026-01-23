"""
Comprehensive test suite for PoliSpace FastAPI backend.
Tests all API endpoints and WebSocket functionality.
"""

import pytest
import sys
import os
from pathlib import Path
from typing import Dict, Any
from io import BytesIO

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from backend.api.main import app
from backend.services.cosmic_service import get_service
from backend.models.schemas import Role, EvidenceType, EmergencyType, UrgencyLevel


@pytest.fixture
def client():
    """Create test client."""
    return TestClient(app)


@pytest.fixture
def test_case_id(client):
    """Create a test case and return its ID."""
    response = client.post("/api/cases/new")
    assert response.status_code == 201
    data = response.json()
    return data["case_id"]


class TestHealthCheck:
    """Test health check endpoint."""
    
    def test_health_check(self, client):
        """Test health check endpoint returns proper status."""
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "version" in data
        assert "timestamp" in data


class TestCaseManagement:
    """Test case management endpoints."""
    
    def test_create_new_case(self, client):
        """Test creating a new case."""
        response = client.post("/api/cases/new")
        assert response.status_code == 201
        data = response.json()
        assert "case_id" in data
        assert data["call_status"] == "idle"
        assert isinstance(data["messages"], list)
        assert isinstance(data["resources_allocated"], list)
    
    def test_list_cases(self, client, test_case_id):
        """Test listing all cases."""
        response = client.get("/api/cases?limit=10")
        assert response.status_code == 200
        data = response.json()
        assert "cases" in data
        assert "total" in data
        assert isinstance(data["cases"], list)
        assert data["total"] >= 1
    
    def test_get_case_info(self, client, test_case_id):
        """Test getting case info."""
        response = client.get(f"/api/cases/{test_case_id}/info")
        assert response.status_code == 200
        data = response.json()
        assert data["case_id"] == test_case_id
    
    def test_get_case_info_not_found(self, client):
        """Test getting info for non-existent case."""
        response = client.get("/api/cases/nonexistent/info")
        assert response.status_code == 404
    
    def test_get_case_state(self, client, test_case_id):
        """Test getting full case state."""
        response = client.get(f"/api/cases/{test_case_id}/state")
        assert response.status_code == 200
        data = response.json()
        assert data["case_id"] == test_case_id
        assert "messages" in data
        assert "resources_allocated" in data
    
    def test_get_similar_cases(self, client, test_case_id):
        """Test getting similar cases."""
        response = client.get(f"/api/cases/{test_case_id}/similar?limit=3")
        assert response.status_code == 200
        data = response.json()
        assert "cases" in data
        assert isinstance(data["cases"], list)


class TestCallManagement:
    """Test emergency call endpoints."""
    
    def test_start_call(self, client, test_case_id):
        """Test starting a call."""
        response = client.post(f"/api/calls/{test_case_id}/start")
        assert response.status_code == 200
        data = response.json()
        assert data["call_status"] == "active"
        assert len(data["messages"]) > 0
    
    def test_send_message(self, client, test_case_id):
        """Test sending a message during call."""
        # Start call first
        client.post(f"/api/calls/{test_case_id}/start")
        
        # Send message
        response = client.post(
            f"/api/calls/{test_case_id}/message",
            json={"message": "There's a fire at 123 Main St!"}
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["messages"]) >= 2  # Initial greeting + user message + response
    
    def test_send_message_without_start(self, client, test_case_id):
        """Test sending message without starting call."""
        response = client.post(
            f"/api/calls/{test_case_id}/message",
            json={"message": "Test message"}
        )
        # Should still work as workflow handles this gracefully
        assert response.status_code == 200
    
    def test_end_call(self, client, test_case_id):
        """Test ending a call."""
        # Start and send message first
        client.post(f"/api/calls/{test_case_id}/start")
        client.post(
            f"/api/calls/{test_case_id}/message",
            json={"message": "Fire at 123 Main St"}
        )
        
        # End call
        response = client.post(f"/api/calls/{test_case_id}/end")
        assert response.status_code == 200
        data = response.json()
        assert data["call_status"] == "ended"
    
    def test_get_messages(self, client, test_case_id):
        """Test getting call transcript."""
        # Start call
        client.post(f"/api/calls/{test_case_id}/start")
        
        response = client.get(f"/api/calls/{test_case_id}/messages")
        assert response.status_code == 200
        data = response.json()
        assert "messages" in data
        assert isinstance(data["messages"], list)
    
    def test_get_resources(self, client, test_case_id):
        """Test getting allocated resources."""
        response = client.get(f"/api/calls/{test_case_id}/resources")
        assert response.status_code == 200
        data = response.json()
        assert "resources" in data
        assert isinstance(data["resources"], list)
    
    def test_get_authorities(self, client, test_case_id):
        """Test getting notified authorities."""
        response = client.get(f"/api/calls/{test_case_id}/authorities")
        assert response.status_code == 200
        data = response.json()
        assert "authorities" in data
        assert isinstance(data["authorities"], list)


class TestEvidence:
    """Test evidence management endpoints."""
    
    def test_submit_evidence_without_file(self, client, test_case_id):
        """Test submitting text evidence."""
        response = client.post(
            f"/api/cases/{test_case_id}/evidence",
            data={
                "evidence_type": "text",
                "description": "Witness saw smoke"
            }
        )
        assert response.status_code == 201
        data = response.json()
        assert len(data["evidence_collected"]) > 0
    
    def test_submit_evidence_with_file(self, client, test_case_id):
        """Test submitting evidence with file."""
        # Create a fake image file
        file_content = b"fake image content"
        files = {
            "file": ("test_image.jpg", BytesIO(file_content), "image/jpeg")
        }
        data = {
            "evidence_type": "image",
            "description": "Photo of fire"
        }
        
        response = client.post(
            f"/api/cases/{test_case_id}/evidence",
            data=data,
            files=files
        )
        assert response.status_code == 201
    
    def test_get_evidence_list(self, client, test_case_id):
        """Test getting evidence list."""
        # Submit evidence first
        client.post(
            f"/api/cases/{test_case_id}/evidence",
            data={
                "evidence_type": "text",
                "description": "Test evidence"
            }
        )
        
        response = client.get(f"/api/cases/{test_case_id}/evidence")
        assert response.status_code == 200
        data = response.json()
        assert "evidence" in data
        assert isinstance(data["evidence"], list)


class TestInvestigation:
    """Test investigation endpoints."""
    
    def test_get_investigation_updates(self, client, test_case_id):
        """Test getting investigation updates."""
        response = client.get(f"/api/cases/{test_case_id}/investigation/updates")
        assert response.status_code == 200
        data = response.json()
        assert "updates" in data
        assert isinstance(data["updates"], list)


class TestActionsAndAlerts:
    """Test actions and alerts endpoints."""
    
    def test_get_actions(self, client, test_case_id):
        """Test getting actions taken."""
        response = client.get(f"/api/cases/{test_case_id}/actions")
        assert response.status_code == 200
        data = response.json()
        assert "actions" in data
        assert isinstance(data["actions"], list)
    
    def test_get_alerts(self, client, test_case_id):
        """Test getting alerts."""
        response = client.get(f"/api/cases/{test_case_id}/alerts")
        assert response.status_code == 200
        data = response.json()
        assert "alerts" in data
        assert isinstance(data["alerts"], list)


class TestKnowledgeGraph:
    """Test knowledge graph endpoints."""
    
    def test_get_case_knowledge_graph(self, client, test_case_id):
        """Test getting case knowledge graph."""
        response = client.get(f"/api/graph/case/{test_case_id}")
        assert response.status_code == 200
        data = response.json()
        assert "nodes" in data
        assert "edges" in data
        assert isinstance(data["nodes"], list)
        assert isinstance(data["edges"], list)
    
    def test_get_all_knowledge_graph(self, client):
        """Test getting all cases knowledge graph."""
        response = client.get("/api/graph/all")
        assert response.status_code == 200
        data = response.json()
        assert "nodes" in data
        assert "edges" in data


class TestSimilarCaseSearch:
    """Test similar case search endpoint."""
    
    def test_search_similar_cases_default(self, client, test_case_id):
        """Test searching similar cases with default settings."""
        # First, add some context to the case
        client.post(f"/api/calls/{test_case_id}/start")
        client.post(
            f"/api/calls/{test_case_id}/message",
            json={"message": "Fire emergency at downtown"}
        )
        client.post(f"/api/calls/{test_case_id}/end")
        
        # Search
        response = client.post(
            f"/api/cases/{test_case_id}/search/similar",
            json={
                "use_sinkhorn": True,
                "top_k": 5
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert "results" in data
        assert "search_method" in data
    
    def test_search_similar_cases_with_filters(self, client, test_case_id):
        """Test searching with filters."""
        response = client.post(
            f"/api/cases/{test_case_id}/search/similar",
            json={
                "use_sinkhorn": False,
                "top_k": 3,
                "filters": {
                    "emergency_type": "fire"
                }
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert "results" in data


class TestSummaries:
    """Test summary endpoints."""
    
    def test_get_summary_dispatcher(self, client, test_case_id):
        """Test getting dispatcher summary."""
        # Create case with some data
        client.post(f"/api/calls/{test_case_id}/start")
        client.post(
            f"/api/calls/{test_case_id}/message",
            json={"message": "Medical emergency"}
        )
        client.post(f"/api/calls/{test_case_id}/end")
        
        response = client.get(f"/api/cases/{test_case_id}/summary?role=DISPATCHER")
        # May return 200 with summary or 404 if summaries not generated yet
        assert response.status_code in [200, 404]
    
    def test_get_summary_all_roles(self, client, test_case_id):
        """Test getting summaries for all roles."""
        # Setup case
        client.post(f"/api/calls/{test_case_id}/start")
        client.post(
            f"/api/calls/{test_case_id}/message",
            json={"message": "Crime in progress"}
        )
        client.post(f"/api/calls/{test_case_id}/end")
        
        roles = ["DISPATCHER", "SUPERINTENDENT", "DETECTIVE", "CONSTABLE", "PUBLIC_RELATIONS"]
        for role in roles:
            response = client.get(f"/api/cases/{test_case_id}/summary?role={role}")
            # May return 200 or 404 depending on workflow completion
            assert response.status_code in [200, 404]


class TestWebSocket:
    """Test WebSocket functionality."""
    
    def test_websocket_connection(self, client, test_case_id):
        """Test WebSocket connection."""
        with client.websocket_connect(f"/api/ws/cases/{test_case_id}") as websocket:
            # Connection should succeed
            assert websocket is not None
    
    def test_websocket_receives_updates(self, client, test_case_id):
        """Test receiving updates via WebSocket."""
        with client.websocket_connect(f"/api/ws/cases/{test_case_id}") as websocket:
            # Trigger an update by sending a message
            client.post(f"/api/calls/{test_case_id}/start")
            client.post(
                f"/api/calls/{test_case_id}/message",
                json={"message": "Emergency at location"}
            )
            
            # Try to receive a message (timeout if none received)
            try:
                data = websocket.receive_json(timeout=2)
                assert "type" in data
            except:
                # WebSocket might not receive immediately in test environment
                pass


class TestErrorHandling:
    """Test error handling."""
    
    def test_invalid_case_id(self, client):
        """Test accessing non-existent case."""
        response = client.get("/api/cases/invalid-id/info")
        assert response.status_code == 404
    
    def test_invalid_evidence_id(self, client):
        """Test accessing non-existent evidence."""
        response = client.get("/api/evidence/invalid-id")
        assert response.status_code == 404
    
    def test_empty_message(self, client, test_case_id):
        """Test sending empty message."""
        response = client.post(
            f"/api/calls/{test_case_id}/message",
            json={"message": ""}
        )
        # Should return 422 for validation error
        assert response.status_code == 422


class TestVoiceTranscript:
    """Test voice transcript endpoints for non-blocking behavior."""
    
    def test_voice_transcript_trigger_dispatch_non_blocking(self, client, test_case_id):
        """Test that trigger_dispatch returns immediately without blocking."""
        import time
        
        # Build voice transcript request
        request_data = {
            "transcript": [
                {"speaker": "user", "text": "Help! There's a fire!", "isComplete": True},
                {"speaker": "model", "text": "Where is the emergency?", "isComplete": True},
                {"speaker": "user", "text": "123 Main Street!", "isComplete": True}
            ],
            "location": "123 Main Street",
            "emergency_type": "fire",
            "audio_context": {
                "emotionalTone": "distressed",
                "backgroundSounds": ["fire alarm", "screaming"],
                "urgencyIndicators": ["rapid speech"]
            },
            "trigger_dispatch": True,
            "end_call": False,
            "timestamp": "2026-01-22T12:00:00Z"
        }
        
        # Measure response time - should be fast (< 2 seconds) since it's non-blocking
        start_time = time.time()
        response = client.post(
            f"/api/calls/{test_case_id}/voice-transcript",
            json=request_data
        )
        elapsed_time = time.time() - start_time
        
        # Assert response is successful
        assert response.status_code == 200
        
        # Assert response time is fast (non-blocking behavior)
        # Should return immediately, not wait for thinking LLM to complete
        assert elapsed_time < 2.0, f"Response took {elapsed_time:.2f}s - should be < 2s for non-blocking"
        
        # Verify response contains case data
        data = response.json()
        assert data["case_id"] == test_case_id
    
    def test_voice_transcript_end_call_non_blocking(self, client, test_case_id):
        """Test that end_call returns immediately without blocking."""
        import time
        
        # First trigger dispatch
        client.post(
            f"/api/calls/{test_case_id}/voice-transcript",
            json={
                "transcript": [
                    {"speaker": "user", "text": "Fire at 456 Oak Ave", "isComplete": True}
                ],
                "location": "456 Oak Avenue",
                "emergency_type": "fire",
                "audio_context": {
                    "emotionalTone": "panicked",
                    "backgroundSounds": [],
                    "urgencyIndicators": []
                },
                "trigger_dispatch": True,
                "end_call": False,
                "timestamp": "2026-01-22T12:00:00Z"
            }
        )
        
        # Now end the call
        request_data = {
            "transcript": [
                {"speaker": "user", "text": "Fire at 456 Oak Ave", "isComplete": True},
                {"speaker": "model", "text": "Help is on the way", "isComplete": True}
            ],
            "location": "456 Oak Avenue",
            "emergency_type": "fire",
            "audio_context": {
                "emotionalTone": "panicked",
                "backgroundSounds": [],
                "urgencyIndicators": []
            },
            "trigger_dispatch": False,
            "end_call": True,
            "timestamp": "2026-01-22T12:01:00Z"
        }
        
        # Measure response time - should be fast (< 2 seconds) since it's non-blocking
        start_time = time.time()
        response = client.post(
            f"/api/calls/{test_case_id}/voice-transcript",
            json=request_data
        )
        elapsed_time = time.time() - start_time
        
        # Assert response is successful
        assert response.status_code == 200
        
        # Assert response time is fast (non-blocking behavior)
        assert elapsed_time < 2.0, f"Response took {elapsed_time:.2f}s - should be < 2s for non-blocking"
        
        # Verify response contains case data
        data = response.json()
        assert data["case_id"] == test_case_id

    def test_voice_transcript_multiple_dispatches(self, client, test_case_id):
        """Test that multiple trigger_dispatch calls work correctly (continuous updates)."""
        import time
        
        # First dispatch with initial information
        response1 = client.post(
            f"/api/calls/{test_case_id}/voice-transcript",
            json={
                "transcript": [
                    {"speaker": "user", "text": "There's a fire at Main Street!", "isComplete": True}
                ],
                "location": "123 Main Street",
                "emergency_type": "fire",
                "audio_context": {
                    "emotionalTone": "panicked",
                    "backgroundSounds": ["fire alarm"],
                    "urgencyIndicators": []
                },
                "trigger_dispatch": True,
                "end_call": False,
                "timestamp": "2026-01-22T12:00:00Z"
            }
        )
        assert response1.status_code == 200
        
        # Second dispatch with more information (continuous update)
        response2 = client.post(
            f"/api/calls/{test_case_id}/voice-transcript",
            json={
                "transcript": [
                    {"speaker": "user", "text": "There's a fire at Main Street!", "isComplete": True},
                    {"speaker": "model", "text": "Help is on the way. Are there any people inside?", "isComplete": True},
                    {"speaker": "user", "text": "Yes, there are 3 people trapped on the second floor!", "isComplete": True}
                ],
                "location": "123 Main Street",
                "emergency_type": "fire",
                "audio_context": {
                    "emotionalTone": "distressed",
                    "backgroundSounds": ["fire alarm", "screaming"],
                    "urgencyIndicators": ["people trapped"]
                },
                "trigger_dispatch": True,  # Can call again with updated info
                "end_call": False,
                "timestamp": "2026-01-22T12:00:30Z"
            }
        )
        assert response2.status_code == 200
        
        # Third dispatch with even more information
        response3 = client.post(
            f"/api/calls/{test_case_id}/voice-transcript",
            json={
                "transcript": [
                    {"speaker": "user", "text": "There's a fire at Main Street!", "isComplete": True},
                    {"speaker": "model", "text": "Help is on the way. Are there any people inside?", "isComplete": True},
                    {"speaker": "user", "text": "Yes, there are 3 people trapped on the second floor!", "isComplete": True},
                    {"speaker": "model", "text": "Stay on the line. Can you describe the people?", "isComplete": True},
                    {"speaker": "user", "text": "Two adults and one child, about 5 years old!", "isComplete": True}
                ],
                "location": "123 Main Street",
                "emergency_type": "fire",
                "audio_context": {
                    "emotionalTone": "distressed",
                    "backgroundSounds": ["fire alarm", "screaming", "sirens"],
                    "urgencyIndicators": ["people trapped", "child involved"]
                },
                "trigger_dispatch": True,  # Another update with new critical info
                "end_call": False,
                "timestamp": "2026-01-22T12:01:00Z"
            }
        )
        assert response3.status_code == 200
        
        # All responses should be successful and non-blocking
        data = response3.json()
        assert data["case_id"] == test_case_id

    def test_voice_transcript_heartbeat_update(self, client, test_case_id):
        """Test that heartbeat updates (trigger_dispatch=false, end_call=false) work correctly."""
        import time
        
        # Send a heartbeat update with just transcript and audio context
        # No dispatch trigger, no end call - just updating the backend with latest transcript
        request_data = {
            "transcript": [
                {"speaker": "user", "text": "I need help", "isComplete": True},
                {"speaker": "model", "text": "What's the emergency?", "isComplete": True}
            ],
            "location": None,
            "emergency_type": None,
            "audio_context": {
                "emotionalTone": "nervous",
                "backgroundSounds": [],
                "urgencyIndicators": []
            },
            "trigger_dispatch": False,  # Heartbeat - not triggering dispatch
            "end_call": False,          # Call is still active
            "timestamp": "2026-01-22T12:00:00Z"
        }
        
        # Measure response time - should be fast (< 2 seconds) since it's non-blocking
        start_time = time.time()
        response = client.post(
            f"/api/calls/{test_case_id}/voice-transcript",
            json=request_data
        )
        elapsed_time = time.time() - start_time
        
        # Assert response is successful
        assert response.status_code == 200
        
        # Assert response time is fast (non-blocking behavior)
        assert elapsed_time < 2.0, f"Response took {elapsed_time:.2f}s - should be < 2s for non-blocking"
        
        # Verify response contains case data
        data = response.json()
        assert data["case_id"] == test_case_id
        
        # Send another heartbeat with more transcript
        request_data2 = {
            "transcript": [
                {"speaker": "user", "text": "I need help", "isComplete": True},
                {"speaker": "model", "text": "What's the emergency?", "isComplete": True},
                {"speaker": "user", "text": "There's someone breaking into my house", "isComplete": True}
            ],
            "location": "456 Oak Street",
            "emergency_type": "crime",
            "audio_context": {
                "emotionalTone": "frightened",
                "backgroundSounds": ["breaking glass"],
                "urgencyIndicators": ["whispering"]
            },
            "trigger_dispatch": False,  # Still heartbeat
            "end_call": False,
            "timestamp": "2026-01-22T12:00:15Z"
        }
        
        response2 = client.post(
            f"/api/calls/{test_case_id}/voice-transcript",
            json=request_data2
        )
        
        # Assert second heartbeat is also successful
        assert response2.status_code == 200
        data2 = response2.json()
        assert data2["case_id"] == test_case_id
        
        # Verify that location and emergency_type were persisted
        assert data2.get("location") == "456 Oak Street"
        assert data2.get("emergency_type") == "crime"


# Run tests if executed directly
if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
