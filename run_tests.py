#!/usr/bin/env python3
"""
Test runner for UWB Synthesis project
"""

import subprocess
import sys

def run_tests():
    """Run the test suite"""
    print("Running UWB Synthesis tests...")
    
    try:
        # Try running with pytest first
        result = subprocess.run([sys.executable, '-m', 'pytest', 'test_suite/', '-v'], 
                              capture_output=True, text=True, cwd='/home/dc/uwb_synth')
        
        if result.returncode == 0:
            print("✅ All tests passed!")
            print(result.stdout)
        else:
            print("❌ Some tests failed:")
            print(result.stderr)
            return False
            
    except FileNotFoundError:
        # If pytest is not available, try unittest
        print("pytest not found, trying unittest...")
        try:
            result = subprocess.run([sys.executable, '-m', 'unittest', 'discover', 'test_suite/', '-v'], 
                                  capture_output=True, text=True, cwd='/home/dc/uwb_synth')
            
            if result.returncode == 0:
                print("✅ All tests passed!")
                print(result.stdout)
            else:
                print("❌ Some tests failed:")
                print(result.stderr)
                return False
        except Exception as e:
            print(f"Error running tests: {e}")
            return False
    
    return True

if __name__ == "__main__":
    run_tests()