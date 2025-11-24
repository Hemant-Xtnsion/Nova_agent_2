"""
Test script to verify smart name and phone extraction
"""
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from llm_service import get_llm_service

def test_extraction():
    """Test various name and phone extraction scenarios"""
    
    test_cases = [
        "hemant nikam my phone number is 7219128811",
        "John Doe 5551234567",
        "My name is Sarah Smith and you can reach me at 555-987-6543",
        "Jane Wilson",
        "9876543210",
        "Bob Jones, phone: (555) 123-4567",
    ]
    
    print("Testing Name and Phone Extraction\n" + "="*50)
    
    llm = get_llm_service()
    
    for i, test_input in enumerate(test_cases, 1):
        print(f"\nTest {i}: '{test_input}'")
        result = llm.extract_name_and_phone(test_input)
        print(f"  Name: {result.get('name')}")
        print(f"  Phone: {result.get('phone')}")
        print("-" * 50)

if __name__ == "__main__":
    test_extraction()
