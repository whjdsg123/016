from flask import render_template, redirect, url_for, flash, request, jsonify, session
from flask_login import login_required, current_user
from datetime import datetime, timedelta
import uuid
from app.facility import facility
from app.models import (
    Facility, FacilityReservation, FacilityUsageRecord,
    DormitoryAssignment, Dormitory, Notification, Todo,
    StudentAccount, StudentProfile
)
from app import db
from config import Config

def generate_qr_code_data(facility_id):
    return f'facility_{facility_id}_{uuid.uuid4().hex[:8]}'

def check_time_conflict(facility_id, start_time, end_time, exclude_reservation_id=None):
    query = FacilityReservation.query.filter(
        FacilityReservation.facility_id == facility_id,
        FacilityReservation.status.in_(['reserved', 'in_use'])
    )
    
    if exclude_reservation_id:
        query = query.filter(FacilityReservation.id != exclude_reservation_id)
    
    reservations = query.all()
    
    for reservation in reservations:
        if not (end_time <= reservation.start_time or start_time >= reservation.end_time):
            return True, reservation
    
    return False, None

@facility.route('/list')
@login_required
def list():
    building = request.args.get('building', '')
    floor = request.args.get('floor', '')
    facility_type = request.args.get('type', '')
    
    query = Facility.query
    
    if building:
        query = query.filter(Facility.building == building)
    if floor:
        query = query.filter(Facility.floor == int(floor))
    if facility_type:
        query = query.filter(Facility.facility_type == facility_type)
    
    facilities = query.order_by(Facility.building, Facility.floor, Facility.name).all()
    
    buildings = db.session.query(Facility.building).distinct().all()
    buildings = [b[0] for b in buildings]
    
    floors = db.session.query(Facility.floor).distinct().all()
    floors = [f[0] for f in floors]
    
    facilities_by_floor = {}
    for f in facilities:
        key = (f.building, f.floor)
        if key not in facilities_by_floor:
            facilities_by_floor[key] = []
        facilities_by_floor[key].append(f)
    
    return render_template('facility/list.html',
                          facilities_by_floor=facilities_by_floor,
                          buildings=buildings,
                          floors=floors,
                          facility_types=Config.FACILITY_TYPES,
                          request_args=request.args)

@facility.route('/<int:facility_id>')
@login_required
def detail(facility_id):
    facility = Facility.query.get_or_404(facility_id)
    
    now = datetime.now()
    today_start = datetime(now.year, now.month, now.day)
    today_end = today_start + timedelta(days=1)
    
    today_reservations = FacilityReservation.query.filter(
        FacilityReservation.facility_id == facility_id,
        FacilityReservation.start_time >= today_start,
        FacilityReservation.start_time < today_end,
        FacilityReservation.status.in_(['reserved', 'in_use'])
    ).order_by(FacilityReservation.start_time).all()
    
    time_slots = []
    current_time = today_start
    while current_time < today_end:
        slot_end = current_time + timedelta(hours=1)
        is_reserved = False
        for res in today_reservations:
            if not (slot_end <= res.start_time or current_time >= res.end_time):
                is_reserved = True
                break
        is_past = current_time < now
        
        time_slots.append({
            'start': current_time,
            'end': slot_end,
            'is_reserved': is_reserved,
            'is_past': is_past
        })
        current_time = slot_end
    
    return render_template('facility/detail.html',
                          facility=facility,
                          time_slots=time_slots,
                          today_reservations=today_reservations)

@facility.route('/<int:facility_id>/reserve', methods=['GET', 'POST'])
@login_required
def reserve(facility_id):
    if current_user.role != 'student' or not current_user.student_profile:
        flash('只有学生可以预约设施', 'danger')
        return redirect(url_for('main.index'))
    
    facility = Facility.query.get_or_404(facility_id)
    
    if facility.status != 'available':
        flash('该设施当前不可用', 'danger')
        return redirect(url_for('facility.detail', facility_id=facility_id))
    
    student = current_user.student_profile
    assignment = DormitoryAssignment.query.filter_by(
        student_profile_id=student.id, status='active'
    ).first()
    
    if assignment:
        if assignment.dormitory.building != facility.building:
            flash('您只能预约本楼栋的设施', 'danger')
            return redirect(url_for('facility.list'))
    
    if request.method == 'POST':
        start_time_str = request.form.get('start_time')
        end_time_str = request.form.get('end_time')
        
        try:
            start_time = datetime.strptime(start_time_str, '%Y-%m-%d %H:%M')
            end_time = datetime.strptime(end_time_str, '%Y-%m-%d %H:%M')
        except:
            flash('请输入有效的时间格式', 'danger')
            return redirect(url_for('facility.reserve', facility_id=facility_id))
        
        now = datetime.now()
        if start_time < now:
            flash('预约时间不能早于当前时间', 'danger')
            return redirect(url_for('facility.reserve', facility_id=facility_id))
        
        if end_time <= start_time:
            flash('结束时间必须晚于开始时间', 'danger')
            return redirect(url_for('facility.reserve', facility_id=facility_id))
        
        max_duration = timedelta(hours=3)
        if end_time - start_time > max_duration:
            flash('单次预约时长不能超过3小时', 'danger')
            return redirect(url_for('facility.reserve', facility_id=facility_id))
        
        has_conflict, conflict_res = check_time_conflict(facility_id, start_time, end_time)
        if has_conflict:
            flash(f'该时间段已被预约（{conflict_res.start_time.strftime("%H:%M")} - {conflict_res.end_time.strftime("%H:%M")}）', 'danger')
            return redirect(url_for('facility.reserve', facility_id=facility_id))
        
        pending_reservations = FacilityReservation.query.filter(
            FacilityReservation.student_profile_id == student.id,
            FacilityReservation.facility_id == facility_id,
            FacilityReservation.status.in_(['reserved', 'in_use'])
        ).count()
        
        if pending_reservations >= 2:
            flash('您对该设施的预约数量已达上限（2个）', 'danger')
            return redirect(url_for('facility.reserve', facility_id=facility_id))
        
        total_hours = (end_time - start_time).total_seconds() / 3600
        total_cost = total_hours * facility.price_per_hour
        
        if total_cost > 0:
            account = StudentAccount.query.filter_by(
                student_profile_id=student.id
            ).first()
            
            if not account or account.available_balance < total_cost:
                flash(f'账户余额不足，需要 {total_cost:.2f} 元', 'danger')
                return redirect(url_for('facility.reserve', facility_id=facility_id))
            
            if not account.freeze_amount(total_cost):
                flash('冻结金额失败，请稍后重试', 'danger')
                return redirect(url_for('facility.reserve', facility_id=facility_id))
        
        reservation = FacilityReservation(
            student_profile_id=student.id,
            facility_id=facility_id,
            start_time=start_time,
            end_time=end_time,
            total_hours=total_hours,
            total_cost=total_cost,
            status='reserved'
        )
        db.session.add(reservation)
        db.session.commit()
        
        flash(f'预约成功！预约时间：{start_time.strftime("%Y-%m-%d %H:%M")} - {end_time.strftime("%H:%M")}', 'success')
        return redirect(url_for('facility.my_reservations'))
    
    now = datetime.now()
    min_start_time = (now + timedelta(minutes=30)).strftime('%Y-%m-%dT%H:%M')
    
    return render_template('facility/reserve.html',
                          facility=facility,
                          min_start_time=min_start_time)

@facility.route('/my-reservations')
@login_required
def my_reservations():
    if current_user.role != 'student' or not current_user.student_profile:
        flash('只有学生可以查看此页面', 'danger')
        return redirect(url_for('main.index'))
    
    student = current_user.student_profile
    
    status = request.args.get('status', '')
    page = request.args.get('page', 1, type=int)
    
    query = FacilityReservation.query.filter_by(
        student_profile_id=student.id
    )
    
    if status:
        query = query.filter(FacilityReservation.status == status)
    
    pagination = query.order_by(FacilityReservation.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    reservations = pagination.items
    
    return render_template('facility/my_reservations.html',
                          reservations=reservations,
                          pagination=pagination,
                          current_status=status)

@facility.route('/reservations/<int:reservation_id>/cancel', methods=['POST'])
@login_required
def cancel_reservation(reservation_id):
    if current_user.role != 'student' or not current_user.student_profile:
        return jsonify({'success': False, 'message': '只有学生可以取消预约'}), 403
    
    reservation = FacilityReservation.query.get_or_404(reservation_id)
    
    if reservation.student_profile_id != current_user.student_profile.id:
        return jsonify({'success': False, 'message': '您不能取消他人的预约'}), 403
    
    if reservation.status not in ['reserved']:
        return jsonify({'success': False, 'message': '该预约无法取消'}), 400
    
    now = datetime.now()
    if (reservation.start_time - now) < timedelta(hours=1):
        return jsonify({'success': False, 'message': '预约开始前1小时内无法取消'}), 400
    
    if reservation.total_cost > 0:
        account = StudentAccount.query.filter_by(
            student_profile_id=current_user.student_profile.id
        ).first()
        if account:
            account.unfreeze_amount(reservation.total_cost)
    
    reservation.status = 'cancelled'
    db.session.commit()
    
    return jsonify({'success': True, 'message': '预约已取消'})

@facility.route('/admin/list')
@login_required
def admin_list():
    if not current_user.is_dorm_manager():
        flash('您没有权限查看此页面', 'danger')
        return redirect(url_for('main.index'))
    
    page = request.args.get('page', 1, type=int)
    pagination = Facility.query.order_by(
        Facility.building, Facility.floor, Facility.name
    ).paginate(page=page, per_page=20, error_out=False)
    facilities = pagination.items
    
    return render_template('facility/admin_list.html',
                          facilities=facilities,
                          pagination=pagination,
                          facility_types=Config.FACILITY_TYPES)

@facility.route('/admin/add', methods=['GET', 'POST'])
@login_required
def admin_add():
    if not current_user.is_admin():
        flash('您没有权限执行此操作', 'danger')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        name = request.form.get('name')
        facility_type = request.form.get('facility_type')
        building = request.form.get('building')
        floor = request.form.get('floor', type=int)
        location = request.form.get('location', '')
        
        if not all([name, facility_type, building, floor]):
            flash('请填写所有必填项', 'danger')
            return redirect(url_for('facility.admin_add'))
        
        facility_config = Config.FACILITY_TYPES.get(facility_type, {})
        price_per_hour = request.form.get('price_per_hour', type=float) or facility_config.get('price_per_hour', 0)
        
        facility = Facility(
            name=name,
            facility_type=facility_type,
            building=building,
            floor=floor,
            location=location,
            price_per_hour=price_per_hour,
            status='available'
        )
        facility.qr_code = generate_qr_code_data(facility.id)
        
        db.session.add(facility)
        db.session.commit()
        
        facility.qr_code = generate_qr_code_data(facility.id)
        db.session.commit()
        
        flash('设施添加成功', 'success')
        return redirect(url_for('facility.admin_list'))
    
    return render_template('facility/admin_add.html',
                          facility_types=Config.FACILITY_TYPES)

@facility.route('/admin/reservations')
@login_required
def admin_reservations():
    if not current_user.is_dorm_manager():
        flash('您没有权限查看此页面', 'danger')
        return redirect(url_for('main.index'))
    
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', '')
    
    query = FacilityReservation.query
    if status:
        query = query.filter(FacilityReservation.status == status)
    
    pagination = query.order_by(
        FacilityReservation.created_at.desc()
    ).paginate(page=page, per_page=20, error_out=False)
    reservations = pagination.items
    
    return render_template('facility/admin_reservations.html',
                          reservations=reservations,
                          pagination=pagination,
                          current_status=status)

@facility.route('/api/scan-qr', methods=['POST'])
@login_required
def scan_qr():
    if current_user.role != 'student' or not current_user.student_profile:
        return jsonify({'success': False, 'message': '只有学生可以使用此功能'}), 403
    
    qr_code = request.json.get('qr_code', '')
    if not qr_code:
        return jsonify({'success': False, 'message': '请提供二维码数据'}), 400
    
    facility = Facility.query.filter_by(qr_code=qr_code).first()
    if not facility:
        return jsonify({'success': False, 'message': '未找到该设施'}), 404
    
    student = current_user.student_profile
    now = datetime.now()
    
    reservation = FacilityReservation.query.filter(
        FacilityReservation.student_profile_id == student.id,
        FacilityReservation.facility_id == facility.id,
        FacilityReservation.status == 'reserved',
        FacilityReservation.start_time <= now,
        FacilityReservation.end_time > now
    ).first()
    
    if not reservation:
        return jsonify({'success': False, 'message': '当前时间没有有效的预约'}), 400
    
    if reservation.qr_verified:
        return jsonify({'success': False, 'message': '该预约已扫码启动'}), 400
    
    reservation.qr_verified = True
    reservation.status = 'in_use'
    
    usage_record = FacilityUsageRecord(
        facility_id=facility.id,
        student_profile_id=student.id,
        reservation_id=reservation.id,
        start_time=now,
        status='active'
    )
    db.session.add(usage_record)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '设施已启动',
        'facility': {
            'id': facility.id,
            'name': facility.name,
            'type': facility.facility_type
        },
        'reservation': {
            'id': reservation.id,
            'start_time': reservation.start_time.isoformat(),
            'end_time': reservation.end_time.isoformat()
        }
    })

@facility.route('/api/stop-usage', methods=['POST'])
@login_required
def stop_usage():
    if current_user.role != 'student' or not current_user.student_profile:
        return jsonify({'success': False, 'message': '只有学生可以使用此功能'}), 403
    
    usage_id = request.json.get('usage_id')
    if not usage_id:
        return jsonify({'success': False, 'message': '请提供使用记录ID'}), 400
    
    usage_record = FacilityUsageRecord.query.get(usage_id)
    if not usage_record:
        return jsonify({'success': False, 'message': '未找到该使用记录'}), 404
    
    if usage_record.student_profile_id != current_user.student_profile.id:
        return jsonify({'success': False, 'message': '您不能停止他人的使用'}), 403
    
    if usage_record.status != 'active':
        return jsonify({'success': False, 'message': '该使用记录已结束'}), 400
    
    now = datetime.now()
    duration = (now - usage_record.start_time).total_seconds() / 60
    actual_cost = 0
    
    if usage_record.reservation_id:
        reservation = FacilityReservation.query.get(usage_record.reservation_id)
        if reservation and reservation.total_cost > 0:
            account = StudentAccount.query.filter_by(
                student_profile_id=current_user.student_profile.id
            ).first()
            if account:
                account.deduct_fee(reservation.total_cost, 
                                   f'设施使用费 - {reservation.facility.name}',
                                   from_frozen=True)
            actual_cost = reservation.total_cost
        
        if reservation:
            reservation.status = 'completed'
    
    usage_record.end_time = now
    usage_record.duration_minutes = int(duration)
    usage_record.actual_cost = actual_cost
    usage_record.status = 'completed'
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '使用已结束',
        'duration_minutes': int(duration),
        'actual_cost': actual_cost
    })

@facility.route('/scan-qr')
@login_required
def scan_qr_page():
    if current_user.role != 'student' or not current_user.student_profile:
        flash('只有学生可以使用此功能', 'danger')
        return redirect(url_for('main.index'))
    
    student = current_user.student_profile
    
    active_reservations = FacilityReservation.query.filter(
        FacilityReservation.student_profile_id == student.id,
        FacilityReservation.status.in_(['reserved', 'in_use']),
        FacilityReservation.end_time > datetime.now()
    ).order_by(FacilityReservation.start_time).all()
    
    active_usage = FacilityUsageRecord.query.filter(
        FacilityUsageRecord.student_profile_id == student.id,
        FacilityUsageRecord.status == 'active'
    ).first()
    
    return render_template('facility/scan_qr.html',
                          active_reservations=active_reservations,
                          active_usage=active_usage)

@facility.route('/api/manual-start', methods=['POST'])
@login_required
def manual_start():
    if current_user.role != 'student' or not current_user.student_profile:
        return jsonify({'success': False, 'message': '只有学生可以使用此功能'}), 403
    
    reservation_id = request.json.get('reservation_id')
    if not reservation_id:
        return jsonify({'success': False, 'message': '请选择预约'}), 400
    
    student = current_user.student_profile
    now = datetime.now()
    
    reservation = FacilityReservation.query.filter(
        FacilityReservation.id == reservation_id,
        FacilityReservation.student_profile_id == student.id,
        FacilityReservation.status == 'reserved'
    ).first()
    
    if not reservation:
        return jsonify({'success': False, 'message': '未找到该预约'}), 404
    
    if reservation.start_time > now:
        return jsonify({'success': False, 'message': '预约时间未到'}), 400
    
    if reservation.end_time <= now:
        return jsonify({'success': False, 'message': '预约已过期'}), 400
    
    active_usage = FacilityUsageRecord.query.filter(
        FacilityUsageRecord.student_profile_id == student.id,
        FacilityUsageRecord.status == 'active'
    ).first()
    
    if active_usage:
        return jsonify({'success': False, 'message': '您有正在使用的设施，请先结束使用'}), 400
    
    reservation.qr_verified = True
    reservation.status = 'in_use'
    
    usage_record = FacilityUsageRecord(
        facility_id=reservation.facility_id,
        student_profile_id=student.id,
        reservation_id=reservation.id,
        start_time=now,
        status='active'
    )
    db.session.add(usage_record)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '设施已启动',
        'usage_id': usage_record.id,
        'facility_name': reservation.facility.name
    })
