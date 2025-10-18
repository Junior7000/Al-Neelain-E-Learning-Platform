from app import app, db
from models import User, Course, OnlineLecture, OnlineLectureAttendee, Admin
from datetime import datetime, UTC
import sys

def upgrade_database():
    """Upgrade the database schema while preserving existing data"""
    with app.app_context():
        try:
            # Backup existing data
            print("Backing up existing data...")
            existing_users = db.session.query(User).all()
            existing_courses = db.session.query(Course).all()
            existing_lectures = db.session.query(OnlineLecture).all()
            existing_admins = db.session.query(Admin).all()
            
            # Store necessary data
            users_data = [(u.college_id, u.name, u.password_hash, u.last_login) 
                         for u in existing_users]
            courses_data = [(c.code, c.name, c.description, c.instructor, 
                           c.semester, c.schedule, c.admin_id, c.created_at) 
                          for c in existing_courses]
            admin_data = [(a.email, a.password_hash) for a in existing_admins]
            
            # Drop and recreate all tables
            print("Recreating database schema...")
            db.drop_all()
            db.create_all()
            
            # Restore admins
            print("Restoring admin data...")
            for email, password_hash in admin_data:
                admin = Admin(email=email, password_hash=password_hash)
                db.session.add(admin)
            db.session.commit()
            
            # Restore users with new schema
            print("Restoring user data...")
            for college_id, name, password_hash, last_login in users_data:
                user = User(
                    college_id=college_id,
                    name=name,
                    password_hash=password_hash,
                    email=f"{college_id}@temp.edu",  # Temporary email
                    last_login=last_login,
                    created_at=datetime.now(UTC),
                    is_active=True,
                    preferences='{}',
                    notification_preferences='{}'
                )
                db.session.add(user)
            
            # Restore courses with new schema
            print("Restoring course data...")
            for code, name, desc, instructor, semester, schedule, admin_id, created_at in courses_data:
                course = Course(
                    code=code,
                    name=name,
                    description=desc,
                    instructor=instructor,
                    semester=semester,
                    schedule=schedule,
                    admin_id=admin_id,
                    created_at=created_at,
                    course_format='blended',
                    is_active=True,
                    prerequisites='[]'
                )
                db.session.add(course)
            
            db.session.commit()
            
            # Initialize default values for new columns
            print("Initializing new column defaults...")
            db.session.execute(db.text('UPDATE online_lecture SET timezone = "UTC" WHERE timezone IS NULL'))
            db.session.execute(db.text('UPDATE online_lecture SET auto_managed = 1 WHERE auto_managed IS NULL'))
            db.session.execute(db.text('UPDATE user SET preferences = "{}" WHERE preferences IS NULL'))
            db.session.execute(db.text('UPDATE user SET notification_preferences = "{}" WHERE notification_preferences IS NULL'))
            db.session.commit()
            
            print("Database schema updated successfully!")
            print("NOTE: All user emails have been temporarily set to '<college_id>@temp.edu'")
            print("      Please ask users to update their email addresses.")
            
        except Exception as e:
            print(f"Error during migration: {e}")
            db.session.rollback()

if __name__ == '__main__':
    if input("This will reset the database. All data will be lost! Continue? (y/N): ").lower() != 'y':
        print("Operation cancelled.")
        sys.exit(1)
    
    upgrade_database()
