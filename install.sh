#!/bin/bash
set -e

# Color codes for better visibility
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}=== E-Learning Smart Platform Installer ===${NC}"

# Function to check if a command exists
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# Function to print error and exit
error_exit() {
    echo -e "${RED}Error: $1${NC}" >&2
    exit 1
}

# Check for Python version
echo -e "\n${YELLOW}Checking Python version...${NC}"
if ! command_exists python3; then
    error_exit "Python 3 is not installed. Please install Python 3.8 or higher."
fi

# Install system dependencies
echo -e "\n${YELLOW}Installing system packages (may ask for sudo password)...${NC}"
if ! sudo apt-get update; then
    error_exit "Failed to update package list. Check your internet connection and try again."
fi

# Install required system packages
sudo apt-get install -y \
    python3-venv \
    python3-dev \
    build-essential \
    cmake \
    libopenblas-dev \
    liblapack-dev \
    libx11-dev \
    libgtk-3-dev \
    libsm6 \
    libxext6 \
    libxrender1 \
    pkg-config \
    libdlib-dev \
    libffi-dev \
    || error_exit "Failed to install system packages."

# Setup virtual environment
echo -e "\n${YELLOW}Setting up Python virtual environment...${NC}"
# Remove existing venv if it exists
if [ -d "venv" ]; then
    echo "Removing existing virtual environment..."
    rm -rf venv
fi

# Create new virtual environment
echo "Creating new virtual environment..."
python3 -m venv venv || error_exit "Failed to create virtual environment."

# Activate virtual environment
echo "Activating virtual environment..."
source venv/bin/activate || error_exit "Failed to activate virtual environment."

# Upgrade basic packages
echo -e "\n${YELLOW}Upgrading pip, setuptools, and wheel...${NC}"
python3 -m pip install --upgrade pip setuptools wheel || error_exit "Failed to upgrade pip, setuptools, and wheel."

# Setup sitecustomize for Python 3.13 compatibility
SITE_PACKAGES=$(python -c "import sysconfig; print(sysconfig.get_paths()['purelib'])")
echo -e "\n${YELLOW}Writing sitecustomize to patch pkgutil for Python 3.13...${NC}"
cat > "${SITE_PACKAGES}/sitecustomize.py" <<'PY'
import pkgutil, zipimport
if not hasattr(pkgutil, "ImpImporter"):
    pkgutil.ImpImporter = zipimport.zipimporter
PY

# Install Python requirements
echo -e "\n${YELLOW}Installing Python requirements...${NC}"
pip install --no-build-isolation -r requirements.txt || error_exit "Failed to install Python requirements."

# Initialize database
echo -e "\n${YELLOW}Initializing database...${NC}"
python3 - <<'PY' || error_exit "Failed to initialize database."
from app import db, create_app
app = create_app()
with app.app_context():
    db.create_all()
    # create default admin if none exists
    from models import Admin
    from werkzeug.security import generate_password_hash
    if not Admin.query.first():
        a = Admin(email='admin@college.edu', password_hash=generate_password_hash('admin123'))
        db.session.add(a)
        db.session.commit()
        print('Created default admin user:')
        print('Email: admin@college.edu')
        print('Password: admin123')
PY

# Create required directories
echo -e "\n${YELLOW}Creating required directories...${NC}"
mkdir -p encodings
mkdir -p uploaded_lectures
mkdir -p instance
mkdir -p static/uploads
mkdir -p static/temp
mkdir -p static/cache
mkdir -p static/media

# Set proper permissions
echo -e "\n${YELLOW}Setting proper permissions...${NC}"
chmod 755 encodings uploaded_lectures instance

# Installation complete
echo -e "\n${GREEN}Installation completed successfully!${NC}"
echo -e "\n${YELLOW}Important instructions:${NC}"
echo -e "1. To activate the virtual environment:"
echo -e "   ${GREEN}source venv/bin/activate${NC}"
echo -e "2. To run the application:"
echo -e "   ${GREEN}python app.py${NC}"
echo -e "   or"
echo -e "   ${GREEN}flask run --host=0.0.0.0${NC}"
echo -e "\n${YELLOW}Default admin credentials:${NC}"
echo -e "Email: ${GREEN}admin@college.edu${NC}"
echo -e "Password: ${GREEN}admin123${NC}"
echo -e "\n${RED}IMPORTANT: Please change the admin password after first login!${NC}\n"
