"""
Simple structure test that doesn't require external downloads or running services.
"""
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_project_structure():
    """Verify project structure is correct."""
    print("Testing project structure...")
    
    required_files = [
        "README.md",
        "requirements.txt",
        ".env.example",
        "ARCHITECTURE.md",
        "setup.sh",
        "run.sh",
        "kb/__init__.py",
        "kb/knowledge_base.py",
        "kb/embeddings.py",
        "agents/__init__.py",
        "agents/base_agent.py",
        "agents/emergency_call_agent.py",
        "agents/immediate_trigger_agent.py",
        "agents/alert_agent.py",
        "agents/summary_agent.py",
        "agents/investigator_module.py",
        "agents/workflow.py",
        "utils/__init__.py",
        "utils/config.py",
        "utils/state.py",
        "ui/__init__.py",
        "ui/app.py",
        "data/seed_protocols.py",
    ]
    
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    
    missing = []
    for file in required_files:
        path = os.path.join(base_dir, file)
        if not os.path.exists(path):
            missing.append(file)
            print(f" Missing: {file}")
        else:
            print(f" Found: {file}")
    
    if missing:
        print(f"\n {len(missing)} files missing!")
        return False
    else:
        print(f"\n All {len(required_files)} required files present!")
        return True


def test_basic_imports():
    """Test that basic modules can be imported."""
    print("\nTesting basic imports (without external downloads)...")
    
    try:
        from utils.config import Config
        print(" Config imported")
        
        from utils.state import EmergencyState, UrgencyLevel, EmergencyType, Role
        print(" State types imported")
        
        # Check constants
        assert UrgencyLevel.CRITICAL == "critical"
        assert EmergencyType.MEDICAL == "medical"
        assert Role.DETECTIVE == "detective"
        print(" Constants validated")
        
        return True
    except Exception as e:
        print(f" Import failed: {e}")
        return False


def test_state_creation():
    """Test creating emergency state."""
    print("\nTesting state creation...")
    
    try:
        from utils.state import EmergencyState, UrgencyLevel, EmergencyType
        
        state: EmergencyState = {
            "case_id": "TEST-001",
            "timestamp": "2026-01-15T10:00:00",
            "emergency_type": EmergencyType.FIRE,
            "urgency_level": UrgencyLevel.HIGH,
            "location": "123 Main St",
            "messages": [],
            "actions_taken": [],
            "evidence_collected": [],
            "investigation_updates": [],
            "workflow_complete": False
        }
        
        print(f" Created state for case: {state['case_id']}")
        print(f" Type: {state['emergency_type']}, Urgency: {state['urgency_level']}")
        
        return True
    except Exception as e:
        print(f" State creation failed: {e}")
        return False


def test_requirements():
    """Check requirements.txt has key dependencies."""
    print("\nChecking requirements.txt...")
    
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    req_file = os.path.join(base_dir, "requirements.txt")
    
    with open(req_file, 'r') as f:
        content = f.read()
    
    required_packages = [
        "qdrant-client",
        "langgraph",
        "langchain",
        "streamlit",
        "transformers",
        "sentence-transformers",
        "python-dotenv",
    ]
    
    missing = []
    for package in required_packages:
        if package not in content:
            missing.append(package)
            print(f" Missing package: {package}")
        else:
            print(f" Found package: {package}")
    
    if missing:
        print(f"\n {len(missing)} packages missing from requirements.txt!")
        return False
    else:
        print(f"\n All {len(required_packages)} key packages present!")
        return True


def main():
    """Run all tests."""
    print("=" * 70)
    print("PoliSpace Structure Verification")
    print("=" * 70)
    print()
    
    results = []
    
    results.append(("Project Structure", test_project_structure()))
    results.append(("Basic Imports", test_basic_imports()))
    results.append(("State Creation", test_state_creation()))
    results.append(("Requirements", test_requirements()))
    
    print()
    print("=" * 70)
    print("Test Results Summary")
    print("=" * 70)
    
    for name, passed in results:
        status = " PASSED" if passed else " FAILED"
        print(f"{name:25s} {status}")
    
    print()
    
    total = len(results)
    passed = sum(1 for _, p in results if p)
    
    print(f"Total: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n All verification tests passed!")
        print("PoliSpace structure is correct and ready to use.")
        print("\nNext steps:")
        print("1. Set up .env file with API keys")
        print("2. Install dependencies: pip install -r requirements.txt")
        print("3. Start Qdrant: docker run -p 6333:6333 qdrant/qdrant")
        print("4. Run setup: ./setup.sh")
        print("5. Start app: ./run.sh")
        return 0
    else:
        print(f"\n  {total - passed} test(s) failed.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
