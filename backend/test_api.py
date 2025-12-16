"""
Test script to verify the backend API is working correctly
"""
import requests
import sys
import os
from pathlib import Path

BASE_URL = "http://localhost:8000"


def test_health_check():
    """Test the health check endpoint"""
    print("🔍 Testing health check...")
    try:
        response = requests.get(f"{BASE_URL}/")
        if response.status_code == 200:
            print("✅ Health check passed!")
            print(f"   Response: {response.json()}")
            return True
        else:
            print(f"❌ Health check failed with status {response.status_code}")
            return False
    except requests.exceptions.ConnectionError:
        print("❌ Cannot connect to server. Is it running on port 8000?")
        return False
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        return False


def create_sample_csv():
    """Create a sample financial CSV for testing"""
    csv_content = """Date,Revenue,Expenses,Profit,Department
2024-01-01,50000,30000,20000,Sales
2024-01-02,55000,32000,23000,Sales
2024-01-03,48000,29000,19000,Sales
2024-01-04,52000,31000,21000,Sales
2024-01-05,60000,35000,25000,Sales
2024-02-01,45000,28000,17000,Marketing
2024-02-02,47000,29000,18000,Marketing
2024-02-03,50000,30000,20000,Marketing
2024-02-04,53000,32000,21000,Marketing
2024-02-05,49000,30000,19000,Marketing"""
    
    sample_file = Path("sample_financial_data.csv")
    sample_file.write_text(csv_content)
    return sample_file


def test_upload(file_path):
    """Test document upload"""
    print(f"\n📤 Testing document upload: {file_path.name}...")
    try:
        with open(file_path, "rb") as f:
            response = requests.post(
                f"{BASE_URL}/api/upload",
                files={"file": (file_path.name, f, "text/csv")}
            )
        
        if response.status_code == 200:
            data = response.json()
            print("✅ Upload successful!")
            print(f"   Document ID: {data['document_id']}")
            print(f"   Filename: {data['filename']}")
            print(f"   Preview: {data['preview'][:100]}...")
            return data['document_id']
        else:
            print(f"❌ Upload failed with status {response.status_code}")
            print(f"   Response: {response.text}")
            return None
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        return None


def test_query(doc_id):
    """Test Q&A query"""
    print(f"\n💬 Testing Q&A query...")
    try:
        query_data = {
            "query": "What is the total revenue across all departments?",
            "document_ids": [doc_id] if doc_id else None,
            "enable_thinking": True
        }
        
        response = requests.post(
            f"{BASE_URL}/api/query",
            json=query_data
        )
        
        if response.status_code == 200:
            data = response.json()
            print("✅ Query successful!")
            print(f"   Answer: {data['answer'][:200]}...")
            if data.get('reasoning'):
                print(f"   Reasoning: {data['reasoning'][:100]}...")
            print(f"   Sources: {data['sources']}")
            return True
        else:
            print(f"❌ Query failed with status {response.status_code}")
            print(f"   Response: {response.text}")
            return False
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        return False


def test_list_documents():
    """Test listing documents"""
    print(f"\n📋 Testing document list...")
    try:
        response = requests.get(f"{BASE_URL}/api/documents")
        
        if response.status_code == 200:
            data = response.json()
            print("✅ List documents successful!")
            print(f"   Found {len(data['documents'])} document(s)")
            for doc in data['documents']:
                print(f"   - {doc['filename']} (ID: {doc['id']})")
            return True
        else:
            print(f"❌ List failed with status {response.status_code}")
            return False
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        return False


def main():
    """Run all tests"""
    print("=" * 60)
    print("🧪 Financial Q&A Backend API Test Suite")
    print("=" * 60)
    
    # Check if server is running
    if not test_health_check():
        print("\n⚠️  Please start the server with: python main.py")
        sys.exit(1)
    
    # Create sample CSV
    print("\n📝 Creating sample financial data...")
    sample_file = create_sample_csv()
    print(f"✅ Created {sample_file}")
    
    # Test upload
    doc_id = test_upload(sample_file)
    
    if doc_id:
        # Test query
        test_query(doc_id)
        
        # Test list
        test_list_documents()
    
    # Cleanup
    print("\n🧹 Cleaning up...")
    if sample_file.exists():
        sample_file.unlink()
        print(f"✅ Removed {sample_file}")
    
    print("\n" + "=" * 60)
    print("✨ Test suite completed!")
    print("=" * 60)


if __name__ == "__main__":
    main()

