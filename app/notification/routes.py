from flask import render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from datetime import datetime
from app.notification import notification
from app.models import Notification, Todo, User, StudentProfile
from app import db, mail
from flask_mail import Message

@notification.route('/list')
@login_required
def list():
    page = request.args.get('page', 1, type=int)
    is_read = request.args.get('is_read', '')
    notification_type = request.args.get('type', '')
    
    query = Notification.query.filter_by(user_id=current_user.id)
    
    if is_read:
        query = query.filter(Notification.is_read == (is_read == 'true'))
    if notification_type:
        query = query.filter(Notification.notification_type == notification_type)
    
    pagination = query.order_by(Notification.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    notifications = pagination.items
    
    unread_count = Notification.query.filter_by(
        user_id=current_user.id, is_read=False
    ).count()
    
    return render_template('notification/list.html',
                          notifications=notifications,
                          pagination=pagination,
                          unread_count=unread_count,
                          request_args=request.args)

@notification.route('/<int:notif_id>')
@login_required
def detail(notif_id):
    notification = Notification.query.get_or_404(notif_id)
    
    if notification.user_id != current_user.id:
        flash('您没有权限查看此通知', 'danger')
        return redirect(url_for('notification.list'))
    
    if not notification.is_read:
        notification.is_read = True
        notification.read_at = datetime.utcnow()
        db.session.commit()
    
    return render_template('notification/detail.html', notification=notification)

@notification.route('/mark-all-read', methods=['POST'])
@login_required
def mark_all_read():
    unread_notifications = Notification.query.filter_by(
        user_id=current_user.id, is_read=False
    ).all()
    
    for notif in unread_notifications:
        notif.is_read = True
        notif.read_at = datetime.utcnow()
    
    db.session.commit()
    
    flash('所有通知已标记为已读', 'success')
    return redirect(url_for('notification.list'))

@notification.route('/todos')
@login_required
def todos():
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', 'pending')
    priority = request.args.get('priority', '')
    todo_type = request.args.get('type', '')
    
    query = Todo.query.filter_by(user_id=current_user.id)
    
    if status:
        query = query.filter(Todo.status == status)
    if priority:
        query = query.filter(Todo.priority == priority)
    if todo_type:
        query = query.filter(Todo.todo_type == todo_type)
    
    pagination = query.order_by(
        Todo.priority.desc(), Todo.created_at.desc()
    ).paginate(page=page, per_page=20, error_out=False)
    todos = pagination.items
    
    pending_count = Todo.query.filter_by(
        user_id=current_user.id, status='pending'
    ).count()
    
    return render_template('notification/todos.html',
                          todos=todos,
                          pagination=pagination,
                          pending_count=pending_count,
                          request_args=request.args)

@notification.route('/todos/<int:todo_id>/complete', methods=['POST'])
@login_required
def complete_todo(todo_id):
    todo = Todo.query.get_or_404(todo_id)
    
    if todo.user_id != current_user.id:
        return jsonify({'success': False, 'message': '您没有权限操作此待办'}), 403
    
    if todo.status == 'completed':
        return jsonify({'success': False, 'message': '该待办已完成'}), 400
    
    todo.status = 'completed'
    todo.completed_at = datetime.utcnow()
    db.session.commit()
    
    return jsonify({'success': True, 'message': '待办已完成'})

@notification.route('/todos/<int:todo_id>/cancel', methods=['POST'])
@login_required
def cancel_todo(todo_id):
    todo = Todo.query.get_or_404(todo_id)
    
    if todo.user_id != current_user.id:
        return jsonify({'success': False, 'message': '您没有权限操作此待办'}), 403
    
    todo.status = 'cancelled'
    db.session.commit()
    
    return jsonify({'success': True, 'message': '待办已取消'})

@notification.route('/todos/add', methods=['POST'])
@login_required
def add_todo():
    title = request.form.get('title')
    description = request.form.get('description', '')
    priority = request.form.get('priority', 'medium')
    todo_type = request.form.get('type', 'general')
    due_date_str = request.form.get('due_date', '')
    
    if not title:
        flash('请输入待办标题', 'danger')
        return redirect(url_for('notification.todos'))
    
    due_date = None
    if due_date_str:
        try:
            due_date = datetime.strptime(due_date_str, '%Y-%m-%d %H:%M')
        except:
            flash('截止时间格式错误', 'danger')
            return redirect(url_for('notification.todos'))
    
    todo = Todo(
        user_id=current_user.id,
        title=title,
        description=description,
        priority=priority,
        todo_type=todo_type,
        due_date=due_date,
        status='pending'
    )
    db.session.add(todo)
    db.session.commit()
    
    flash('待办已添加', 'success')
    return redirect(url_for('notification.todos'))

@notification.route('/api/unread-count')
@login_required
def unread_count():
    count = Notification.query.filter_by(
        user_id=current_user.id, is_read=False
    ).count()
    
    pending_count = Todo.query.filter_by(
        user_id=current_user.id, status='pending'
    ).count()
    
    return jsonify({
        'success': True,
        'notification_count': count,
        'todo_count': pending_count,
        'total': count + pending_count
    })

@notification.route('/api/latest')
@login_required
def latest():
    notifications = Notification.query.filter_by(
        user_id=current_user.id, is_read=False
    ).order_by(Notification.created_at.desc()).limit(5).all()
    
    result = []
    for notif in notifications:
        result.append({
            'id': notif.id,
            'title': notif.title,
            'content': notif.content,
            'type': notif.notification_type,
            'created_at': notif.created_at.isoformat()
        })
    
    return jsonify({'success': True, 'notifications': result})

def send_email_notification(user, subject, body):
    if not user.email:
        return False
    
    try:
        msg = Message(
            subject=subject,
            recipients=[user.email],
            body=body
        )
        mail.send(msg)
        return True
    except Exception as e:
        print(f"发送邮件失败: {e}")
        return False

def create_notification(user_id, title, content, notification_type='system', send_email=False):
    notification = Notification(
        user_id=user_id,
        title=title,
        content=content,
        notification_type=notification_type,
        is_read=False,
        sent_by_email=False
    )
    db.session.add(notification)
    
    if send_email:
        user = User.query.get(user_id)
        if user and user.email:
            sent = send_email_notification(user, title, content)
            if sent:
                notification.sent_by_email = True
    
    db.session.commit()
    return notification

def create_todo(user_id, title, description, todo_type='general', priority='medium', related_id=None, due_date=None):
    todo = Todo(
        user_id=user_id,
        title=title,
        description=description,
        todo_type=todo_type,
        priority=priority,
        related_id=related_id,
        due_date=due_date,
        status='pending'
    )
    db.session.add(todo)
    db.session.commit()
    return todo

def notify_fee_arrears(student_id, amount, fee_type, billing_month):
    student = StudentProfile.query.filter_by(student_id=student_id).first()
    if not student:
        return
    
    user = User.query.get(student.user_id)
    if not user:
        return
    
    title = f'{billing_month} {fee_type}费欠费提醒'
    content = f'您本月的{fee_type}费用为 {amount:.2f} 元，当前账户余额不足，请及时充值以避免影响正常使用。'
    
    create_notification(
        user_id=user.id,
        title=title,
        content=content,
        notification_type='fee',
        send_email=True
    )
    
    create_todo(
        user_id=user.id,
        title=f'缴纳{billing_month}{fee_type}费',
        description=f'需要缴纳 {amount:.2f} 元，请及时充值',
        todo_type='fee',
        priority='high'
    )

def notify_room_change_approved(student_id, new_dorm_info):
    student = StudentProfile.query.get(student_id)
    if not student:
        return
    
    user = User.query.get(student.user_id)
    if not user:
        return
    
    title = '调宿申请已批准'
    content = f'您的调宿申请已批准，新宿舍为：{new_dorm_info}。请按时完成搬迁。'
    
    create_notification(
        user_id=user.id,
        title=title,
        content=content,
        notification_type='dormitory',
        send_email=True
    )

def notify_check_out_approved(student_id, dorm_info):
    student = StudentProfile.query.get(student_id)
    if not student:
        return
    
    user = User.query.get(student.user_id)
    if not user:
        return
    
    title = '退宿申请已批准'
    content = f'您的退宿申请已批准，原宿舍：{dorm_info}。请按时完成退宿手续。'
    
    create_notification(
        user_id=user.id,
        title=title,
        content=content,
        notification_type='dormitory',
        send_email=True
    )

def notify_civilization_result(student_id, application_title, is_approved, comment=''):
    student = StudentProfile.query.get(student_id)
    if not student:
        return
    
    user = User.query.get(student.user_id)
    if not user:
        return
    
    result = '已通过' if is_approved else '未通过'
    title = f'文明宿舍申请{result}'
    content = f'您的文明宿舍申请《{application_title}》审核{result}。'
    if comment:
        content += f' 管理员备注：{comment}'
    
    create_notification(
        user_id=user.id,
        title=title,
        content=content,
        notification_type='civilization',
        send_email=True
    )

def notify_dorm_inspection(student_ids, inspection_date, building_floor):
    for student_id in student_ids:
        student = StudentProfile.query.get(student_id)
        if not student:
            continue
        
        user = User.query.get(student.user_id)
        if not user:
            continue
        
        title = '宿舍检查通知'
        content = f'宿管将于 {inspection_date} 对 {building_floor} 进行宿舍检查，请提前做好准备。'
        
        create_notification(
            user_id=user.id,
            title=title,
            content=content,
            notification_type='inspection',
            send_email=True
        )
        
        create_todo(
            user_id=user.id,
            title='准备宿舍检查',
            description=f'{building_floor} 将于 {inspection_date} 进行检查',
            todo_type='inspection',
            priority='medium'
        )

def notify_approaching_reservation(student_id, facility_name, start_time, minutes_before=30):
    student = StudentProfile.query.get(student_id)
    if not student:
        return
    
    user = User.query.get(student.user_id)
    if not user:
        return
    
    title = '设施预约提醒'
    content = f'您预约的 {facility_name} 将在 {minutes_before} 分钟后开始（{start_time.strftime("%Y-%m-%d %H:%M")}），请准时到场。'
    
    create_notification(
        user_id=user.id,
        title=title,
        content=content,
        notification_type='facility',
        send_email=True
    )
