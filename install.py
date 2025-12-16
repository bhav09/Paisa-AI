#!/usr/bin/env python3
"""
FinanceAI Smart Installer
Automatically detects OS and Python version, then installs all dependencies
"""

import os
import sys
import platform
import subprocess
import shutil
from pathlib import Path


class Colors:
    """ANSI color codes for terminal output"""
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    END = '\033[0m'
    BOLD = '\033[1m'


def print_header(text):
    """Print styled header"""
    print(f"\n{Colors.BOLD}{Colors.CYAN}{'=' * 60}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.CYAN}{text.center(60)}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.CYAN}{'=' * 60}{Colors.END}\n")


def print_success(text):
    """Print success message"""
    print(f"{Colors.GREEN}✓ {text}{Colors.END}")


def print_error(text):
    """Print error message"""
    print(f"{Colors.RED}✗ {text}{Colors.END}")


def print_info(text):
    """Print info message"""
    print(f"{Colors.BLUE}ℹ {text}{Colors.END}")


def print_warning(text):
    """Print warning message"""
    print(f"{Colors.YELLOW}⚠ {text}{Colors.END}")


def check_python_version():
    """Check if Python version is compatible"""
    print_info("Checking Python version...")
    
    version = sys.version_info
    version_str = f"{version.major}.{version.minor}.{version.micro}"
    
    print_info(f"Python version: {version_str}")
    
    if version.major < 3 or (version.major == 3 and version.minor < 9):
        print_error(f"Python 3.9+ required, but found {version_str}")
        print_info("Please upgrade Python: https://www.python.org/downloads/")
        return False
    
    print_success(f"Python {version_str} is compatible")
    return True


def detect_os():
    """Detect operating system"""
    print_info("Detecting operating system...")
    
    system = platform.system()
    os_name = {
        'Darwin': 'macOS',
        'Linux': 'Linux',
        'Windows': 'Windows'
    }.get(system, system)
    
    print_info(f"Operating System: {os_name}")
    print_info(f"Platform: {platform.platform()}")
    
    return system


def check_node_installed():
    """Check if Node.js is installed"""
    print_info("Checking for Node.js...")
    
    try:
        result = subprocess.run(
            ['node', '--version'],
            capture_output=True,
            text=True,
            check=True
        )
        version = result.stdout.strip()
        print_success(f"Node.js found: {version}")
        
        # Check if version is 18+
        major_version = int(version.lstrip('v').split('.')[0])
        if major_version < 18:
            print_warning(f"Node.js 18+ recommended, found {version}")
        
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        print_error("Node.js not found")
        print_info("Install Node.js from: https://nodejs.org/")
        return False


def run_command(command, cwd=None, shell=False):
    """Run a command and return success status"""
    try:
        subprocess.run(
            command,
            cwd=cwd,
            shell=shell,
            check=True,
            capture_output=True,
            text=True
        )
        return True
    except subprocess.CalledProcessError as e:
        print_error(f"Command failed: {' '.join(command) if isinstance(command, list) else command}")
        print_error(f"Error: {e.stderr}")
        return False


def setup_backend(os_type):
    """Set up backend environment and dependencies"""
    print_header("Setting Up Backend")
    
    backend_dir = Path(__file__).parent / "backend"
    if not backend_dir.exists():
        print_error("Backend directory not found!")
        return False
    
    # Create virtual environment
    print_info("Creating virtual environment...")
    venv_path = backend_dir / "venv"
    
    if venv_path.exists():
        print_warning("Virtual environment already exists, skipping creation")
    else:
        if not run_command([sys.executable, "-m", "venv", "venv"], cwd=backend_dir):
            print_error("Failed to create virtual environment")
            return False
        print_success("Virtual environment created")
    
    # Determine pip path based on OS
    if os_type == "Windows":
        pip_path = venv_path / "Scripts" / "pip.exe"
        python_path = venv_path / "Scripts" / "python.exe"
    else:
        pip_path = venv_path / "bin" / "pip"
        python_path = venv_path / "bin" / "python"
    
    # Upgrade pip
    print_info("Upgrading pip...")
    if not run_command([str(python_path), "-m", "pip", "install", "--upgrade", "pip"], cwd=backend_dir):
        print_warning("Failed to upgrade pip, continuing anyway...")
    
    # Install requirements
    print_info("Installing backend dependencies (this may take a few minutes)...")
    requirements_file = backend_dir / "requirements.txt"
    
    if not requirements_file.exists():
        print_error("requirements.txt not found!")
        return False
    
    if not run_command([str(pip_path), "install", "-r", "requirements.txt"], cwd=backend_dir):
        print_error("Failed to install backend dependencies")
        return False
    
    print_success("Backend dependencies installed")
    
    # Create .env file if it doesn't exist
    env_file = backend_dir / ".env"
    env_example = backend_dir / "env.example"
    
    if not env_file.exists():
        if env_example.exists():
            shutil.copy(env_example, env_file)
            print_success(".env file created from env.example")
            print_warning("⚠️  IMPORTANT: Edit backend/.env and add your NGC_API_KEY")
            print_info("   Get your key from: https://ngc.nvidia.com/")
        else:
            # Create basic .env file
            with open(env_file, 'w') as f:
                f.write("# NVIDIA NGC API Key\n")
                f.write("NGC_API_KEY=your_ngc_api_key_here\n")
                f.write("\n# API Configuration\n")
                f.write("API_HOST=0.0.0.0\n")
                f.write("API_PORT=8000\n")
            print_success(".env file created")
            print_warning("⚠️  IMPORTANT: Edit backend/.env and add your NGC_API_KEY")
    else:
        print_info(".env file already exists")
    
    return True


def setup_frontend(os_type):
    """Set up frontend dependencies"""
    print_header("Setting Up Frontend")
    
    frontend_dir = Path(__file__).parent / "frontend"
    if not frontend_dir.exists():
        print_error("Frontend directory not found!")
        return False
    
    # Check if node_modules exists
    node_modules = frontend_dir / "node_modules"
    if node_modules.exists():
        print_warning("node_modules already exists, skipping installation")
        return True
    
    # Detect package manager
    print_info("Installing frontend dependencies (this may take a few minutes)...")
    
    # Try pnpm first, then yarn, then npm
    package_managers = [
        (['pnpm', 'install'], 'pnpm'),
        (['yarn', 'install'], 'yarn'),
        (['npm', 'install'], 'npm')
    ]
    
    for command, pm_name in package_managers:
        # Check if package manager exists
        try:
            subprocess.run(
                [command[0], '--version'],
                capture_output=True,
                check=True
            )
            
            print_info(f"Using {pm_name}...")
            if run_command(command, cwd=frontend_dir):
                print_success(f"Frontend dependencies installed with {pm_name}")
                return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            continue
    
    print_error("Failed to install frontend dependencies")
    print_info("Make sure npm is installed: https://nodejs.org/")
    return False


def print_next_steps(os_type):
    """Print instructions for next steps"""
    print_header("Installation Complete!")
    
    print(f"{Colors.GREEN}✓ Backend setup complete{Colors.END}")
    print(f"{Colors.GREEN}✓ Frontend setup complete{Colors.END}")
    
    print(f"\n{Colors.BOLD}📋 Next Steps:{Colors.END}\n")
    
    print(f"{Colors.YELLOW}1. Configure API Key:{Colors.END}")
    print(f"   Edit backend/.env and add your NGC_API_KEY")
    print(f"   Get your key from: {Colors.CYAN}https://ngc.nvidia.com/{Colors.END}\n")
    
    print(f"{Colors.YELLOW}2. Start Backend:{Colors.END}")
    if os_type == "Windows":
        print(f"   cd backend")
        print(f"   venv\\Scripts\\activate")
        print(f"   python main.py")
    else:
        print(f"   cd backend")
        print(f"   source venv/bin/activate")
        print(f"   python main.py")
    
    print(f"\n{Colors.YELLOW}3. Start Frontend (in a new terminal):{Colors.END}")
    print(f"   cd frontend")
    print(f"   npm run dev")
    
    print(f"\n{Colors.YELLOW}4. Access the Application:{Colors.END}")
    print(f"   Frontend: {Colors.CYAN}http://localhost:3000{Colors.END}")
    print(f"   Backend API: {Colors.CYAN}http://localhost:8000{Colors.END}")
    print(f"   API Docs: {Colors.CYAN}http://localhost:8000/docs{Colors.END}")
    
    print(f"\n{Colors.BOLD}🎉 You're all set! Happy analyzing! 💰✨{Colors.END}\n")


def main():
    """Main installation flow"""
    print_header("FinanceAI Smart Installer")
    
    # Check Python version
    if not check_python_version():
        sys.exit(1)
    
    # Detect OS
    os_type = detect_os()
    
    # Check Node.js
    node_installed = check_node_installed()
    if not node_installed:
        print_warning("Node.js not found. Frontend installation will be skipped.")
        response = input(f"\n{Colors.YELLOW}Continue with backend only? (y/n): {Colors.END}").lower()
        if response != 'y':
            print_info("Installation cancelled")
            sys.exit(0)
    
    # Setup backend
    if not setup_backend(os_type):
        print_error("Backend setup failed!")
        sys.exit(1)
    
    # Setup frontend
    if node_installed:
        if not setup_frontend(os_type):
            print_warning("Frontend setup failed, but backend is ready")
            print_info("You can manually install frontend dependencies later with: cd frontend && npm install")
    
    # Print next steps
    print_next_steps(os_type)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n\n{Colors.YELLOW}Installation cancelled by user{Colors.END}")
        sys.exit(0)
    except Exception as e:
        print_error(f"Unexpected error: {str(e)}")
        sys.exit(1)

