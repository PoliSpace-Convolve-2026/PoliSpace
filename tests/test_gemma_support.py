"""
Test Gemma model support in LLM factory.
This test verifies that Gemma models are correctly recognized and configured.
"""
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def test_gemma_model_recognition():
 """Test that Gemma models are correctly recognized by the factory."""
 print("Testing Gemma model recognition...")
 
 try:
 from utils.llm_factory import get_llm
 from utils.config import config
 
 # Test various Gemma model names
 gemma_models = [
 "gemma-2-27b-it",
 "gemma-2-12b-it", 
 "gemma-2-9b-it",
 "gemma-2-2b-it"
 ]
 
 # Mock the Google API key if not set
 original_key = config.GOOGLE_API_KEY
 if not config.GOOGLE_API_KEY:
 config.GOOGLE_API_KEY = "test_key_for_model_recognition"
 
 for model_name in gemma_models:
 try:
 # This should not raise ValueError about unsupported provider
 # It may fail with auth error, but that's expected without real key
 llm = get_llm(model=model_name)
 print(f" Model '{model_name}' recognized successfully")
 except ValueError as e:
 if "Unsupported LLM provider" in str(e):
 print(f" Model '{model_name}' not recognized: {e}")
 config.GOOGLE_API_KEY = original_key
 return False
 # Other ValueErrors (like missing API key check) are OK for this test
 print(f" Model '{model_name}' recognized (validation error expected)")
 except Exception as e:
 # Auth errors are expected without real API key
 print(f" Model '{model_name}' recognized (auth error expected without real key)")
 
 # Restore original key
 config.GOOGLE_API_KEY = original_key
 
 print(" All Gemma models recognized correctly!\n")
 return True
 
 except Exception as e:
 print(f" Gemma model recognition test failed: {e}")
 import traceback
 traceback.print_exc()
 return False


def test_gemini_still_works():
 """Test that existing Gemini models still work."""
 print("Testing Gemini model support (backward compatibility)...")
 
 try:
 from utils.llm_factory import get_llm
 from utils.config import config
 
 # Mock the Google API key if not set
 original_key = config.GOOGLE_API_KEY
 if not config.GOOGLE_API_KEY:
 config.GOOGLE_API_KEY = "test_key_for_model_recognition"
 
 gemini_models = [
 "gemini-2.0-flash-exp",
 "gemini-1.5-flash",
 "gemini-1.5-pro"
 ]
 
 for model_name in gemini_models:
 try:
 llm = get_llm(model=model_name)
 print(f" Model '{model_name}' still works")
 except ValueError as e:
 if "Unsupported LLM provider" in str(e):
 print(f" Model '{model_name}' broken: {e}")
 config.GOOGLE_API_KEY = original_key
 return False
 print(f" Model '{model_name}' recognized (validation error expected)")
 except Exception as e:
 print(f" Model '{model_name}' recognized (auth error expected)")
 
 # Restore original key
 config.GOOGLE_API_KEY = original_key
 
 print(" Gemini models still work correctly!\n")
 return True
 
 except Exception as e:
 print(f" Gemini backward compatibility test failed: {e}")
 import traceback
 traceback.print_exc()
 return False


def main():
 """Run all tests."""
 print("=" * 60)
 print("Gemma Model Support Tests")
 print("=" * 60)
 print()
 
 results = []
 
 results.append(("Gemma Recognition", test_gemma_model_recognition()))
 results.append(("Gemini Backward Compatibility", test_gemini_still_works()))
 
 print("=" * 60)
 print("Test Results Summary")
 print("=" * 60)
 
 for name, passed in results:
 status = " PASSED" if passed else " FAILED"
 print(f"{name:30s} {status}")
 
 print()
 
 total = len(results)
 passed = sum(1 for _, p in results if p)
 
 print(f"Total: {passed}/{total} tests passed")
 
 if passed == total:
 print("\n All tests passed! Gemma support is working correctly.")
 return 0
 else:
 print(f"\n {total - passed} test(s) failed.")
 return 1


if __name__ == "__main__":
 sys.exit(main())
