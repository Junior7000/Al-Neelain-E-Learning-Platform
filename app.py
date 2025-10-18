import os
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, send_from_directory, make_response, session
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta, timezone, UTC
import csv
from models import (
    db, User, Admin, Attendance, Lecture, OnlineLecture, OnlineLectureAttendee, 
    Course, CourseEnrollment, Assignment, Discussion, DiscussionReply
)
from routes.assignments import assignments
from routes.discussions import discussions
from face_utils import save_encoding_from_b64, recognize_from_b64, remove_encoding
from werkzeug.utils import secure_filename

UPLOAD_FOLDER = "uploaded_lectures"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs("encodings", exist_ok=True)
os.makedirs("uploads/assignments", exist_ok=True)

def create_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = os.getenv("SECRET_KEY", "prod-secret-key")
    app.config['SQLALCHEMY_DATABASE_URI'] = "sqlite:///attendance_prod.db"
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
    
    # Jinja helper functions
    @app.template_filter('datetime')
    def format_datetime(value, format='%Y-%m-%d %H:%M'):
        if value is None:
            return ""
        return value.strftime(format)
    
    @app.template_filter('is_past_due')
    def is_past_due(assignment):
        if not assignment or not assignment.due_date:
            return False
        now_utc = datetime.now(UTC)
        due_date_utc = assignment.due_date.replace(tzinfo=UTC) if assignment.due_date.tzinfo is None else assignment.due_date
        return due_date_utc < now_utc
        
    @app.context_processor
    def utility_processor():
        def now():
            return datetime.now(UTC)
        def utc_aware(dt):
            return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt
        return dict(now=now, utc_aware=utc_aware, UTC=UTC)
    
    db.init_app(app)
    return app

app = create_app()
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "student_login"

# Register blueprints
app.register_blueprint(assignments)
app.register_blueprint(discussions)

@login_manager.user_loader
def load_user(user_id):
    try:
        # Check if it's an admin ID (prefixed with 'a_')
        if isinstance(user_id, str) and user_id.startswith('a_'):
            admin_id = int(user_id[2:])
            return db.session.get(Admin, admin_id)
        # Otherwise, it's a student ID
        return db.session.get(User, int(user_id))
    except:
        return None

@app.route('/static/<path:p>')
def static_proxy(p):
    return send_from_directory('static', p)

@app.route('/')
def index():
    # Clear all flash messages on landing page
    if request.method == 'GET':
        session.pop('_flashes', None)
    return render_template('index.html')

# Student signup
@app.route('/student/signup', methods=['GET','POST'])
def student_signup():
    # Check if there's a face registration error from the previous attempt
    if request.method == 'GET':
        face_error = session.pop('face_registration_error', None)
        if face_error:
            flash(face_error, 'danger')
            
        flashes = session.get('_flashes', [])
        if flashes:
            # Keep only error messages from other pages
            session['_flashes'] = [(category, message) 
                for category, message in flashes 
                if category in ['error', 'danger', 'warning']]
        return render_template('student_signup.html')
        
    if request.method=='POST':
        # First check if the college ID exists
        college_id = request.form.get('college_id', '').strip()
        if not college_id:
            flash('College ID is required','danger')
            return redirect(url_for('student_signup'))
            
        # Check for existing account before processing other fields
        if User.query.filter_by(college_id=college_id).first():
            flash('An account with this College ID already exists','warning')
            return redirect(url_for('student_signup'))
            
        # Only process other fields if college ID is unique
        name = request.form.get('name', '').strip()
        password = request.form.get('password', '')
        
        # Validate other required fields
        if not name or not password:
            flash('Name and password are required','danger')
            return redirect(url_for('student_signup'))
        # Generate hash using Werkzeug's default method (pbkdf2:sha256)
        password_hash = generate_password_hash(password, method='pbkdf2:sha256')
        user = User(college_id=college_id, name=name, password_hash=password_hash)
        db.session.add(user); db.session.commit()
        flash('Account created. Please register your face.','success')
        return redirect(url_for('register_face_page', uid=user.id))
    return render_template('student_signup.html')

# Student login (password)
@app.route('/student/login', methods=['GET','POST'])
def student_login():
    # Only clear success messages, keep error messages
    if request.method == 'GET':
        flashes = session.get('_flashes', [])
        if flashes:
            # Keep only error/warning messages from other pages
            session['_flashes'] = [(category, message) 
                for category, message in flashes 
                if category in ['error', 'danger', 'warning']]
        return render_template('student_login.html')

    if request.method == 'POST':
        try:
            college_id = request.form.get('college_id', '').strip()
            password = request.form.get('password', '')
            
            # Validate inputs
            if not college_id:
                flash('Please enter your College ID', 'warning')
                return redirect(url_for('student_login'))
            if not password:
                flash('Please enter your password', 'warning')
                return redirect(url_for('student_login'))
            
            # Find user and verify password
            user = User.query.filter_by(college_id=college_id).first()
            
            if not user:
                flash(f'No account found with College ID: {college_id}', 'danger')
                return redirect(url_for('student_login'))
            
            # Handle both old scrypt and new pbkdf2 hashes
            is_valid = False
            try:
                if user.password_hash.startswith('pbkdf2:sha256'):
                    is_valid = check_password_hash(user.password_hash, password)
                elif user.password_hash.startswith('scrypt'):
                    # For backwards compatibility with old scrypt hashes
                    is_valid = check_password_hash(user.password_hash, password)
                    if is_valid:
                        # Update to new hash format
                        user.password_hash = generate_password_hash(password, method='pbkdf2:sha256')
                        db.session.commit()
            except Exception:
                is_valid = False
            
            if not is_valid:
                flash('Incorrect password', 'danger')
                return redirect(url_for('student_login'))
            
            # Update last login time
            user.last_login = datetime.now(UTC)
            db.session.commit()
            
            # Login successful
            login_user(user)
            flash('Login successful! Please mark your attendance to access course materials.', 'success')
            return redirect(url_for('student_dashboard'))
            
        except Exception as e:
            flash('An error occurred during login. Please try again.', 'danger')
            return redirect(url_for('student_login'))
            
    return render_template('student_login.html')

# Face registration page + endpoint
@app.route('/student/register_face/<int:uid>', methods=['GET','POST'])
def register_face_page(uid):
    user = User.query.get_or_404(uid)
    if request.method=='POST':
        data = request.json.get('image')
        
        # First check if this face is already registered
        from face_utils import is_face_registered
        if is_face_registered(data):
            # Store the error message in session
            session['face_registration_error'] = 'This face is already registered with another account. Please use a different face or contact admin.'
            
            # Delete the user account since the face is already registered
            try:
                db.session.delete(user)
                db.session.commit()
            except:
                db.session.rollback()
                
            return jsonify({
                'status': 'face-exists',
                'message': 'This face is already registered with another account',
                'redirect': url_for('student_signup')
            }), 400
            
        # If face is new, try to save it
        ok = save_encoding_from_b64(user.college_id, data)
        if ok:
            login_user(user)  # Log the user in
            flash('Face registered successfully.','success')
            return jsonify({'status':'ok', 'redirect': url_for('student_dashboard')})
        return jsonify({'status':'no-face'}), 400
    return render_template('register_face.html', user=user)

# Face login page + endpoint
@app.route('/student/login_face', methods=['GET','POST'])
def student_face_login():
    if request.method=='POST':
        data = request.json.get('image')
        matched = recognize_from_b64(data)
        if matched:
            user = User.query.filter_by(college_id=matched).first()
            if user:
                # Update last login time
                user.last_login = datetime.now(UTC)
                db.session.commit()
                login_user(user)
                return jsonify({'status':'ok', 'redirect': url_for('student_dashboard')})
        return jsonify({'status':'no-match'}), 400
    return render_template('login_face.html')

# Student dashboard & attendance marking
@app.route('/student/dashboard')
@login_required
def student_dashboard():
    # Only allow students
    if not hasattr(current_user, 'college_id'):
        flash('Access denied','danger')
        return redirect(url_for('student_login'))
    
    # Get enrolled courses with their lectures and materials
    now = datetime.now(UTC)
    today = now.date()
    
    # Get courses and attendance records
    courses = Course.query\
        .join(CourseEnrollment)\
        .options(
            db.joinedload(Course.online_lectures),
            db.joinedload(Course.lectures),
            db.joinedload(Course.attendances)
        )\
        .filter(
            CourseEnrollment.student_id == current_user.id,
            CourseEnrollment.is_active == True
        )\
        .all()
    
    # Get current session's attendance records
    if current_user.last_login:
        attended_courses = Attendance.query\
            .join(Course)\
            .filter(
                Attendance.student_id == current_user.id,
                Attendance.date >= current_user.last_login
            )\
            .order_by(Attendance.date.desc())\
            .all()
    else:
        attended_courses = []
        
    # Get all attendance records
    records = Attendance.query\
        .filter_by(student_id=current_user.id)\
        .order_by(Attendance.date.desc())\
        .all()
    
    # Calculate per-course statistics and find nearest upcoming lecture
    course_stats = []
    nearest_lecture = None
    for course in courses:
        # Get course-specific attendance records
        course_attendance = [r for r in records if r.course_id == course.id]
        course_today_attendance = next(
            (r for r in course_attendance if r.date.date() == today),
            None
        )
        
        # Get upcoming lectures for this course and find the nearest one
        now_utc = datetime.now(UTC)
        upcoming_lectures = [
            lec for lec in course.online_lectures 
            if lec.is_active and lec.scheduled_time.replace(tzinfo=UTC) > now_utc
        ]
        if upcoming_lectures:
            upcoming_lectures.sort(key=lambda x: x.scheduled_time)
            if nearest_lecture is None or upcoming_lectures[0].scheduled_time < nearest_lecture.scheduled_time:
                nearest_lecture = upcoming_lectures[0]
                nearest_lecture.course_name = course.name  # Add course name to the lecture object
        
        # Count today's upcoming lectures
        today_lectures = len([
            lec for lec in course.online_lectures 
            if lec.is_active and lec.scheduled_time.replace(tzinfo=UTC).date() == today
        ])
        
        course_stats.append({
            'course': course,
            'today_attendance': course_today_attendance,
            'today_lectures': today_lectures,
            'materials_count': len(course.lectures),
            'attendance_count': len(course_attendance)
        })
    
    # Get today's date for the template
    today = datetime.now(UTC).date()
    
        # Get assignments for enrolled courses
    assignments = []
    if courses:
        from models import Assignment, AssignmentSubmission
        assignments = Assignment.query\
            .filter(Assignment.course_id.in_([c.id for c in courses]))\
            .order_by(Assignment.due_date.asc())\
            .all()
        
        # Get submissions for these assignments
        submissions = {s.assignment_id: s for s in AssignmentSubmission.query\
            .filter(
                AssignmentSubmission.student_id == current_user.id,
                AssignmentSubmission.assignment_id.in_([a.id for a in assignments])
            ).all()}
        
        # Add submission and status information to each assignment
        for assignment in assignments:
            assignment.submission = submissions.get(assignment.id)
            assignment.is_submitted = assignment.id in submissions
            if assignment.due_date.tzinfo is None:
                due_date_utc = assignment.due_date.replace(tzinfo=UTC)
            else:
                due_date_utc = assignment.due_date
            assignment.is_late = due_date_utc < now
            assignment.is_due_soon = not assignment.is_late and (due_date_utc - now) <= timedelta(days=1)
            
    # Get discussions for enrolled courses
    discussions = []
    if courses:
        discussions = Discussion.query\
            .filter(Discussion.course_id.in_([c.id for c in courses]))\
            .order_by(Discussion.created_at.desc())\
            .all()
    
    return render_template(
        'student_dashboard.html',
        records=records,
        course_stats=course_stats,
        courses=courses,
        attended_courses=attended_courses,
        today=today,
        nearest_lecture=nearest_lecture,
        assignments=assignments,
        discussions=discussions
    )

@app.route('/online_lecture/<int:lecture_id>/join', methods=['POST'])
@login_required
def join_online_lecture(lecture_id):
    # Only allow students
    if not hasattr(current_user, 'college_id'):
        return jsonify({'status':'forbidden', 'message': 'Student access only'}), 403
    
    # Get the lecture and its course
    lecture = OnlineLecture.query.get_or_404(lecture_id)
    
    # Check if student has attended today for this specific course
    if not current_user.has_attended_today(lecture.course_id):
        flash('You must mark your attendance for this course to join its online lectures', 'warning')
        return redirect(url_for('student_dashboard'))
    
    lecture = OnlineLecture.query.get_or_404(lecture_id)
    
    # Check lecture status
    status = lecture.get_status()
    if status != 'active':
        if status == 'ended':
            flash('This lecture has ended', 'danger')
        elif status == 'ready':
            flash('Please wait. The lecture will start soon.', 'warning')
        elif status == 'future':
            flash('This lecture has not started yet', 'warning')
        return redirect(url_for('student_dashboard'))
    
    # Check if already joined
    existing = OnlineLectureAttendee.query.filter_by(
        lecture_id=lecture_id,
        student_id=current_user.id
    ).first()
    
    if not existing:
        attendee = OnlineLectureAttendee(
            lecture_id=lecture_id,
            student_id=current_user.id
        )
        db.session.add(attendee)
        db.session.commit()
    
    return redirect(lecture.meeting_url)

@app.route('/attendance/mark', methods=['POST'])
@login_required
def mark_attendance():
    # Only allow students
    if not hasattr(current_user, 'college_id'):
        return jsonify({'status':'forbidden', 'message': 'Student access only'}), 403
        
    try:
        data = request.json.get('image')
        course_id = request.json.get('course_id')
        gesture = request.json.get('gesture')  # New gesture verification
        
        if not data or not course_id:
            return jsonify({'status': 'error', 'message': 'Image and course selection required'}), 400
            
        # First verify if it's a live face (anti-spoofing)
        if not gesture or gesture not in ['smile', 'blink', 'turn_left', 'turn_right']:
            return jsonify({'status': 'error', 'message': 'Invalid gesture verification'}), 400
        
        # Verify student's enrollment in the course
        enrollment = CourseEnrollment.query.filter_by(
            student_id=current_user.id,
            course_id=course_id,
            is_active=True
        ).first()
        
        if not enrollment:
            return jsonify({
                'status': 'error',
                'message': 'You are not enrolled in this course'
            }), 400
            
        # Get course details
        course = Course.query.get(course_id)
        if not course:
            return jsonify({
                'status': 'error',
                'message': 'Selected course not found'
            }), 400
            
        # Verify the student's face
        matched = recognize_from_b64(data)
        if not matched or matched != current_user.college_id:
            return jsonify({'status':'no-match', 'message': 'Face verification failed'}), 400
            
        # Create new attendance record
        att = Attendance(
            student_id=current_user.id,
            course_id=course.id,
            lecture=f"{course.code} - {course.name}",
            date=datetime.now(UTC)
        )
        db.session.add(att)
        db.session.commit()
        
        return jsonify({
            'status': 'ok',
            'message': 'Attendance marked successfully',
            'attendance_id': att.id,
            'course_name': course.name
        })
        
    except Exception as e:
        db.session.rollback()
        print(f"Error marking attendance: {str(e)}")  # For debugging
        return jsonify({
            'status': 'error',
            'message': 'Error marking attendance. Please try again.'
        }), 500

# Online lecture management
@app.route('/admin/online_lectures', methods=['GET', 'POST'])
@login_required
def admin_online_lectures():
    # Only allow admins
    if not hasattr(current_user, 'email'):
        flash('Access denied','danger')
        return redirect(url_for('admin_login'))
        
    # Update lecture states before displaying
    lectures = OnlineLecture.query.all()
    for lecture in lectures:
        current_status = lecture.get_status()
        if current_status == 'active' and not lecture.is_active:
            lecture.is_active = True
        elif current_status != 'active' and lecture.is_active:
            lecture.is_active = False
        if current_status == 'ended':
            db.session.delete(lecture)
    db.session.commit()
    
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        meeting_url = request.form.get('meeting_url')
        scheduled_date = request.form.get('scheduled_date')
        scheduled_time = request.form.get('scheduled_time')
        course_id = request.form.get('course_id')
        duration = request.form.get('duration', 60, type=int)
        
        if not all([title, meeting_url, scheduled_date, scheduled_time, course_id]):
            flash('All required fields must be filled', 'danger')
            return redirect(url_for('admin_online_lectures'))
            
        try:
            # Get timezone from the form or default to browser timezone
            user_timezone = request.form.get('timezone', 'UTC')
            
            # Verify course exists
            course = db.session.get(Course, course_id)
            if not course:
                flash('Selected course does not exist', 'danger')
                return redirect(url_for('admin_online_lectures'))
                
            try:
                # Combine date and time in user's timezone
                local_datetime = datetime.strptime(f"{scheduled_date} {scheduled_time}", "%Y-%m-%d %H:%M")
                
                # Create a new lecture with timezone support
                lecture = OnlineLecture(
                    title=title,
                    description=description,
                    meeting_url=meeting_url,
                    duration_minutes=duration,
                    admin_id=current_user.id,
                    course_id=course_id,
                    timezone=user_timezone
                )
                
                # Set the time in the user's timezone (converts to UTC internally)
                lecture.set_local_time(local_datetime, user_timezone)
                
                # Check if the scheduled time is in the future
                now_utc = datetime.now(UTC)
                if lecture.scheduled_time.replace(tzinfo=timezone.utc) <= now_utc:
                    flash('Scheduled time must be in the future', 'danger')
                    return redirect(url_for('admin_online_lectures'))
                    
                # Save the lecture
                db.session.add(lecture)
                db.session.commit()
                flash('Online lecture scheduled successfully', 'success')
                return redirect(url_for('admin_online_lectures'))
                
            except ValueError:
                flash('Invalid date or time format', 'danger')
                return redirect(url_for('admin_online_lectures'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Error scheduling lecture: {str(e)}', 'danger')
            return redirect(url_for('admin_online_lectures'))
    
    # Get all online lectures for display
    lectures = OnlineLecture.query.order_by(OnlineLecture.scheduled_time.desc()).all()
    # Get all courses for the dropdown
    courses = Course.query.order_by(Course.code).all()
    return render_template('admin_online_lectures.html', lectures=lectures, courses=courses)

@app.route('/admin/online_lecture/<int:lecture_id>/toggle', methods=['POST'])
@login_required
def toggle_online_lecture(lecture_id):
    if not hasattr(current_user, 'email'):
        return jsonify({'status': 'error', 'message': 'Admin access only'}), 403
    
    lecture = OnlineLecture.query.get_or_404(lecture_id)
    lecture.is_active = not lecture.is_active
    db.session.commit()
    
    status = 'activated' if lecture.is_active else 'deactivated'
    flash(f'Lecture {status} successfully', 'success')
    return redirect(url_for('admin_online_lectures'))

@app.route('/admin/online_lecture/<int:lecture_id>/delete', methods=['POST'])
@login_required
def delete_online_lecture(lecture_id):
    if not hasattr(current_user, 'email'):
        return jsonify({'status': 'error', 'message': 'Admin access only'}), 403
    
    lecture = OnlineLecture.query.get_or_404(lecture_id)
    db.session.delete(lecture)
    db.session.commit()
    
    flash('Lecture deleted successfully', 'success')
    return redirect(url_for('admin_online_lectures'))

# Course Management
@app.route('/admin/courses', methods=['GET', 'POST'])
@login_required
def admin_courses():
    if not hasattr(current_user, 'email'):
        flash('Access denied', 'danger')
        return redirect(url_for('admin_login'))

    form_data = {}

    if request.method == 'POST':
        code = request.form.get('code')
        name = request.form.get('name')
        description = request.form.get('description')
        instructor = request.form.get('instructor')
        semester = request.form.get('semester')
        schedule = request.form.get('schedule')

        form_data = {
            'code': code,
            'name': name,
            'description': description,
            'instructor': instructor,
            'semester': semester,
            'schedule': schedule
        }

        if not all([code, name, instructor, semester]):
            flash('Required fields must be filled', 'danger')
            courses = Course.query.order_by(Course.created_at.desc()).all()
            return render_template('admin_courses.html', 
                                courses=courses, 
                                form_data=form_data)

        # Check for duplicate course code
        if Course.query.filter_by(code=code).first():
            flash(f'Course code "{code}" already exists. Please use a different code.', 'warning')
            courses = Course.query.order_by(Course.created_at.desc()).all()
            return render_template('admin_courses.html',
                                courses=courses,
                                form_data=form_data)

        try:
            course = Course(
                code=code,
                name=name,
                description=description,
                instructor=instructor,
                semester=semester,
                schedule=schedule,
                admin_id=current_user.id
            )
            db.session.add(course)
            db.session.commit()
            flash('Course created successfully', 'success')
            return redirect(url_for('admin_courses'))
        except Exception as e:
            flash(f'Error creating course: {str(e)}', 'danger')
            courses = Course.query.order_by(Course.created_at.desc()).all()
            return render_template('admin_courses.html', 
                                courses=courses, 
                                form_data=form_data)

    courses = Course.query.order_by(Course.created_at.desc()).all()
    return render_template('admin_courses.html', 
                         courses=courses,
                         form_data=form_data if form_data else {})

@app.route('/admin/courses/<int:course_id>', methods=['GET'])
@login_required
def admin_course_details(course_id):
    if not hasattr(current_user, 'email'):
        flash('Access denied', 'danger')
        return redirect(url_for('admin_login'))

    course = Course.query.get_or_404(course_id)
    enrolled_students = User.query.join(CourseEnrollment).filter(
        CourseEnrollment.course_id == course_id,
        CourseEnrollment.is_active == True
    ).all()
    
    lectures = Lecture.query.filter_by(course_id=course_id).order_by(Lecture.upload_date.desc()).all()
    online_lectures = OnlineLecture.query.filter_by(course_id=course_id).order_by(OnlineLecture.scheduled_time.desc()).all()
    
    # Get assignments for the course
    assignments = Assignment.query.filter_by(course_id=course_id).order_by(Assignment.due_date.asc()).all()
    
    # Get discussions for the course with author information
    discussions = Discussion.query\
        .filter(Discussion.course_id == course_id)\
        .order_by(Discussion.created_at.desc())\
        .all()

    return render_template(
        'admin_course_details.html', 
        course=course,
        enrolled_students=enrolled_students,
        lectures=lectures,
        online_lectures=online_lectures,
        assignments=assignments,
        discussions=discussions
    )

@app.route('/admin/courses/<int:course_id>/delete', methods=['POST'])
@login_required
def delete_course(course_id):
    if not hasattr(current_user, 'email'):
        return jsonify({'status': 'error', 'message': 'Admin access only'}), 403

    course = Course.query.get_or_404(course_id)
    db.session.delete(course)
    db.session.commit()

    flash('Course deleted successfully', 'success')
    return redirect(url_for('admin_courses'))

@app.route('/student/courses', methods=['GET'])
@login_required
def student_courses():
    if not hasattr(current_user, 'college_id'):
        flash('Access denied', 'danger')
        return redirect(url_for('student_login'))

    # Get enrolled courses
    enrolled_courses = Course.query.join(CourseEnrollment).filter(
        CourseEnrollment.student_id == current_user.id,
        CourseEnrollment.is_active == True
    ).all()
    
    # Get available courses for enrollment
    available_courses = Course.query.filter(
        ~Course.id.in_([c.id for c in enrolled_courses])
    ).all()

    return render_template(
        'student_courses.html',
        enrolled_courses=enrolled_courses,
        available_courses=available_courses
    )

@app.route('/student/courses/<int:course_id>/enroll', methods=['POST'])
@login_required
def enroll_course(course_id):
    if not hasattr(current_user, 'college_id'):
        flash('Access denied', 'danger')
        return redirect(url_for('student_login'))

    # Check if already enrolled
    existing = CourseEnrollment.query.filter_by(
        course_id=course_id,
        student_id=current_user.id
    ).first()

    if existing:
        if existing.is_active:
            flash('Already enrolled in this course', 'warning')
        else:
            # Reactivate enrollment
            existing.is_active = True
            db.session.commit()
            flash('Successfully re-enrolled in course', 'success')
    else:
        # Create new enrollment
        enrollment = CourseEnrollment(
            course_id=course_id,
            student_id=current_user.id
        )
        db.session.add(enrollment)
        db.session.commit()
        flash('Successfully enrolled in course', 'success')

    return redirect(url_for('student_courses'))

@app.route('/student/courses/<int:course_id>/unenroll', methods=['POST'])
@login_required
def unenroll_course(course_id):
    if not hasattr(current_user, 'college_id'):
        flash('Access denied', 'danger')
        return redirect(url_for('student_login'))

    enrollment = CourseEnrollment.query.filter_by(
        course_id=course_id,
        student_id=current_user.id,
        is_active=True
    ).first_or_404()

    enrollment.is_active = False
    db.session.commit()
    flash('Successfully unenrolled from course', 'success')
    return redirect(url_for('student_courses'))

# Admin auth & dashboard
@app.route('/admin/login', methods=['GET','POST'])
def admin_login():
    # Clear all flash messages when loading login page
    if request.method == 'GET':
        session.pop('_flashes', None)
        return render_template('admin_login.html')
        
    if request.method=='POST':
        email = request.form['email'].strip()
        password = request.form['password']
        admin = Admin.query.filter_by(email=email).first()
        # Handle both old scrypt and new pbkdf2 hashes
        is_valid = False
        try:
            if admin:
                if admin.password_hash.startswith('pbkdf2:sha256'):
                    is_valid = check_password_hash(admin.password_hash, password)
                elif admin.password_hash.startswith('scrypt'):
                    # For backwards compatibility with old scrypt hashes
                    is_valid = check_password_hash(admin.password_hash, password)
                    if is_valid:
                        # Update to new hash format
                        admin.password_hash = generate_password_hash(password, method='pbkdf2:sha256')
                        db.session.commit()
        except Exception:
            is_valid = False
            
        if is_valid:
            # Set a custom ID for admin users
            admin.get_id = lambda: f'a_{admin.id}'
            login_user(admin)
            return redirect(url_for('admin_dashboard'))
        flash('Invalid admin credentials','danger')
        return redirect(url_for('admin_login'))
    return render_template('admin_login.html')

@app.route('/admin/dashboard')
@login_required
def admin_dashboard():
    # Only allow admins
    if not hasattr(current_user, 'email'):
        flash('Access denied','danger')
        return redirect(url_for('admin_login'))
    
    # Get course statistics
    courses = Course.query.all()
    today = datetime.now(UTC).date()
    course_stats = {}
    
    for course in courses:
        # Count unique students who attended today
        today_attendance_count = db.session.query(db.func.count(db.distinct(Attendance.student_id)))\
            .filter(
                Attendance.course_id == course.id,
                Attendance.date >= datetime(today.year, today.month, today.day),
                Attendance.date < datetime(today.year, today.month, today.day) + timedelta(days=1)
            ).scalar()
            
        course_stats[course.id] = {
            'name': course.name,
            'code': course.code,
            'instructor': course.instructor,
            'total_students': CourseEnrollment.query.filter_by(course_id=course.id, is_active=True).count(),
            'today_attendance': today_attendance_count
        }
    
    # Get current time in UTC
    now = datetime.now(UTC)
    today = now.date()
    
    # Get overall stats
    total_students = User.query.count()
    total_attendance = Attendance.query.count()
    
    # Get recent attendance with course information
    recent = db.session.query(Attendance, Course)\
        .join(Course)\
        .order_by(Attendance.date.desc())\
        .limit(10)\
        .all()
    
    # Get lectures with course information
    lectures = db.session.query(Lecture, Course)\
        .join(Course)\
        .order_by(Lecture.upload_date.desc())\
        .all()
        
    return render_template(
        'admin_dashboard.html', 
        total_students=total_students,
        total_attendance=total_attendance,
        recent=recent,
        lectures=lectures,
        course_stats=course_stats
    )

@app.route('/admin/upload', methods=['GET','POST'])
@login_required
def admin_upload():
    # Only allow admins
    if not hasattr(current_user, 'email'):
        flash('Access denied','danger')
        return redirect(url_for('admin_login'))
    
    # Get available courses for the dropdown
    courses = Course.query.order_by(Course.code).all()
    if request.method=='POST':
        title = request.form.get('title','Lecture')
        description = request.form.get('description')
        course_id = request.form.get('course_id')
        file = request.files.get('file')
        filename = None
        allowed = {'pdf','mp4','ppt','pptx','doc','docx','txt'}
        if file:
            ext = file.filename.rsplit('.',1)[-1].lower()
            if ext not in allowed:
                flash('File type not allowed','danger')
                return redirect(url_for('admin_upload'))
            filename = secure_filename(file.filename)
            
            # Ensure upload directory exists
            os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
            
            # Save the file
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)
            
            # Verify file was saved
            if not os.path.exists(file_path):
                flash('Error saving file', 'danger')
                return redirect(url_for('admin_upload'))
        
        # Create lecture with course association if provided
        lec = Lecture(
            title=title,
            description=description,
            filename=filename,
            admin_id=current_user.id,
            course_id=course_id if course_id else None
        )
        db.session.add(lec); db.session.commit()
        flash('Lecture uploaded','success')
        return redirect(url_for('admin_dashboard'))
    return render_template('upload_lecture.html', courses=courses)

@app.route('/uploads/<path:filename>')
@login_required
def uploaded_file(filename):
    try:
        # Normalize the path to prevent directory traversal
        safe_path = os.path.normpath(filename)
        if safe_path != filename:
            flash('Invalid file path', 'danger')
            return redirect(url_for('index'))
            
        # Verify it's a lecture file
        lecture = Lecture.query.filter_by(filename=filename).first()
        if not lecture:
            flash('Invalid file access', 'danger')
            return redirect(url_for('student_dashboard' if hasattr(current_user, 'college_id') else 'admin_dashboard'))

        # If it's a student, verify enrollment and attendance
        if hasattr(current_user, 'college_id'):
            # First check if student is enrolled in the course
            enrollment = CourseEnrollment.query.filter_by(
                student_id=current_user.id,
                course_id=lecture.course_id,
                is_active=True
            ).first()
            
            if not enrollment:
                flash('You must be enrolled in this course to access its materials', 'warning')
                return redirect(url_for('student_dashboard'))
            
            # Then check today's attendance
            today = datetime.now(UTC).date()
            today_attendance = Attendance.query.filter(
                Attendance.student_id == current_user.id,
                Attendance.course_id == lecture.course_id,
                Attendance.date >= datetime(today.year, today.month, today.day, tzinfo=UTC),
                Attendance.date < datetime(today.year, today.month, today.day, tzinfo=UTC) + timedelta(days=1)
            ).first()

            if not today_attendance:
                flash('You must mark attendance for this course today to access its materials', 'warning')
                return redirect(url_for('student_dashboard'))
            
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        
        # Check if the file exists
        if not os.path.exists(file_path):
            flash('File not found', 'danger')
            return redirect(url_for('student_dashboard' if hasattr(current_user, 'college_id') else 'admin_dashboard'))
        
        # Send file based on type
        mimetype = None
        if filename.endswith('.pdf'):
            mimetype = 'application/pdf'
        elif filename.endswith('.txt'):
            mimetype = 'text/plain'
        elif filename.endswith(('.doc', '.docx')):
            mimetype = 'application/msword'
        elif filename.endswith(('.ppt', '.pptx')):
            mimetype = 'application/vnd.ms-powerpoint'
        elif filename.endswith('.mp4'):
            mimetype = 'video/mp4'
            
        # Always send PDF and video files for viewing in browser
        is_viewable = filename.endswith(('.pdf', '.mp4'))
        
        return send_from_directory(
            app.config['UPLOAD_FOLDER'],
            filename,
            mimetype=mimetype,
            as_attachment=not is_viewable  # Download non-viewable files, view PDFs and videos in browser
        )
            
    except Exception as e:
        flash('Error accessing file', 'danger')
        return redirect(url_for('student_dashboard' if hasattr(current_user, 'college_id') else 'admin_dashboard'))

@app.route('/admin/manage_faces', methods=['GET','POST'])
@login_required
def admin_manage_faces():
    # Only allow admins
    if not hasattr(current_user, 'email'):
        flash('Access denied','danger')
        return redirect(url_for('admin_login'))
    if request.method=='POST':
        college_id = request.form.get('college_id')
        remove_encoding(college_id)
        flash('Encoding removed if existed','success')
    students = User.query.all()
    return render_template('manage_faces.html', students=students)

# User account deletion
@app.route('/student/delete_account', methods=['POST'])
@login_required
def student_delete_account():
    # Only allow students to delete their own account
    if not hasattr(current_user, 'college_id'):
        flash('Access denied','danger')
        return redirect(url_for('student_login'))
    
    try:
        # Delete face encoding
        remove_encoding(current_user.college_id)
        
        # Delete all student data
        student_id = current_user.id
        
        # Delete attendance records
        Attendance.query.filter_by(student_id=student_id).delete()
        
        # Delete course enrollments
        CourseEnrollment.query.filter_by(student_id=student_id).delete()
        
        # Delete online lecture attendance records
        OnlineLectureAttendee.query.filter_by(student_id=student_id).delete()
        
        # Delete user account
        user = User.query.get(student_id)
        db.session.delete(user)
        db.session.commit()
        
        logout_user()
        flash('Your account has been deleted successfully','success')
        return redirect(url_for('index'))
    
    except Exception as e:
        db.session.rollback()
        flash('Error deleting account. Please try again.','danger')
        return redirect(url_for('student_dashboard'))

# Admin delete student
@app.route('/admin/delete_student/<int:student_id>', methods=['POST'])
@login_required
def admin_delete_student(student_id):
    # Only allow admins
    if not hasattr(current_user, 'email'):
        flash('Access denied','danger')
        return redirect(url_for('admin_login'))
    
    try:
        student = User.query.get_or_404(student_id)
        student_name = student.name
        student_college_id = student.college_id
        
        # Delete face encoding
        remove_encoding(student_college_id)
        
        # Delete attendance records
        Attendance.query.filter_by(student_id=student_id).delete()
        
        # Delete course enrollments
        CourseEnrollment.query.filter_by(student_id=student_id).delete()
        
        # Delete online lecture attendance records
        OnlineLectureAttendee.query.filter_by(student_id=student_id).delete()
        
        # Delete user account
        db.session.delete(student)
        db.session.commit()
        
        flash(f'Student {student_name} ({student_college_id}) has been deleted successfully','success')
        
    except Exception as e:
        db.session.rollback()
        flash('Error deleting student. Please try again.','danger')
    
    return redirect(url_for('admin_manage_faces'))

# Admin data management
@app.route('/admin/delete_all_students', methods=['POST'])
@login_required
def admin_delete_all_students():
    # Only allow admins
    if not hasattr(current_user, 'email'):
        flash('Access denied', 'danger')
        return redirect(url_for('admin_login'))
        
    try:
        # Get all students
        students = User.query.all()
        
        # Delete face encodings for all students
        for student in students:
            remove_encoding(student.college_id)
        
        # Delete all attendance records
        Attendance.query.delete()
        
        # Delete all course enrollments
        CourseEnrollment.query.delete()
        
        # Delete all online lecture attendees
        OnlineLectureAttendee.query.delete()
        
        # Delete all student accounts
        User.query.delete()
        
        db.session.commit()
        flash('All student data has been deleted successfully', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error deleting student data: {str(e)}', 'danger')
        
    return redirect(url_for('admin_dashboard'))

# exports
@app.route('/logout')
@login_required
def logout():
    is_admin = hasattr(current_user, 'email')
    
    # If this is a student logging out, remove their attendance for today
    logout_user()
    if is_admin:
        flash('Admin logged out successfully', 'success')
        return redirect(url_for('admin_login'))
    else:
        flash('Logged out successfully. You can mark your attendance again.', 'success')
        return redirect(url_for('student_login'))

@app.route('/admin/update_schema', methods=['GET'])
def update_schema():
    try:
        with app.app_context():
            # Add last_login column if it doesn't exist
            db.engine.execute('ALTER TABLE user ADD COLUMN last_login DATETIME')
            return 'Schema updated successfully'
    except Exception as e:
        return f'Error updating schema: {str(e)}'

@app.route('/admin/clear_data', methods=['POST'])
@login_required
def admin_clear_data():
    # Only allow admins
    if not hasattr(current_user, 'email'):
        flash('Access denied', 'danger')
        return redirect(url_for('admin_login'))
        
    try:
        # Clear all attendance records
        Attendance.query.delete()
        # Clear all online lecture attendees
        OnlineLectureAttendee.query.delete()
        db.session.commit()
        flash('All attendance records have been cleared successfully', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error clearing data: {str(e)}', 'danger')
    
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/export_attendance')
@login_required
def export_attendance():
    # Only allow admins
    if not hasattr(current_user, 'email'):
        flash('Access denied','danger')
        return redirect(url_for('admin_login'))
        
    # Get attendance records with course information
    records = db.session.query(Attendance, Course)\
        .join(Course)\
        .order_by(Attendance.date.desc())\
        .all()
        
    si = [["ID", "College ID", "Student Name", "Course Code", "Course Name", "Date & Time"]]
    for attendance, course in records:
        si.append([
            attendance.id,
            attendance.student.college_id,
            attendance.student.name,
            course.code,
            course.name,
            attendance.date.strftime('%Y-%m-%d %H:%M')
        ])
    
    # CSV response
    output = make_response('\n'.join([','.join(map(str,row)) for row in si]))
    output.headers["Content-Disposition"] = "attachment; filename=attendance.csv"
    output.headers["Content-type"] = "text/csv"
    return output

def update_lecture_in_template(lecture):
    """Helper function to prepare lecture data for template."""
    status = lecture.get_status()
    return {
        'id': lecture.id,
        'title': lecture.title,
        'description': lecture.description,
        'meeting_url': lecture.meeting_url,
        'scheduled_time': lecture.scheduled_time,
        'duration_minutes': lecture.duration_minutes,
        'status': status,
        'is_ready': status == 'ready',
        'is_active': status == 'active'
    }

def cleanup_lectures():
    """
    Periodic task to clean up lectures:
    1. Delete ended lectures that are auto-managed
    2. Update lecture active states based on time
    """
    try:
        now = datetime.now(UTC)
        lectures = OnlineLecture.query.all()
        
        for lecture in lectures:
            if not lecture.auto_managed:
                continue
                
            status = lecture.get_status()
            
            if status == 'ended' and lecture.auto_managed:
                db.session.delete(lecture)
            elif status == 'active' and not lecture.is_active:
                lecture.is_active = True
            elif status != 'active' and lecture.is_active:
                lecture.is_active = False
                
        db.session.commit()
    except Exception as e:
        print(f"Error in lecture cleanup: {str(e)}")
        db.session.rollback()

if __name__=='__main__':
    # Create DB tables if they don't exist
    with app.app_context():
        try:
            # Create tables only if they don't exist
            db.create_all()
            
            # Create initial admin user if no admin exists
            if not Admin.query.first():
                admin = Admin(
                    email='admin@example.com',
                    password_hash=generate_password_hash('admin123', method='pbkdf2:sha256')
                )
                db.session.add(admin)
                db.session.commit()
                print("Initial admin user created (email: admin@example.com, password: admin123)")
                
            # Schedule lecture cleanup
            from threading import Thread
            import time
            
            def cleanup_worker():
                while True:
                    with app.app_context():
                        cleanup_lectures()
                    time.sleep(60)  # Run every minute
            
            cleanup_thread = Thread(target=cleanup_worker, daemon=True)
            cleanup_thread.start()
            
        except Exception as e:
            print(f"Error initializing database: {str(e)}")
            db.session.rollback()
            
    # Run the Flask application
    app.run(debug=True)
