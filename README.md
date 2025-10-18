# E-Learning Smart Platform

A comprehensive e-learning platform with facial recognition authentication, integrated course management, live lecture capabilities, discussions, and assignment management.

## Features

- 👨‍🎓 Smart Learning Management System
- 👤 Secure Facial Recognition Authentication
- 🎥 Live Online Lectures & Virtual Classrooms
- 📚 Digital Course Material Management
- 📊 Student Progress Tracking
- ✅ Smart Attendance System
- 🎯 Course Progress Analytics
- 👨‍🏫 Interactive Admin Dashboard
- 🔒 Advanced Security Features
- 📱 Real-time Student Engagement
- 📝 Assignment Management
- 💬 Discussion Forums

## Prerequisites

- Python 3.13+
- SQLite3
- Webcam access for facial recognition
- Required system libraries for dlib and OpenCV

### System Dependencies (Ubuntu/Debian)

```bash
sudo apt-get update
sudo apt-get install -y \
    python3-dev \
    python3-pip \
    python3-venv \
    cmake \
    build-essential \
    pkg-config \
    libx11-dev \
    libatlas-base-dev \
    libgtk-3-dev \
    libboost-python-dev \
    libjpeg-dev \
    libopenblas-dev \
    liblapack-dev
```

## Installation

1. Clone the repository:
   ```bash
   git clone <repository-url>
   cd "E-Learning Platform GP"
   ```

2. Run the installation script:
   ```bash
   ./install.sh
   ```
   Or manually set up:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

3. Initialize the database:
   ```bash
   python3 app.py
   ```

## Default Admin Credentials

- Email: admin@example.com
- Password: admin123

## Project Structure

```
e-learning_platform/
├── app.py              # Main application file
├── face_utils.py       # Facial recognition utilities
├── lecture_utils.py    # Lecture management utilities
├── lecture_scheduler.py # Lecture scheduling system
├── models.py           # Database models
├── requirements.txt    # Python dependencies
├── routes/            # Route handlers
│   ├── admin_courses.py
│   ├── assignments.py
│   └── discussions.py
├── static/            # Static files
│   ├── css/          # Stylesheets
│   ├── js/           # JavaScript files
│   └── images/       # Image assets
├── templates/         # HTML templates
│   ├── assignments/  # Assignment templates
│   └── discussions/  # Discussion templates
├── encodings/         # Facial recognition data
├── uploads/          # User uploads
│   └── assignments/  # Assignment submissions
├── uploaded_lectures/ # Course materials
└── instance/         # Instance-specific data
```

## Features Details

### For Students
- Secure facial recognition authentication
- Interactive course enrollment
- Virtual classroom participation
- Digital course materials access
- Live lecture attendance
- Progress tracking
- Assignment submission and management
- Participation in discussion forums
- Real-time engagement analytics
- Course completion tracking
- Automated attendance tracking

### For Administrators
- Comprehensive course management
- Student progress monitoring
- Virtual classroom scheduling
- Content management system
- Performance analytics
- Automated attendance tracking
- Student engagement metrics
- Assignment creation and grading
- Discussion forum moderation
- Resource management
- Course analytics dashboard
- Security management

## Security Features

- Face anti-spoofing measures
- Password hashing with PBKDF2
- Session management
- CSRF protection
- Secure file uploads

## Usage

1. Start the server:
   ```bash
   python3 app.py
   ```

2. Access the application:
   - Open a web browser
   - Navigate to `http://localhost:5000`