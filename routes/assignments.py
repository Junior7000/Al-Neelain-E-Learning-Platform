from flask import Blueprint, render_template, request, flash, redirect, url_for, current_app
from flask_login import login_required, current_user
from models import db, Assignment, AssignmentSubmission, Course
from werkzeug.utils import secure_filename
import os
from datetime import datetime, UTC

assignments = Blueprint('assignments', __name__)

ALLOWED_EXTENSIONS = {'pdf', 'doc', 'docx', 'txt', 'zip', 'rar', '7z'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@assignments.route('/course/<int:course_id>/assignments/create', methods=['GET', 'POST'])
@login_required
def create_assignment(course_id):
    # Only allow admins to create assignments
    if not hasattr(current_user, 'email'):
        flash('Access denied', 'danger')
        return redirect(url_for('student_dashboard'))

    course = Course.query.get_or_404(course_id)
    
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        due_date = request.form.get('due_date')
        total_points = request.form.get('total_points', type=int)
        assignment_type = request.form.get('assignment_type')
        
        if not all([title, description, due_date, total_points, assignment_type]):
            flash('All fields are required', 'danger')
            return redirect(request.url)
        
        try:
            # Convert due date string to datetime
            due_date = datetime.strptime(due_date, '%Y-%m-%dT%H:%M').replace(tzinfo=UTC)
            
            assignment = Assignment(
                course_id=course_id,
                title=title,
                description=description,
                due_date=due_date,
                total_points=total_points,
                assignment_type=assignment_type
            )
            
            # Handle file attachment if provided
            if 'attachment' in request.files:
                file = request.files['attachment']
                if file and file.filename and allowed_file(file.filename):
                    filename = secure_filename(file.filename)
                    # Create unique filename with timestamp
                    timestamp = datetime.now(UTC).strftime('%Y%m%d_%H%M%S_')
                    filename = timestamp + filename
                    
                    # Save file
                    uploads_dir = os.path.join(current_app.root_path, 'uploads', 'assignments')
                    os.makedirs(uploads_dir, exist_ok=True)
                    file_path = os.path.join(uploads_dir, filename)
                    file.save(file_path)
                    assignment.attachment_path = file_path
            
            db.session.add(assignment)
            db.session.commit()
            
            flash('Assignment created successfully', 'success')
            return redirect(url_for('admin_course_details', course_id=course_id))
            
        except Exception as e:
            flash(f'Error creating assignment: {str(e)}', 'danger')
            return redirect(request.url)
    
    return render_template('assignments/create.html', course=course)

@assignments.route('/assignment/<int:assignment_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_assignment(assignment_id):
    # Only allow admins to edit assignments
    if not hasattr(current_user, 'email'):
        flash('Access denied', 'danger')
        return redirect(url_for('student_dashboard'))
    
    assignment = Assignment.query.get_or_404(assignment_id)
    
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        due_date = request.form.get('due_date')
        total_points = request.form.get('total_points', type=int)
        assignment_type = request.form.get('assignment_type')
        
        if not all([title, description, due_date, total_points, assignment_type]):
            flash('All fields are required', 'danger')
            return redirect(request.url)
        
        try:
            # Update assignment
            assignment.title = title
            assignment.description = description
            assignment.due_date = datetime.strptime(due_date, '%Y-%m-%dT%H:%M').replace(tzinfo=UTC)
            assignment.total_points = total_points
            assignment.assignment_type = assignment_type
            
            # Handle new attachment if provided
            if 'attachment' in request.files:
                file = request.files['attachment']
                if file and file.filename and allowed_file(file.filename):
                    # Remove old attachment if exists
                    if assignment.attachment_path and os.path.exists(assignment.attachment_path):
                        os.remove(assignment.attachment_path)
                    
                    # Save new attachment
                    filename = secure_filename(file.filename)
                    timestamp = datetime.now(UTC).strftime('%Y%m%d_%H%M%S_')
                    filename = timestamp + filename
                    
                    uploads_dir = os.path.join(current_app.root_path, 'uploads', 'assignments')
                    os.makedirs(uploads_dir, exist_ok=True)
                    file_path = os.path.join(uploads_dir, filename)
                    file.save(file_path)
                    assignment.attachment_path = file_path
            
            db.session.commit()
            flash('Assignment updated successfully', 'success')
            return redirect(url_for('admin_course_details', course_id=assignment.course_id))
            
        except Exception as e:
            flash(f'Error updating assignment: {str(e)}', 'danger')
            return redirect(request.url)
    
    return render_template('assignments/edit.html', assignment=assignment)

@assignments.route('/assignment/<int:assignment_id>/delete', methods=['POST'])
@login_required
def delete_assignment(assignment_id):
    # Only allow admins to delete assignments
    if not hasattr(current_user, 'email'):
        flash('Access denied', 'danger')
        return redirect(url_for('student_dashboard'))
    
    assignment = Assignment.query.get_or_404(assignment_id)
    course_id = assignment.course_id
    
    try:
        # Delete assignment attachment if exists
        if assignment.attachment_path and os.path.exists(assignment.attachment_path):
            os.remove(assignment.attachment_path)
        
        # Delete all submission files
        submissions = AssignmentSubmission.query.filter_by(assignment_id=assignment_id).all()
        for submission in submissions:
            if submission.file_path and os.path.exists(submission.file_path):
                os.remove(submission.file_path)
        
        # Delete the assignment and its submissions (cascade will handle submissions)
        db.session.delete(assignment)
        db.session.commit()
        
        flash('Assignment deleted successfully', 'success')
    except Exception as e:
        flash(f'Error deleting assignment: {str(e)}', 'danger')
    
    return redirect(url_for('admin_course_details', course_id=course_id))

@assignments.route('/course/<int:course_id>/assignments')
@login_required
def list_assignments(course_id):
    course = Course.query.get_or_404(course_id)
    assignments = Assignment.query.filter_by(course_id=course_id, is_active=True).all()
    
    # Get submission status for each assignment
    assignment_status = {}
    for assignment in assignments:
        submission = AssignmentSubmission.query.filter_by(
            assignment_id=assignment.id,
            student_id=current_user.id
        ).first()
        assignment_status[assignment.id] = submission.status if submission else 'not_submitted'
    
    return render_template('assignments/list.html', 
                         course=course, 
                         assignments=assignments,
                         assignment_status=assignment_status)

@assignments.route('/assignment/<int:assignment_id>')
@login_required
def view_assignment(assignment_id):
    assignment = Assignment.query.get_or_404(assignment_id)
    submission = AssignmentSubmission.query.filter_by(
        assignment_id=assignment_id,
        student_id=current_user.id
    ).first()
    
    return render_template('assignments/view.html', 
                         assignment=assignment, 
                         submission=submission)

@assignments.route('/assignment/<int:assignment_id>/submit', methods=['GET', 'POST'])
@login_required
def submit_assignment(assignment_id):
    if not hasattr(current_user, 'college_id'):
        flash('Access denied', 'danger')
        return redirect(url_for('admin_dashboard'))
        
    assignment = Assignment.query.get_or_404(assignment_id)
    
    # Check if assignment is past due
    now_utc = datetime.now(UTC)
    assignment_due = assignment.due_date.replace(tzinfo=UTC) if assignment.due_date.tzinfo is None else assignment.due_date
    if assignment_due < now_utc:
        flash('This assignment has passed its due date', 'danger')
        return redirect(url_for('assignments.view_assignment', assignment_id=assignment_id))
    
    if request.method == 'POST':
        if 'file' not in request.files:
            flash('No file submitted', 'error')
            return redirect(request.url)
        
        file = request.files['file']
        if file.filename == '':
            flash('No file selected', 'error')
            return redirect(request.url)
        
        if file:
            filename = secure_filename(file.filename)
            # Create unique filename with timestamp
            timestamp = datetime.now(UTC).strftime('%Y%m%d_%H%M%S_')
            filename = timestamp + filename
            
            # Save file
            uploads_dir = os.path.join(current_app.root_path, 'uploads', 'assignments', str(assignment_id))
            os.makedirs(uploads_dir, exist_ok=True)
            file_path = os.path.join(uploads_dir, filename)
            file.save(file_path)
            
            # Create or update submission
            submission = AssignmentSubmission.query.filter_by(
                assignment_id=assignment_id,
                student_id=current_user.id
            ).first()
            
            if submission:
                # Delete old file if it exists
                if submission.file_path and os.path.exists(submission.file_path):
                    os.remove(submission.file_path)
                submission.file_path = file_path
                submission.submission_date = datetime.now(UTC)
                submission.status = 'submitted'
            else:
                submission = AssignmentSubmission(
                    assignment_id=assignment_id,
                    student_id=current_user.id,
                    file_path=file_path,
                    status='submitted'
                )
                db.session.add(submission)
            
            db.session.commit()
            flash('Assignment submitted successfully', 'success')
            return redirect(url_for('assignments.view_assignment', assignment_id=assignment_id))
    
    return render_template('assignments/submit.html', assignment=assignment)
