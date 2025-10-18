from app import app, db
from models import Attendance, Course
from sqlalchemy import text

def migrate_attendance_course_id():
    with app.app_context():
        # Add course_id column if it doesn't exist
        try:
            db.session.execute(text('ALTER TABLE attendance ADD COLUMN course_id INTEGER REFERENCES course(id) ON DELETE CASCADE'))
            db.session.commit()
        except Exception as e:
            print(f"Column might already exist: {e}")
            db.session.rollback()
        
        # Get all attendance records
        attendances = Attendance.query.all()
        
        # Update each attendance record with course_id
        for att in attendances:
            if att.lecture:
                # Extract course code from lecture field (format: "CODE - Name")
                course_code = att.lecture.split(' - ')[0].strip()
                course = Course.query.filter_by(code=course_code).first()
                if course:
                    att.course_id = course.id
        
        # Commit changes
        db.session.commit()
        print("Migration completed successfully!")

if __name__ == '__main__':
    migrate_attendance_course_id()
