from flask import Blueprint, render_template, request, flash, redirect, url_for
from flask_login import login_required, current_user
from models import db, Discussion, DiscussionReply, Course
from datetime import datetime, UTC

discussions = Blueprint('discussions', __name__)

@discussions.route('/course/<int:course_id>/discussions')
@login_required
def list_discussions(course_id):
    course = Course.query.get_or_404(course_id)
    discussions = Discussion.query.filter_by(course_id=course_id).order_by(Discussion.created_at.desc()).all()
    return render_template('discussions/list.html', 
                         course=course, 
                         discussions=discussions)

@discussions.route('/discussion/<int:discussion_id>')
@login_required
def view_discussion(discussion_id):
    discussion = Discussion.query.get_or_404(discussion_id)
    replies = DiscussionReply.query.filter_by(discussion_id=discussion_id, parent_id=None).all()
    
    # Get nested replies
    nested_replies = {}
    for reply in DiscussionReply.query.filter(DiscussionReply.discussion_id == discussion_id,
                                            DiscussionReply.parent_id != None).all():
        if reply.parent_id not in nested_replies:
            nested_replies[reply.parent_id] = []
        nested_replies[reply.parent_id].append(reply)
    
    return render_template('discussions/view.html',
                         discussion=discussion,
                         replies=replies,
                         nested_replies=nested_replies)

@discussions.route('/course/<int:course_id>/discussions/create', methods=['GET', 'POST'])
@login_required
def create_discussion(course_id):
    course = Course.query.get_or_404(course_id)
    
    if request.method == 'POST':
        title = request.form.get('title')
        content = request.form.get('content')
        is_announcement = bool(request.form.get('is_announcement', False))
        
        if not title or not content:
            flash('Title and content are required', 'error')
            return redirect(request.url)
        
        discussion = Discussion(
            course_id=course_id,
            title=title,
            content=content,
            created_by=current_user.id,
            is_announcement=is_announcement
        )
        
        db.session.add(discussion)
        db.session.commit()
        
        flash('Discussion created successfully', 'success')
        return redirect(url_for('discussions.view_discussion', discussion_id=discussion.id))
    
    return render_template('discussions/create.html', course=course)

@discussions.route('/discussion/<int:discussion_id>/reply', methods=['POST'])
@login_required
def reply_discussion(discussion_id):
    discussion = Discussion.query.get_or_404(discussion_id)
    content = request.form.get('content')
    parent_id = request.form.get('parent_id', type=int)
    
    if not content:
        flash('Reply content is required', 'error')
        return redirect(url_for('discussions.view_discussion', discussion_id=discussion_id))
    
    reply = DiscussionReply(
        discussion_id=discussion_id,
        content=content,
        created_by=current_user.id,
        parent_id=parent_id
    )
    
    db.session.add(reply)
    db.session.commit()
    
    flash('Reply added successfully', 'success')
    return redirect(url_for('discussions.view_discussion', discussion_id=discussion_id))

@discussions.route('/discussion/<int:discussion_id>/delete', methods=['POST'])
@login_required
def delete_discussion(discussion_id):
    discussion = Discussion.query.get_or_404(discussion_id)
    
    # Only allow the creator or admin to delete
    if not hasattr(current_user, 'email') and discussion.created_by != current_user.id:
        flash('You do not have permission to delete this discussion', 'danger')
        return redirect(url_for('discussions.view_discussion', discussion_id=discussion_id))
    
    course_id = discussion.course_id
    db.session.delete(discussion)
    db.session.commit()
    
    flash('Discussion deleted successfully', 'success')
    return redirect(url_for('admin_course_details', course_id=course_id))
