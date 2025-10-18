from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime, timezone, UTC, timedelta
import pytz
import json

db = SQLAlchemy()

class Course(db.Model):
    """Course model for organizing e-learning content and activities."""
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    instructor = db.Column(db.String(200))
    semester = db.Column(db.String(50))
    schedule = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(UTC))
    admin_id = db.Column(db.Integer, db.ForeignKey('admin.id'), nullable=False)
    start_date = db.Column(db.DateTime, nullable=True)
    end_date = db.Column(db.DateTime, nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    enrollment_key = db.Column(db.String(50), nullable=True)  # Optional enrollment key
    max_students = db.Column(db.Integer, nullable=True)  # Maximum enrollment limit
    course_format = db.Column(db.String(50), nullable=False, default='blended')  # online, blended, in-person
    credit_hours = db.Column(db.Integer, nullable=True)
    difficulty_level = db.Column(db.String(20), nullable=True)  # beginner, intermediate, advanced
    prerequisites = db.Column(db.Text, nullable=True, default='[]')  # JSON string of prerequisite course codes
    thumbnail_path = db.Column(db.String(500), nullable=True)  # Course thumbnail image
    syllabus_path = db.Column(db.String(500), nullable=True)  # Syllabus document path
    
    # Relationships
    lectures = db.relationship('Lecture', backref='course', lazy=True, cascade="all, delete-orphan")
    online_lectures = db.relationship('OnlineLecture', backref='course', lazy=True, cascade="all, delete-orphan")
    enrolled_students = db.relationship('CourseEnrollment', backref='course', lazy=True, cascade="all, delete-orphan")
    modules = db.relationship('CourseModule', backref='course', lazy=True, cascade="all, delete-orphan")
    assignments = db.relationship('Assignment', backref='course', lazy=True, cascade="all, delete-orphan")
    discussions = db.relationship('Discussion', backref='course', lazy=True, cascade="all, delete-orphan")
    
    def get_prerequisites(self):
        """Get list of prerequisite course codes."""
        return json.loads(self.prerequisites) if self.prerequisites else []
    
    def set_prerequisites(self, prereq_list):
        """Set prerequisite course codes."""
        self.prerequisites = json.dumps(prereq_list)
    
    def get_progress(self, student_id):
        """Calculate overall student progress in the course."""
        from sqlalchemy import func
        progress = StudentProgress.query.filter_by(
            course_id=self.id,
            student_id=student_id
        ).with_entities(func.avg(StudentProgress.progress)).scalar() or 0.0
        return round(progress, 2)
    
    def get_active_modules(self):
        """Get currently active course modules."""
        now = datetime.now(UTC)
        return [m for m in self.modules if m.is_active and 
                (not m.start_date or m.start_date <= now) and
                (not m.end_date or m.end_date >= now)]

    @property
    def upcoming_lectures(self):
        """Get upcoming and active online lectures for this course"""
        now = datetime.now(UTC)
        
        lectures_list = []
        for lecture in self.online_lectures:
            # Add timezone info for comparison
            lecture_time = lecture.scheduled_time.replace(tzinfo=UTC)
            end_time = lecture_time + timedelta(minutes=lecture.duration_minutes)
            
            # Don't include lectures that have ended
            if lecture_time + timedelta(minutes=lecture.duration_minutes) < now:
                continue
                
            # Get the status
            status = lecture.get_status()
            lecture.status = status
            
            # Include if:
            # 1. Active (within duration window)
            # 2. Ready to start (within 4 hours)
            # 3. Starting in the future
            if status in ['active', 'ready', 'future']:
                # For active lectures, require is_active flag
                if status == 'active' and not lecture.is_active:
                    continue
                
                # Add the lecture to the list
                lectures_list.append(lecture)
        
        return sorted(lectures_list, key=lambda x: x.scheduled_time)

    @property
    def materials(self):
        """Get course materials (lectures)"""
        return self.lectures
        
    def __repr__(self):
        return f'<Course {self.code} - {self.name}>'

class CourseEnrollment(db.Model):
    """Student enrollment in courses."""
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete="CASCADE"), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id', ondelete="CASCADE"), nullable=False)
    enrolled_at = db.Column(db.DateTime, default=lambda: datetime.now(UTC))
    is_active = db.Column(db.Boolean, default=True)

    def __repr__(self):
        return f'<CourseEnrollment student={self.student_id} course={self.course_id}>'

class User(db.Model, UserMixin):
    """Student user model."""
    id = db.Column(db.Integer, primary_key=True)
    college_id = db.Column(db.String(120), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=True)  # Made nullable for backward compatibility
    profile_picture = db.Column(db.String(500), nullable=True)
    bio = db.Column(db.Text, nullable=True)
    major = db.Column(db.String(100), nullable=True)
    year_level = db.Column(db.Integer, nullable=True)
    phone = db.Column(db.String(20), nullable=True)
    preferences = db.Column(db.Text, nullable=True, default='{}')  # JSON string of user preferences
    last_login = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(UTC))
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    notification_preferences = db.Column(db.Text, nullable=True, default='{}')
    
    # Relationships
    attendances = db.relationship('Attendance', backref='student', lazy=True, cascade="all, delete-orphan")
    submissions = db.relationship('AssignmentSubmission', backref='student', lazy=True)
    progress_records = db.relationship('StudentProgress', backref='student', lazy=True)
    discussion_posts = db.relationship('Discussion', backref='author', lazy=True, foreign_keys='Discussion.created_by')
    discussion_replies = db.relationship('DiscussionReply', backref='author', lazy=True, foreign_keys='DiscussionReply.created_by')
    
    def get_preferences(self):
        """Get user preferences as dictionary."""
        return json.loads(self.preferences) if self.preferences else {}
    
    def set_preferences(self, prefs):
        """Set user preferences from dictionary."""
        self.preferences = json.dumps(prefs)
    
    def get_notification_settings(self):
        """Get notification preferences as dictionary."""
        return json.loads(self.notification_preferences) if self.notification_preferences else {}

    def has_attended_today(self, course_id=None):
        """Check if the student has marked attendance in current session for specific course"""
        # Get today's date in UTC
        now = datetime.now(UTC)
        today = now.date()
        today_start = datetime(today.year, today.month, today.day, tzinfo=UTC)
        tomorrow_start = today_start + timedelta(days=1)
        
        # Build the query
        query = Attendance.query.filter(
            Attendance.student_id == self.id,
            Attendance.date >= today_start,
            Attendance.date < tomorrow_start
        )
        
        if course_id:
            query = query.filter(Attendance.course_id == course_id)
            
        return query.first() is not None

    def __repr__(self):
        return f'<User {self.college_id} - {self.name}>'

class Admin(db.Model, UserMixin):
    """Admin user model."""
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)

    def __repr__(self):
        return f'<Admin {self.email}>'

class Attendance(db.Model):
    """Attendance record for a student and lecture."""
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete="CASCADE"), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id', ondelete="CASCADE"), nullable=False)
    lecture = db.Column(db.String(256))
    date = db.Column(db.DateTime, default=lambda: datetime.now(UTC))

    # Add relationship to Course
    course = db.relationship('Course', backref='attendances', lazy=True)

    def __repr__(self):
        return f'<Attendance {self.student_id} {self.lecture} {self.date}>'

class Lecture(db.Model):
    """Lecture resource uploaded by admin."""
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(256), nullable=False)
    filename = db.Column(db.String(256))
    description = db.Column(db.Text, nullable=True)
    upload_date = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(UTC))
    course_id = db.Column(db.Integer, db.ForeignKey('course.id', ondelete="CASCADE"), nullable=True)
    admin_id = db.Column(db.Integer, db.ForeignKey('admin.id', ondelete="CASCADE"), nullable=False)

    def __repr__(self):
        return f'<Lecture {self.title}>'

class OnlineLecture(db.Model):
    """Online lecture sessions managed by admins."""
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(256), nullable=False)
    description = db.Column(db.Text)
    meeting_url = db.Column(db.String(512), nullable=False)
    scheduled_time = db.Column(db.DateTime, nullable=False)
    duration_minutes = db.Column(db.Integer, default=60)
    admin_id = db.Column(db.Integer, db.ForeignKey('admin.id', ondelete="CASCADE"), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id', ondelete="CASCADE"), nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(UTC))
    is_active = db.Column(db.Boolean, default=True)
    attendees = db.relationship('OnlineLectureAttendee', backref='lecture', lazy=True, cascade="all, delete-orphan")
    auto_managed = db.Column(db.Boolean, default=True)  # Whether this lecture is automatically managed
    timezone = db.Column(db.String(50), default='UTC')  # Store user's timezone

    def get_status(self):
        """Get the current status of the lecture based on time."""
        now_utc = datetime.now(UTC)
        # Make sure scheduled_time is timezone-aware
        lecture_time = self.scheduled_time.replace(tzinfo=UTC)
        end_time = lecture_time + timedelta(minutes=self.duration_minutes)
        
        # Calculate time differences
        time_until_start = (lecture_time - now_utc).total_seconds()
        time_until_end = (end_time - now_utc).total_seconds()
        
        if time_until_end <= 0:  # Lecture has ended
            return 'ended'
        elif time_until_start <= 0:  # Lecture is currently active
            return 'active'
        elif time_until_start <= 14400:  # Within 4 hours (14400 seconds) of start
            return 'ready'
        else:  # More than 4 hours before start
            return 'future'

    def should_be_active(self):
        """Check if the lecture should be active based on its schedule."""
        status = self.get_status()
        return status == 'active'

    def should_be_deleted(self):
        """Check if the lecture should be deleted based on its schedule."""
        status = self.get_status()
        return status == 'ended'

    def is_ready(self):
        """Check if the lecture is within 4 hours of starting."""
        status = self.get_status()
        return status == 'ready'

    def get_local_time(self, timezone_str=None):
        """Get the scheduled time in local timezone"""
        if timezone_str is None:
            timezone_str = self.timezone or 'UTC'
        tz = pytz.timezone(timezone_str)
        # Make sure we're working with a UTC time
        utc_time = self.scheduled_time.replace(tzinfo=UTC)
        return utc_time.astimezone(tz)
        
    def set_local_time(self, local_time, timezone_str):
        """Set the scheduled time from local timezone"""
        tz = pytz.timezone(timezone_str)
        local_dt = tz.localize(local_time)
        self.scheduled_time = local_dt.astimezone(UTC).replace(tzinfo=None)
        self.timezone = timezone_str
            
    def __repr__(self):
        local_time = self.get_local_time()
        return f'<OnlineLecture {self.title} at {local_time.strftime("%Y-%m-%d %H:%M %Z")}>'

class OnlineLectureAttendee(db.Model):
    """Students attending online lectures."""
    id = db.Column(db.Integer, primary_key=True)
    lecture_id = db.Column(db.Integer, db.ForeignKey('online_lecture.id', ondelete="CASCADE"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete="CASCADE"), nullable=False)
    joined_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(UTC))
    attendance_marked = db.Column(db.Boolean, nullable=False, default=False)
    engagement_score = db.Column(db.Float, nullable=False, default=0.0)  # Track student engagement
    duration = db.Column(db.Integer, nullable=False, default=0)  # Time spent in minutes
    interactions = db.Column(db.Text, nullable=True, default='{}')  # JSON string of student interactions

    def set_interactions(self, data):
        self.interactions = json.dumps(data)

    def get_interactions(self):
        return json.loads(self.interactions) if self.interactions else {}

    def __repr__(self):
        return f'<OnlineLectureAttendee lecture={self.lecture_id} student={self.student_id}>'

class Assignment(db.Model):
    """Course assignments and assessments."""
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id', ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    due_date = db.Column(db.DateTime, nullable=False)
    total_points = db.Column(db.Integer, default=100)
    assignment_type = db.Column(db.String(50))  # quiz, homework, project, etc.
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(UTC))
    is_active = db.Column(db.Boolean, default=True)
    
    # Relationships
    submissions = db.relationship('AssignmentSubmission', backref='assignment', lazy=True)

class AssignmentSubmission(db.Model):
    """Student assignment submissions."""
    id = db.Column(db.Integer, primary_key=True)
    assignment_id = db.Column(db.Integer, db.ForeignKey('assignment.id', ondelete="CASCADE"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete="CASCADE"), nullable=False)
    submission_date = db.Column(db.DateTime, default=lambda: datetime.now(UTC))
    file_path = db.Column(db.String(500))
    points_earned = db.Column(db.Float)
    feedback = db.Column(db.Text)
    status = db.Column(db.String(50), default='submitted')  # submitted, graded, returned

class CourseModule(db.Model):
    """Course learning modules and sections."""
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id', ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    order = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)
    start_date = db.Column(db.DateTime)
    end_date = db.Column(db.DateTime)
    
    # Relationships
    resources = db.relationship('ModuleResource', backref='module', lazy=True)

class ModuleResource(db.Model):
    """Learning resources within course modules."""
    id = db.Column(db.Integer, primary_key=True)
    module_id = db.Column(db.Integer, db.ForeignKey('course_module.id', ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    resource_type = db.Column(db.String(50))  # video, document, link, etc.
    content = db.Column(db.Text)
    file_path = db.Column(db.String(500))
    order = db.Column(db.Integer, default=0)
    is_required = db.Column(db.Boolean, default=False)

class StudentProgress(db.Model):
    """Track student progress in courses."""
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete="CASCADE"), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id', ondelete="CASCADE"), nullable=False)
    module_id = db.Column(db.Integer, db.ForeignKey('course_module.id', ondelete="CASCADE"), nullable=True)
    resource_id = db.Column(db.Integer, db.ForeignKey('module_resource.id', ondelete="CASCADE"), nullable=True)
    status = db.Column(db.String(50), default='not_started')  # not_started, in_progress, completed
    progress = db.Column(db.Float, default=0.0)  # Percentage complete
    last_accessed = db.Column(db.DateTime, default=lambda: datetime.now(UTC))
    completion_date = db.Column(db.DateTime)

class Discussion(db.Model):
    """Course discussion forums."""
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id', ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id', ondelete="CASCADE"), nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(UTC))
    is_announcement = db.Column(db.Boolean, default=False)
    
    # Relationships
    replies = db.relationship('DiscussionReply', backref='discussion', lazy=True)

    @property
    def replies_count(self):
        """Get the number of replies to this discussion."""
        return len(self.replies)

    @property
    def last_activity(self):
        """Get the timestamp of the last activity (either last reply or creation time)."""
        if self.replies:
            # Get the most recent reply
            latest_reply = max(self.replies, key=lambda r: r.created_at)
            return latest_reply.created_at
        return self.created_at

class DiscussionReply(db.Model):
    """Replies in course discussions."""
    id = db.Column(db.Integer, primary_key=True)
    discussion_id = db.Column(db.Integer, db.ForeignKey('discussion.id', ondelete="CASCADE"), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id', ondelete="CASCADE"), nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(UTC))
    parent_id = db.Column(db.Integer, db.ForeignKey('discussion_reply.id', ondelete="CASCADE"), nullable=True)
