from datetime import datetime
from models import db, OnlineLecture
import threading
import time

def update_lecture_states():
    """Update lecture states based on their scheduled times."""
    while True:
        try:
            from app import app
            with app.app_context():
                # Get all lectures that haven't been deleted
                lectures = OnlineLecture.query.all()
                
                for lecture in lectures:
                    current_status = lecture.get_status()
                    
                    if current_status == 'active' and not lecture.is_active:
                        # Activate the lecture
                        lecture.is_active = True
                        db.session.add(lecture)
                    
                    elif current_status != 'active' and lecture.is_active:
                        # Deactivate the lecture
                        lecture.is_active = False
                        db.session.add(lecture)
                    
                    if current_status == 'ended':
                        # Delete the lecture
                        db.session.delete(lecture)
                
                db.session.commit()
                
        except Exception as e:
            print(f"Error updating lecture states: {str(e)}")
        
        # Sleep for 1 minute before next check
        time.sleep(60)

def start_scheduler():
    """Start the lecture scheduler in a background thread."""
    scheduler_thread = threading.Thread(target=update_lecture_states, daemon=True)
    scheduler_thread.start()
