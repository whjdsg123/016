from flask import render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from datetime import datetime
from app.dormitory import dormitory
from app.models import (
    Dormitory, DormitoryAssignment, StudentProfile,
    RoomChangeRequest, CheckOutRecord, User, StudentAccount, 
    DormFeeRecord, Notification, Todo
)
from app import db
from config import Config

def send_notification_to_user(user_id, title, content, notification_type='dormitory'):
    notification = Notification(
        user_id=user_id,
        title=title,
        content=content,
        notification_type=notification_type,
        is_read=False
    )
    db.session.add(notification)

def create_todo_for_manager(title, description, related_id=None, todo_type='dormitory'):
    managers = User.query.filter(User.role.in_(['admin', 'dorm_manager'])).all()
    for manager in managers:
        todo = Todo(
            user_id=manager.id,
            title=title,
            description=description,
            todo_type=todo_type,
            related_id=related_id,
            priority='medium',
            status='pending'
        )
        db.session.add(todo)

def check_bed_conflict(dormitory_id, bed_number):
    if bed_number is None:
        return False
    
    existing = DormitoryAssignment.query.filter_by(
        dormitory_id=dormitory_id,
        bed_number=bed_number,
        status='active'
    ).first()
    
    return existing is not None

def get_available_beds(dormitory):
    all_beds = set(range(1, dormitory.capacity + 1))
    occupied_beds = set()
    
    assignments = DormitoryAssignment.query.filter_by(
        dormitory_id=dormitory.id,
        status='active'
    ).all()
    
    for assignment in assignments:
        if assignment.bed_number:
            occupied_beds.add(assignment.bed_number)
    
    return sorted(list(all_beds - occupied_beds))

def check_student_eligibility_for_checkin(student_profile):
    if not student_profile:
        return False, "学生信息不存在"
    
    account = StudentAccount.query.filter_by(
        student_profile_id=student_profile.id
    ).first()
    
    if not account:
        return True, "账户尚未创建，允许入住"
    
    if account.is_in_arrears():
        return False, f"账户欠费，当前可用余额：{account.available_balance:.2f} 元"
    
    return True, "检查通过"

@dormitory.route('/list')
@login_required
def list():
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    building = request.args.get('building', '')
    floor = request.args.get('floor', '')
    status = request.args.get('status', '')
    dorm_type = request.args.get('dorm_type', '')
    
    query = Dormitory.query
    if building:
        query = query.filter(Dormitory.building == building)
    if floor:
        query = query.filter(Dormitory.floor == int(floor))
    if status:
        query = query.filter(Dormitory.status == status)
    if dorm_type:
        query = query.filter(Dormitory.dorm_type == dorm_type)
    
    pagination = query.order_by(Dormitory.building, Dormitory.floor, Dormitory.room_number).paginate(
        page=page, per_page=per_page, error_out=False
    )
    dormitories = pagination.items
    
    buildings = db.session.query(Dormitory.building).distinct().all()
    buildings = [b[0] for b in buildings]
    
    floors = db.session.query(Dormitory.floor).distinct().all()
    floors = [f[0] for f in floors]
    
    return render_template('dormitory/list.html',
                          dormitories=dormitories,
                          pagination=pagination,
                          buildings=buildings,
                          floors=floors,
                          dorm_types=Config.DORMITORY_TYPES,
                          request_args=request.args)

@dormitory.route('/<int:dorm_id>')
@login_required
def detail(dorm_id):
    dormitory = Dormitory.query.get_or_404(dorm_id)
    assignments = DormitoryAssignment.query.filter_by(
        dormitory_id=dorm_id, status='active'
    ).all()
    
    available_beds = get_available_beds(dormitory)
    
    students = []
    for assignment in assignments:
        student = {
            'profile': assignment.student,
            'assignment': assignment
        }
        students.append(student)
    
    return render_template('dormitory/detail.html',
                          dormitory=dormitory,
                          students=students,
                          available_beds=available_beds,
                          dorm_types=Config.DORMITORY_TYPES)

@dormitory.route('/add', methods=['GET', 'POST'])
@login_required
def add():
    if not current_user.is_dorm_manager():
        flash('您没有权限执行此操作', 'danger')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        building = request.form.get('building')
        floor = request.form.get('floor', type=int)
        room_number = request.form.get('room_number')
        dorm_type = request.form.get('dorm_type')
        
        if not all([building, floor, room_number, dorm_type]):
            flash('请填写所有必填项', 'danger')
            return redirect(url_for('dormitory.add'))
        
        existing = Dormitory.query.filter_by(
            building=building, floor=floor, room_number=room_number
        ).first()
        
        if existing:
            flash('该宿舍已存在', 'danger')
            return redirect(url_for('dormitory.add'))
        
        dorm_config = Config.DORMITORY_TYPES.get(dorm_type, {})
        capacity = dorm_config.get('capacity', 4)
        
        dorm = Dormitory(
            building=building,
            floor=floor,
            room_number=room_number,
            dorm_type=dorm_type,
            capacity=capacity,
            current_occupants=0,
            status='available'
        )
        db.session.add(dorm)
        db.session.commit()
        
        flash('宿舍添加成功', 'success')
        return redirect(url_for('dormitory.detail', dorm_id=dorm.id))
    
    return render_template('dormitory/add.html', dorm_types=Config.DORMITORY_TYPES)

@dormitory.route('/assign', methods=['GET', 'POST'])
@login_required
def assign():
    if not current_user.is_dorm_manager():
        flash('您没有权限执行此操作', 'danger')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        student_id = request.form.get('student_id')
        dorm_id = request.form.get('dorm_id')
        bed_number = request.form.get('bed_number', type=int)
        
        student = StudentProfile.query.filter_by(student_id=student_id).first()
        if not student:
            flash('未找到该学生', 'danger')
            return redirect(url_for('dormitory.assign'))
        
        existing_assignment = DormitoryAssignment.query.filter_by(
            student_profile_id=student.id, status='active'
        ).first()
        if existing_assignment:
            flash('该学生已分配宿舍', 'danger')
            return redirect(url_for('dormitory.assign'))
        
        dorm = Dormitory.query.get(dorm_id)
        if not dorm or not dorm.is_available():
            flash('所选宿舍不可用', 'danger')
            return redirect(url_for('dormitory.assign'))
        
        eligible, message = check_student_eligibility_for_checkin(student)
        if not eligible:
            flash(message, 'danger')
            return redirect(url_for('dormitory.assign'))
        
        if bed_number is not None:
            if check_bed_conflict(dorm.id, bed_number):
                flash(f'床位 {bed_number} 已被占用，请选择其他床位', 'danger')
                return redirect(url_for('dormitory.assign'))
            
            if bed_number < 1 or bed_number > dorm.capacity:
                flash(f'床位号必须在 1 到 {dorm.capacity} 之间', 'danger')
                return redirect(url_for('dormitory.assign'))
        
        dorm_config = Config.DORMITORY_TYPES.get(dorm.dorm_type, {})
        dorm_fee = dorm_config.get('fee', 0)
        
        if student.account:
            if dorm_fee > 0:
                if student.account.available_balance < dorm_fee:
                    flash(f'学生账户余额不足，住宿费需要 {dorm_fee} 元，当前可用余额：{student.account.available_balance:.2f} 元', 'danger')
                    return redirect(url_for('dormitory.assign'))
                
                if not student.account.freeze_amount(dorm_fee):
                    flash('冻结住宿费失败，请稍后重试', 'danger')
                    return redirect(url_for('dormitory.assign'))
                
                fee_record = DormFeeRecord(
                    student_profile_id=student.id,
                    dormitory_id=dorm.id,
                    fee_amount=dorm_fee,
                    billing_period=f'{datetime.now().year}-{datetime.now().month}',
                    status='frozen'
                )
                db.session.add(fee_record)
        
        assignment = DormitoryAssignment(
            student_profile_id=student.id,
            dormitory_id=dorm.id,
            bed_number=bed_number,
            status='active'
        )
        db.session.add(assignment)
        
        dorm.current_occupants += 1
        if dorm.current_occupants >= dorm.capacity:
            dorm.status = 'occupied'
        
        user = User.query.get(student.user_id)
        if user:
            bed_info = f"，床位号：{bed_number}" if bed_number else ""
            send_notification_to_user(
                user.id,
                '宿舍分配成功',
                f'您已成功分配宿舍：{dorm.building} {dorm.floor}层 {dorm.room_number}{bed_info}。'
                f'住宿费 {dorm_fee} 元已冻结，请确保账户余额充足。'
            )
        
        db.session.commit()
        
        flash('宿舍分配成功', 'success')
        return redirect(url_for('dormitory.detail', dorm_id=dorm.id))
    
    available_dorms = Dormitory.query.filter(
        Dormitory.current_occupants < Dormitory.capacity,
        Dormitory.status == 'available'
    ).all()
    
    unassigned_students = StudentProfile.query.outerjoin(
        DormitoryAssignment, 
        StudentProfile.id == DormitoryAssignment.student_profile_id
    ).filter(
        (DormitoryAssignment.id == None) | (DormitoryAssignment.status != 'active')
    ).all()
    
    return render_template('dormitory/assign.html',
                          available_dorms=available_dorms,
                          unassigned_students=unassigned_students)

@dormitory.route('/room-change/request', methods=['GET', 'POST'])
@login_required
def room_change_request():
    if current_user.role != 'student' or not current_user.student_profile:
        flash('只有学生可以申请调宿', 'danger')
        return redirect(url_for('main.index'))
    
    student = current_user.student_profile
    current_assignment = DormitoryAssignment.query.filter_by(
        student_profile_id=student.id, status='active'
    ).first()
    
    if not current_assignment:
        flash('您还没有分配宿舍', 'danger')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        target_dorm_id = request.form.get('target_dorm_id')
        reason = request.form.get('reason')
        
        if not reason:
            flash('请填写调宿原因', 'danger')
            return redirect(url_for('dormitory.room_change_request'))
        
        pending_request = RoomChangeRequest.query.filter_by(
            student_profile_id=student.id, status='pending'
        ).first()
        if pending_request:
            flash('您已有待处理的调宿申请', 'danger')
            return redirect(url_for('dormitory.room_change_request'))
        
        target_dorm = None
        if target_dorm_id:
            target_dorm = Dormitory.query.get(target_dorm_id)
            if not target_dorm or not target_dorm.is_available():
                flash('目标宿舍不可用', 'danger')
                return redirect(url_for('dormitory.room_change_request'))
        
        request_obj = RoomChangeRequest(
            student_profile_id=student.id,
            current_dormitory_id=current_assignment.dormitory_id,
            target_dormitory_id=target_dorm_id if target_dorm_id else None,
            reason=reason,
            status='pending'
        )
        db.session.add(request_obj)
        db.session.flush()
        
        current_dorm = current_assignment.dormitory
        target_info = f"，目标宿舍：{target_dorm.building} {target_dorm.floor}层 {target_dorm.room_number}" if target_dorm else ""
        
        send_notification_to_user(
            current_user.id,
            '调宿申请已提交',
            f'您的调宿申请已提交，当前宿舍：{current_dorm.building} {current_dorm.floor}层 {current_dorm.room_number}{target_info}。'
            f'申请原因：{reason}。请等待审核。'
        )
        
        create_todo_for_manager(
            title=f'新调宿申请待审核 - {student.name}',
            description=f'学生 {student.name}（学号：{student.student_id}）申请调宿。'
                       f'当前宿舍：{current_dorm.building} {current_dorm.floor}层 {current_dorm.room_number}。'
                       f'申请原因：{reason}',
            related_id=request_obj.id,
            todo_type='room_change'
        )
        
        db.session.commit()
        
        flash('调宿申请已提交，请等待审核', 'success')
        return redirect(url_for('dormitory.my_assignments'))
    
    available_dorms = Dormitory.query.filter(
        Dormitory.current_occupants < Dormitory.capacity,
        Dormitory.status == 'available',
        Dormitory.id != current_assignment.dormitory_id
    ).all()
    
    return render_template('dormitory/room_change_request.html',
                          current_dorm=current_assignment.dormitory,
                          available_dorms=available_dorms)

@dormitory.route('/room-change/list')
@login_required
def room_change_list():
    if not current_user.is_dorm_manager():
        flash('您没有权限查看此页面', 'danger')
        return redirect(url_for('main.index'))
    
    status = request.args.get('status', 'pending')
    page = request.args.get('page', 1, type=int)
    
    query = RoomChangeRequest.query
    if status:
        query = query.filter(RoomChangeRequest.status == status)
    
    pagination = query.order_by(RoomChangeRequest.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    requests = pagination.items
    
    return render_template('dormitory/room_change_list.html',
                          requests=requests,
                          pagination=pagination,
                          current_status=status)

@dormitory.route('/room-change/<int:request_id>/review', methods=['POST'])
@login_required
def review_room_change(request_id):
    if not current_user.is_dorm_manager():
        flash('您没有权限执行此操作', 'danger')
        return redirect(url_for('main.index'))
    
    change_request = RoomChangeRequest.query.get_or_404(request_id)
    
    if change_request.status != 'pending':
        flash('该申请已处理', 'danger')
        return redirect(url_for('dormitory.room_change_list'))
    
    action = request.form.get('action')
    admin_comment = request.form.get('admin_comment', '')
    target_dorm_id = request.form.get('target_dorm_id', type=int)
    
    if action == 'approve':
        student = change_request.student
        current_assignment = DormitoryAssignment.query.filter_by(
            student_profile_id=student.id, status='active'
        ).first()
        
        if target_dorm_id:
            change_request.target_dormitory_id = target_dorm_id
        
        if not change_request.target_dormitory_id:
            flash('请先指定目标宿舍', 'danger')
            return redirect(url_for('dormitory.room_change_list'))
        
        target_dorm = Dormitory.query.get(change_request.target_dormitory_id)
        if not target_dorm or not target_dorm.is_available():
            flash('目标宿舍不可用', 'danger')
            return redirect(url_for('dormitory.room_change_list'))
        
        if current_assignment:
            current_assignment.status = 'inactive'
            current_assignment.actual_check_out_date = datetime.utcnow()
            
            old_dorm = current_assignment.dormitory
            old_dorm.current_occupants -= 1
            if old_dorm.current_occupants < old_dorm.capacity:
                old_dorm.status = 'available'
        
        new_assignment = DormitoryAssignment(
            student_profile_id=student.id,
            dormitory_id=target_dorm.id,
            status='active'
        )
        db.session.add(new_assignment)
        
        target_dorm.current_occupants += 1
        if target_dorm.current_occupants >= target_dorm.capacity:
            target_dorm.status = 'occupied'
        
        change_request.status = 'approved'
        
        user = User.query.get(student.user_id)
        if user:
            old_dorm = current_assignment.dormitory if current_assignment else None
            send_notification_to_user(
                user.id,
                '调宿申请已通过',
                f'您的调宿申请已通过审核。'
                f'原宿舍：{old_dorm.building} {old_dorm.floor}层 {old_dorm.room_number} -> '
                f'新宿舍：{target_dorm.building} {target_dorm.floor}层 {target_dorm.room_number}。'
                f'管理员备注：{admin_comment if admin_comment else "无"}'
            )
        
    elif action == 'reject':
        change_request.status = 'rejected'
        
        student = change_request.student
        user = User.query.get(student.user_id)
        if user:
            send_notification_to_user(
                user.id,
                '调宿申请被拒绝',
                f'您的调宿申请审核未通过。管理员备注：{admin_comment if admin_comment else "无"}'
            )
    
    change_request.admin_comment = admin_comment
    change_request.reviewed_at = datetime.utcnow()
    change_request.reviewed_by = current_user.id
    
    db.session.commit()
    
    flash(f'调宿申请已{"批准" if action == "approve" else "拒绝"}', 'success')
    return redirect(url_for('dormitory.room_change_list'))

@dormitory.route('/check-out/request', methods=['GET', 'POST'])
@login_required
def check_out_request():
    if current_user.role != 'student' or not current_user.student_profile:
        flash('只有学生可以申请退宿', 'danger')
        return redirect(url_for('main.index'))
    
    student = current_user.student_profile
    current_assignment = DormitoryAssignment.query.filter_by(
        student_profile_id=student.id, status='active'
    ).first()
    
    if not current_assignment:
        flash('您还没有分配宿舍', 'danger')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        reason = request.form.get('reason', '')
        
        pending_checkout = CheckOutRecord.query.filter_by(
            student_profile_id=student.id, status='pending'
        ).first()
        if pending_checkout:
            flash('您已有待处理的退宿申请', 'danger')
            return redirect(url_for('dormitory.my_assignments'))
        
        checkout = CheckOutRecord(
            student_profile_id=student.id,
            dormitory_id=current_assignment.dormitory_id,
            reason=reason,
            status='pending'
        )
        db.session.add(checkout)
        db.session.flush()
        
        dorm = current_assignment.dormitory
        
        send_notification_to_user(
            current_user.id,
            '退宿申请已提交',
            f'您的退宿申请已提交，宿舍：{dorm.building} {dorm.floor}层 {dorm.room_number}。'
            f'退宿原因：{reason if reason else "未填写"}。请等待审核。'
        )
        
        create_todo_for_manager(
            title=f'新退宿申请待审核 - {student.name}',
            description=f'学生 {student.name}（学号：{student.student_id}）申请退宿。'
                       f'宿舍：{dorm.building} {dorm.floor}层 {dorm.room_number}。'
                       f'退宿原因：{reason if reason else "未填写"}',
            related_id=checkout.id,
            todo_type='check_out'
        )
        
        db.session.commit()
        
        flash('退宿申请已提交，请等待审核', 'success')
        return redirect(url_for('dormitory.my_assignments'))
    
    return render_template('dormitory/check_out_request.html',
                          current_dorm=current_assignment.dormitory)

@dormitory.route('/check-out/list')
@login_required
def check_out_list():
    if not current_user.is_dorm_manager():
        flash('您没有权限查看此页面', 'danger')
        return redirect(url_for('main.index'))
    
    status = request.args.get('status', 'pending')
    page = request.args.get('page', 1, type=int)
    
    query = CheckOutRecord.query
    if status:
        query = query.filter(CheckOutRecord.status == status)
    
    pagination = query.order_by(CheckOutRecord.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    records = pagination.items
    
    return render_template('dormitory/check_out_list.html',
                          records=records,
                          pagination=pagination,
                          current_status=status)

@dormitory.route('/check-out/<int:record_id>/process', methods=['POST'])
@login_required
def process_check_out(record_id):
    if not current_user.is_dorm_manager():
        flash('您没有权限执行此操作', 'danger')
        return redirect(url_for('main.index'))
    
    checkout = CheckOutRecord.query.get_or_404(record_id)
    
    if checkout.status != 'pending':
        flash('该退宿申请已处理', 'danger')
        return redirect(url_for('dormitory.check_out_list'))
    
    action = request.form.get('action')
    inspection_result = request.form.get('inspection_result', '')
    
    if action == 'approve':
        student = checkout.student
        assignment = DormitoryAssignment.query.filter_by(
            student_profile_id=student.id, status='active'
        ).first()
        
        dorm = None
        if assignment:
            assignment.status = 'inactive'
            assignment.actual_check_out_date = datetime.utcnow()
            
            dorm = assignment.dormitory
            dorm.current_occupants -= 1
            if dorm.current_occupants < dorm.capacity:
                dorm.status = 'available'
        
        checkout.status = 'completed'
        checkout.inspection_result = inspection_result
        checkout.processed_by = current_user.id
        
        user = User.query.get(student.user_id)
        if user and dorm:
            send_notification_to_user(
                user.id,
                '退宿申请已通过',
                f'您的退宿申请已通过审核。'
                f'原宿舍：{dorm.building} {dorm.floor}层 {dorm.room_number}。'
                f'检查结果：{inspection_result if inspection_result else "无"}。'
                f'退宿手续已完成。'
            )
        
    elif action == 'reject':
        checkout.status = 'rejected'
        checkout.inspection_result = inspection_result
        checkout.processed_by = current_user.id
        
        student = checkout.student
        user = User.query.get(student.user_id)
        if user:
            send_notification_to_user(
                user.id,
                '退宿申请被拒绝',
                f'您的退宿申请审核未通过。'
                f'检查结果：{inspection_result if inspection_result else "无"}。'
            )
    
    db.session.commit()
    
    flash(f'退宿申请已{"批准" if action == "approve" else "拒绝"}', 'success')
    return redirect(url_for('dormitory.check_out_list'))

@dormitory.route('/my-assignments')
@login_required
def my_assignments():
    if current_user.role != 'student' or not current_user.student_profile:
        flash('只有学生可以查看此页面', 'danger')
        return redirect(url_for('main.index'))
    
    student = current_user.student_profile
    
    active_assignment = DormitoryAssignment.query.filter_by(
        student_profile_id=student.id, status='active'
    ).first()
    
    history_assignments = DormitoryAssignment.query.filter_by(
        student_profile_id=student.id, status='inactive'
    ).order_by(DormitoryAssignment.check_in_date.desc()).all()
    
    pending_room_change = RoomChangeRequest.query.filter_by(
        student_profile_id=student.id, status='pending'
    ).first()
    
    pending_checkout = CheckOutRecord.query.filter_by(
        student_profile_id=student.id, status='pending'
    ).first()
    
    return render_template('dormitory/my_assignments.html',
                          active_assignment=active_assignment,
                          history_assignments=history_assignments,
                          pending_room_change=pending_room_change,
                          pending_checkout=pending_checkout)

@dormitory.route('/api/available-beds/<int:dorm_id>')
@login_required
def api_available_beds(dorm_id):
    if not current_user.is_dorm_manager():
        return jsonify({'success': False, 'message': '无权限'}), 403
    
    dorm = Dormitory.query.get_or_404(dorm_id)
    available_beds = get_available_beds(dorm)
    
    return jsonify({
        'success': True,
        'available_beds': available_beds,
        'capacity': dorm.capacity,
        'current_occupants': dorm.current_occupants
    })

@dormitory.route('/api/check-student-eligibility/<student_id>')
@login_required
def api_check_eligibility(student_id):
    if not current_user.is_dorm_manager():
        return jsonify({'success': False, 'message': '无权限'}), 403
    
    student = StudentProfile.query.filter_by(student_id=student_id).first()
    if not student:
        return jsonify({'success': False, 'message': '未找到该学生'}), 404
    
    eligible, message = check_student_eligibility_for_checkin(student)
    
    account_info = None
    if student.account:
        account_info = {
            'balance': student.account.balance,
            'frozen_amount': student.account.frozen_amount,
            'available_balance': student.account.available_balance,
            'is_in_arrears': student.account.is_in_arrears()
        }
    
    return jsonify({
        'success': True,
        'eligible': eligible,
        'message': message,
        'account': account_info
    })
