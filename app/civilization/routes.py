from flask import render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from datetime import datetime
import hashlib
from app.civilization import civilization
from app.models import (
    CivilizationApplication, DormitoryAssignment, Dormitory,
    StudentProfile, Notification, Todo
)
from app import db

def calculate_plagiarism_score(content, existing_contents):
    if not content or not existing_contents:
        return 0.0
    
    content_hash = hashlib.md5(content.encode()).hexdigest()
    content_words = set(content.lower().split())
    
    max_score = 0.0
    for existing in existing_contents:
        if not existing:
            continue
        
        existing_words = set(existing.lower().split())
        if not content_words or not existing_words:
            continue
        
        intersection = content_words & existing_words
        union = content_words | existing_words
        
        if union:
            similarity = len(intersection) / len(union)
            if similarity > max_score:
                max_score = similarity
    
    return max_score

@civilization.route('/my-applications')
@login_required
def my_applications():
    if current_user.role != 'student' or not current_user.student_profile:
        flash('只有学生可以查看此页面', 'danger')
        return redirect(url_for('main.index'))
    
    student = current_user.student_profile
    
    page = request.args.get('page', 1, type=int)
    pagination = CivilizationApplication.query.filter_by(
        applicant_id=student.id
    ).order_by(CivilizationApplication.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    applications = pagination.items
    
    return render_template('civilization/my_applications.html',
                          applications=applications,
                          pagination=pagination)

@civilization.route('/apply', methods=['GET', 'POST'])
@login_required
def apply():
    if current_user.role != 'student' or not current_user.student_profile:
        flash('只有学生可以申请文明宿舍', 'danger')
        return redirect(url_for('main.index'))
    
    student = current_user.student_profile
    assignment = DormitoryAssignment.query.filter_by(
        student_profile_id=student.id, status='active'
    ).first()
    
    if not assignment:
        flash('您还没有分配宿舍', 'danger')
        return redirect(url_for('main.index'))
    
    dormitory = assignment.dormitory
    
    if request.method == 'POST':
        title = request.form.get('title')
        content = request.form.get('content')
        materials = request.form.get('materials', '')
        
        if not all([title, content]):
            flash('请填写标题和申报内容', 'danger')
            return redirect(url_for('civilization.apply'))
        
        pending_app = CivilizationApplication.query.filter_by(
            applicant_id=student.id,
            status='pending'
        ).first()
        
        if pending_app:
            flash('您已有待审核的文明宿舍申请', 'danger')
            return redirect(url_for('civilization.my_applications'))
        
        existing_apps = CivilizationApplication.query.filter(
            CivilizationApplication.status.in_(['approved', 'pending']),
            CivilizationApplication.dormitory_id == dormitory.id
        ).all()
        
        existing_contents = [app.content for app in existing_apps]
        plagiarism_score = calculate_plagiarism_score(content, existing_contents)
        
        is_plagiarized = plagiarism_score > 0.7
        
        application = CivilizationApplication(
            applicant_id=student.id,
            dormitory_id=dormitory.id,
            title=title,
            content=content,
            materials=materials,
            plagiarism_score=plagiarism_score,
            is_plagiarized=is_plagiarized,
            status='pending'
        )
        db.session.add(application)
        db.session.commit()
        
        if is_plagiarized:
            flash(f'申请已提交，但检测到内容重复度较高 ({plagiarism_score:.1%})，请等待审核', 'warning')
        else:
            flash('文明宿舍申请已提交，请等待审核', 'success')
        
        return redirect(url_for('civilization.my_applications'))
    
    return render_template('civilization/apply.html', dormitory=dormitory)

@civilization.route('/applications/pending')
@login_required
def pending_applications():
    if not current_user.is_dorm_manager():
        flash('您没有权限查看此页面', 'danger')
        return redirect(url_for('main.index'))
    
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', 'pending')
    
    query = CivilizationApplication.query
    if status:
        query = query.filter(CivilizationApplication.status == status)
    
    pagination = query.order_by(CivilizationApplication.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    applications = pagination.items
    
    return render_template('civilization/pending_applications.html',
                          applications=applications,
                          pagination=pagination,
                          current_status=status)

@civilization.route('/applications/<int:app_id>')
@login_required
def application_detail(app_id):
    application = CivilizationApplication.query.get_or_404(app_id)
    
    is_owner = (current_user.role == 'student' and 
                 current_user.student_profile and 
                 application.applicant_id == current_user.student_profile.id)
    
    is_manager = current_user.is_dorm_manager()
    
    if not is_owner and not is_manager:
        flash('您没有权限查看此申请', 'danger')
        return redirect(url_for('main.index'))
    
    return render_template('civilization/application_detail.html',
                          application=application)

@civilization.route('/applications/<int:app_id>/review', methods=['POST'])
@login_required
def review_application(app_id):
    if not current_user.is_dorm_manager():
        flash('您没有权限执行此操作', 'danger')
        return redirect(url_for('main.index'))
    
    application = CivilizationApplication.query.get_or_404(app_id)
    
    if application.status != 'pending':
        flash('该申请已处理', 'danger')
        return redirect(url_for('civilization.pending_applications'))
    
    action = request.form.get('action')
    admin_comment = request.form.get('admin_comment', '')
    
    if action == 'approve':
        application.status = 'approved'
    elif action == 'reject':
        application.status = 'rejected'
    else:
        flash('无效的操作', 'danger')
        return redirect(url_for('civilization.pending_applications'))
    
    application.admin_comment = admin_comment
    application.reviewed_at = datetime.utcnow()
    application.reviewed_by = current_user.id
    
    applicant = application.applicant
    notification = Notification(
        user_id=applicant.user_id,
        title=f'文明宿舍申请{"已通过" if action == "approve" else "被拒绝"}',
        content=f'您的文明宿舍申请《{application.title}》{"已通过审核" if action == "approve" else "审核未通过"}。管理员备注：{admin_comment}',
        notification_type='civilization'
    )
    db.session.add(notification)
    
    db.session.commit()
    
    flash(f'申请已{"批准" if action == "approve" else "拒绝"}', 'success')
    return redirect(url_for('civilization.pending_applications'))

@civilization.route('/applications/approved')
@login_required
def approved_applications():
    if not current_user.is_dorm_manager():
        flash('您没有权限查看此页面', 'danger')
        return redirect(url_for('main.index'))
    
    page = request.args.get('page', 1, type=int)
    
    pagination = CivilizationApplication.query.filter_by(
        status='approved'
    ).order_by(CivilizationApplication.reviewed_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    applications = pagination.items
    
    return render_template('civilization/approved_applications.html',
                          applications=applications,
                          pagination=pagination)

@civilization.route('/api/check-plagiarism', methods=['POST'])
@login_required
def check_plagiarism():
    if current_user.role != 'student' or not current_user.student_profile:
        return jsonify({'success': False, 'message': '只有学生可以使用此功能'}), 403
    
    content = request.json.get('content', '')
    if not content:
        return jsonify({'success': False, 'message': '请输入内容'}), 400
    
    student = current_user.student_profile
    assignment = DormitoryAssignment.query.filter_by(
        student_profile_id=student.id, status='active'
    ).first()
    
    if not assignment:
        return jsonify({'success': False, 'message': '您还没有分配宿舍'}), 400
    
    dormitory = assignment.dormitory
    
    existing_apps = CivilizationApplication.query.filter(
        CivilizationApplication.status.in_(['approved', 'pending']),
        CivilizationApplication.dormitory_id == dormitory.id,
        CivilizationApplication.applicant_id != student.id
    ).all()
    
    existing_contents = [app.content for app in existing_apps]
    plagiarism_score = calculate_plagiarism_score(content, existing_contents)
    
    is_plagiarized = plagiarism_score > 0.7
    
    return jsonify({
        'success': True,
        'plagiarism_score': plagiarism_score,
        'is_plagiarized': is_plagiarized,
        'message': '高重复度，请修改内容' if is_plagiarized else '内容正常'
    })
