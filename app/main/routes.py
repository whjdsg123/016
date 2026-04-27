from flask import render_template, redirect, url_for, flash
from flask_login import login_required, current_user
from app.main import main
from app.models import Notification, Todo, Dormitory, StudentProfile, DormitoryAssignment
from app import db

@main.route('/')
@main.route('/index')
@login_required
def index():
    notifications = Notification.query.filter_by(
        user_id=current_user.id, is_read=False
    ).order_by(Notification.created_at.desc()).limit(5).all()
    
    todos = Todo.query.filter_by(
        user_id=current_user.id, status='pending'
    ).order_by(Todo.created_at.desc()).limit(5).all()
    
    dormitory_info = None
    if current_user.role == 'student' and current_user.student_profile:
        assignment = DormitoryAssignment.query.filter_by(
            student_profile_id=current_user.student_profile.id,
            status='active'
        ).first()
        if assignment:
            dormitory_info = {
                'building': assignment.dormitory.building,
                'room': assignment.dormitory.room_number,
                'floor': assignment.dormitory.floor,
                'type': assignment.dormitory.dorm_type
            }
    
    stats = {}
    if current_user.is_dorm_manager():
        stats = {
            'total_dorms': Dormitory.query.count(),
            'available_dorms': Dormitory.query.filter(Dormitory.current_occupants < Dormitory.capacity).count(),
            'total_students': StudentProfile.query.count(),
        }
    
    return render_template('index.html', 
                          notifications=notifications, 
                          todos=todos,
                          dormitory_info=dormitory_info,
                          stats=stats)

@main.route('/dashboard')
@login_required
def dashboard():
    return redirect(url_for('main.index'))
