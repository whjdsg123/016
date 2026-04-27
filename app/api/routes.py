from flask import jsonify, request
from flask_login import login_required, current_user
from datetime import datetime, timedelta
from app.api import api
from app.models import (
    Dormitory, DormitoryAssignment, StudentProfile, StudentAccount,
    Facility, FacilityReservation, Notification, Todo,
    RoomChangeRequest, CheckOutRecord, CivilizationApplication
)
from app import db

@api.route('/dormitories')
@login_required
def get_dormitories():
    building = request.args.get('building', '')
    floor = request.args.get('floor', '')
    status = request.args.get('status', '')
    
    query = Dormitory.query
    if building:
        query = query.filter(Dormitory.building == building)
    if floor:
        query = query.filter(Dormitory.floor == int(floor))
    if status:
        query = query.filter(Dormitory.status == status)
    
    dormitories = query.all()
    
    result = []
    for dorm in dormitories:
        result.append({
            'id': dorm.id,
            'building': dorm.building,
            'floor': dorm.floor,
            'room_number': dorm.room_number,
            'dorm_type': dorm.dorm_type,
            'capacity': dorm.capacity,
            'current_occupants': dorm.current_occupants,
            'available_beds': dorm.capacity - dorm.current_occupants,
            'status': dorm.status
        })
    
    return jsonify({'success': True, 'dormitories': result})

@api.route('/dormitories/<int:dorm_id>')
@login_required
def get_dormitory(dorm_id):
    dorm = Dormitory.query.get_or_404(dorm_id)
    
    assignments = DormitoryAssignment.query.filter_by(
        dormitory_id=dorm_id, status='active'
    ).all()
    
    students = []
    for assignment in assignments:
        student = assignment.student
        students.append({
            'id': student.id,
            'student_id': student.student_id,
            'name': student.name,
            'gender': student.gender,
            'department': student.department,
            'bed_number': assignment.bed_number,
            'check_in_date': assignment.check_in_date.isoformat() if assignment.check_in_date else None
        })
    
    return jsonify({
        'success': True,
        'dormitory': {
            'id': dorm.id,
            'building': dorm.building,
            'floor': dorm.floor,
            'room_number': dorm.room_number,
            'dorm_type': dorm.dorm_type,
            'capacity': dorm.capacity,
            'current_occupants': dorm.current_occupants,
            'status': dorm.status
        },
        'students': students
    })

@api.route('/my-dormitory')
@login_required
def get_my_dormitory():
    if current_user.role != 'student' or not current_user.student_profile:
        return jsonify({'success': False, 'message': '只有学生可以查看'}), 403
    
    assignment = DormitoryAssignment.query.filter_by(
        student_profile_id=current_user.student_profile.id, status='active'
    ).first()
    
    if not assignment:
        return jsonify({'success': False, 'message': '您还没有分配宿舍'}), 404
    
    dorm = assignment.dormitory
    
    roommates = []
    other_assignments = DormitoryAssignment.query.filter_by(
        dormitory_id=dorm.id, status='active'
    ).all()
    
    for other in other_assignments:
        if other.student_profile_id != current_user.student_profile.id:
            student = other.student
            roommates.append({
                'id': student.id,
                'student_id': student.student_id,
                'name': student.name,
                'gender': student.gender,
                'bed_number': other.bed_number
            })
    
    return jsonify({
        'success': True,
        'dormitory': {
            'id': dorm.id,
            'building': dorm.building,
            'floor': dorm.floor,
            'room_number': dorm.room_number,
            'dorm_type': dorm.dorm_type
        },
        'assignment': {
            'bed_number': assignment.bed_number,
            'check_in_date': assignment.check_in_date.isoformat() if assignment.check_in_date else None
        },
        'roommates': roommates
    })

@api.route('/my-account')
@login_required
def get_my_account():
    if current_user.role != 'student' or not current_user.student_profile:
        return jsonify({'success': False, 'message': '只有学生可以查看'}), 403
    
    account = StudentAccount.query.filter_by(
        student_profile_id=current_user.student_profile.id
    ).first()
    
    if not account:
        return jsonify({'success': False, 'message': '账户不存在'}), 404
    
    recent_transactions = []
    transactions = account.transactions.order_by(
        account.transactions.property.entity.created_at.desc()
    ).limit(10).all()
    
    for trans in transactions:
        recent_transactions.append({
            'id': trans.id,
            'amount': trans.amount,
            'transaction_type': trans.transaction_type,
            'description': trans.description,
            'created_at': trans.created_at.isoformat()
        })
    
    return jsonify({
        'success': True,
        'account': {
            'balance': account.balance,
            'frozen_amount': account.frozen_amount,
            'available_balance': account.available_balance,
            'status': account.status,
            'is_in_arrears': account.is_in_arrears()
        },
        'recent_transactions': recent_transactions
    })

@api.route('/facilities')
@login_required
def get_facilities():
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
    
    facilities = query.order_by(Facility.building, Facility.floor).all()
    
    result = []
    for f in facilities:
        now = datetime.now()
        in_use = FacilityReservation.query.filter(
            FacilityReservation.facility_id == f.id,
            FacilityReservation.status == 'in_use'
        ).first() is not None
        
        result.append({
            'id': f.id,
            'name': f.name,
            'facility_type': f.facility_type,
            'building': f.building,
            'floor': f.floor,
            'location': f.location,
            'status': f.status,
            'price_per_hour': f.price_per_hour,
            'in_use': in_use
        })
    
    return jsonify({'success': True, 'facilities': result})

@api.route('/facilities/<int:facility_id>/availability')
@login_required
def get_facility_availability(facility_id):
    facility = Facility.query.get_or_404(facility_id)
    
    date_str = request.args.get('date', datetime.now().strftime('%Y-%m-%d'))
    try:
        selected_date = datetime.strptime(date_str, '%Y-%m-%d')
    except:
        selected_date = datetime.now()
    
    day_start = datetime(selected_date.year, selected_date.month, selected_date.day)
    day_end = day_start + timedelta(days=1)
    
    reservations = FacilityReservation.query.filter(
        FacilityReservation.facility_id == facility_id,
        FacilityReservation.start_time < day_end,
        FacilityReservation.end_time > day_start,
        FacilityReservation.status.in_(['reserved', 'in_use'])
    ).order_by(FacilityReservation.start_time).all()
    
    time_slots = []
    current_time = day_start
    now = datetime.now()
    
    while current_time < day_end:
        slot_end = current_time + timedelta(hours=1)
        is_reserved = False
        
        for res in reservations:
            if not (slot_end <= res.start_time or current_time >= res.end_time):
                is_reserved = True
                break
        
        is_past = current_time < now
        
        time_slots.append({
            'start': current_time.strftime('%H:%M'),
            'end': slot_end.strftime('%H:%M'),
            'is_reserved': is_reserved,
            'is_past': is_past,
            'is_available': not is_reserved and not is_past
        })
        current_time = slot_end
    
    return jsonify({
        'success': True,
        'facility': {
            'id': facility.id,
            'name': facility.name,
            'facility_type': facility.facility_type
        },
        'date': date_str,
        'time_slots': time_slots
    })

@api.route('/my-reservations')
@login_required
def get_my_reservations():
    if current_user.role != 'student' or not current_user.student_profile:
        return jsonify({'success': False, 'message': '只有学生可以查看'}), 403
    
    status = request.args.get('status', '')
    
    query = FacilityReservation.query.filter_by(
        student_profile_id=current_user.student_profile.id
    )
    
    if status:
        query = query.filter(FacilityReservation.status == status)
    
    reservations = query.order_by(FacilityReservation.created_at.desc()).all()
    
    result = []
    for res in reservations:
        facility = res.facility
        result.append({
            'id': res.id,
            'facility': {
                'id': facility.id,
                'name': facility.name,
                'type': facility.facility_type
            },
            'start_time': res.start_time.isoformat(),
            'end_time': res.end_time.isoformat(),
            'total_hours': res.total_hours,
            'total_cost': res.total_cost,
            'status': res.status,
            'qr_verified': res.qr_verified
        })
    
    return jsonify({'success': True, 'reservations': result})

@api.route('/notifications/unread')
@login_required
def get_unread_notifications():
    notifications = Notification.query.filter_by(
        user_id=current_user.id, is_read=False
    ).order_by(Notification.created_at.desc()).all()
    
    result = []
    for notif in notifications:
        result.append({
            'id': notif.id,
            'title': notif.title,
            'content': notif.content,
            'notification_type': notif.notification_type,
            'created_at': notif.created_at.isoformat()
        })
    
    return jsonify({
        'success': True,
        'notifications': result,
        'count': len(result)
    })

@api.route('/todos/pending')
@login_required
def get_pending_todos():
    todos = Todo.query.filter_by(
        user_id=current_user.id, status='pending'
    ).order_by(Todo.priority.desc(), Todo.created_at.desc()).all()
    
    result = []
    for todo in todos:
        result.append({
            'id': todo.id,
            'title': todo.title,
            'description': todo.description,
            'todo_type': todo.todo_type,
            'priority': todo.priority,
            'due_date': todo.due_date.isoformat() if todo.due_date else None,
            'created_at': todo.created_at.isoformat()
        })
    
    return jsonify({
        'success': True,
        'todos': result,
        'count': len(result)
    })

@api.route('/dashboard/stats')
@login_required
def get_dashboard_stats():
    stats = {}
    
    if current_user.is_dorm_manager():
        total_dorms = Dormitory.query.count()
        occupied_dorms = Dormitory.query.filter(
            Dormitory.current_occupants >= Dormitory.capacity
        ).count()
        available_dorms = total_dorms - occupied_dorms
        
        total_students = StudentProfile.query.count()
        assigned_students = DormitoryAssignment.query.filter_by(
            status='active'
        ).count()
        
        pending_room_changes = RoomChangeRequest.query.filter_by(
            status='pending'
        ).count()
        pending_checkouts = CheckOutRecord.query.filter_by(
            status='pending'
        ).count()
        pending_civilizations = CivilizationApplication.query.filter_by(
            status='pending'
        ).count()
        
        stats = {
            'total_dorms': total_dorms,
            'occupied_dorms': occupied_dorms,
            'available_dorms': available_dorms,
            'total_students': total_students,
            'assigned_students': assigned_students,
            'pending_room_changes': pending_room_changes,
            'pending_checkouts': pending_checkouts,
            'pending_civilizations': pending_civilizations
        }
    
    elif current_user.role == 'student' and current_user.student_profile:
        account = StudentAccount.query.filter_by(
            student_profile_id=current_user.student_profile.id
        ).first()
        
        assignment = DormitoryAssignment.query.filter_by(
            student_profile_id=current_user.student_profile.id, status='active'
        ).first()
        
        unread_notifs = Notification.query.filter_by(
            user_id=current_user.id, is_read=False
        ).count()
        
        pending_todos = Todo.query.filter_by(
            user_id=current_user.id, status='pending'
        ).count()
        
        active_reservations = FacilityReservation.query.filter_by(
            student_profile_id=current_user.student_profile.id,
            status='reserved'
        ).count()
        
        stats = {
            'has_dormitory': assignment is not None,
            'dormitory': {
                'building': assignment.dormitory.building if assignment else None,
                'room_number': assignment.dormitory.room_number if assignment else None
            } if assignment else None,
            'account': {
                'balance': account.balance if account else 0,
                'available_balance': account.available_balance if account else 0,
                'is_in_arrears': account.is_in_arrears() if account else False
            },
            'unread_notifications': unread_notifs,
            'pending_todos': pending_todos,
            'active_reservations': active_reservations
        }
    
    return jsonify({'success': True, 'stats': stats})
