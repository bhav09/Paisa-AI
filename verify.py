#!/usr/bin/env python3
"""
Quick verification script to check installation
"""

import os
import sys
from pathlib import Path


def check_backend():
    """Check if backend is properly set up"""
    backend_dir = Path(__file__).parent / "backend"
    
    checks = {
        "Backend directory exists": backend_dir.exists(),
        "requirements.txt exists": (backend_dir / "requirements.txt").exists(),
        "main.py exists": (backend_dir / "main.py").exists(),
        "config.py exists": (backend_dir / "config.py").exists(),
        "services/ directory exists": (backend_dir / "services").exists(),
        ".env file exists": (backend_dir / ".env").exists(),
    }
    
    return checks


def check_frontend():
    """Check if frontend is properly set up"""
    frontend_dir = Path(__file__).parent / "frontend"
    
    checks = {
        "Frontend directory exists": frontend_dir.exists(),
        "package.json exists": (frontend_dir / "package.json").exists(),
        "app/ directory exists": (frontend_dir / "app").exists(),
        "components/ directory exists": (frontend_dir / "components").exists(),
    }
    
    return checks


def main():
    """Main verification"""
    print("🔍 Verifying FinanceAI Installation\n")
    
    # Check backend
    print("📦 Backend:")
    backend_checks = check_backend()
    for name, passed in backend_checks.items():
        symbol = "✓" if passed else "✗"
        print(f"  {symbol} {name}")
    
    # Check frontend
    print("\n📦 Frontend:")
    frontend_checks = check_frontend()
    for name, passed in frontend_checks.items():
        symbol = "✓" if passed else "✗"
        print(f"  {symbol} {name}")
    
    # Overall status
    all_passed = all(backend_checks.values()) and all(frontend_checks.values())
    
    print("\n" + "=" * 50)
    if all_passed:
        print("✅ All checks passed!")
        print("\n⚠️  Don't forget to:")
        print("   1. Add your NGC_API_KEY to backend/.env")
        print("   2. Run: cd backend && python main.py")
        print("   3. Run: cd frontend && npm run dev")
    else:
        print("⚠️  Some checks failed")
        print("   Run: python install.py")
    print("=" * 50)


if __name__ == "__main__":
    main()

