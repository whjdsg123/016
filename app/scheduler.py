from datetime import datetime, timedelta
from flask_apscheduler import APScheduler
from app.models import (
    DormitoryAssignment, Dormitory, StudentAccount, DormFeeRecord,
    Notification, Todo, StudentProfile, User, UtilityUsage, FacilityReservation
)
from app import db
from config import Config

scheduler = APScheduler()

def generate_monthly_billing():
    from app import create_app
    app = create_app()
    
    with app.app_context():
        now = datetime.now()
        billing_period = f'{now.year}-{now.month:02d}'
        
        active_assignments = DormitoryAssignment.query.filter_by(
            status='active'
        ).all()
        
        count = 0
        for assignment in active_assignments:
            dormitory = assignment.dormitory
            student = assignment.student
            dorm_config = Config.DORMITORY_TYPES.get(dormitory.dorm_type, {})
            dorm_fee = dorm_config.get('fee', 0)
            
            if dorm_fee <= 0:
                continue
            
            existing = DormFeeRecord.query.filter_by(
                student_profile_id=student.id,
                billing_period=billing_period
            ).first()
            
            if not existing:
                fee_record = DormFeeRecord(
                    student_profile_id=student.id,
                    dormitory_id=dormitory.id,
                    fee_amount=dorm_fee,
                    billing_period=billing_period,
                    status='pending'
                )
                db.session.add(fee_record)
                
                account = StudentAccount.query.filter_by(
                    student_profile_id=student.id
                ).first()
                
                if account:
                    if account.available_balance >= dorm_fee:
                        account.freeze_amount(dorm_fee)
                        fee_record.status = 'frozen'
                    else:
                        user = User.query.get(student.user_id)
                        if user:
                            notification = Notification(
                                user_id=user.id,
                                title=f'{billing_period} 住宿费缴费提醒',
                                content=f'本期住宿费为 {dorm_fee} 元，您的账户余额不足。请及时充值以确保住宿正常。当前可用余额：{account.available_balance:.2f} 元',
                                notification_type='fee'
                            )
                            db.session.add(notification)
                            
                            todo = Todo(
                                user_id=user.id,
                                title=f'缴纳{billing_period}住宿费',
                                description=f'需要缴纳 {dorm_fee} 元，当前可用余额：{account.available_balance:.2f} 元',
                                todo_type='fee',
                                priority='high'
                            )
                            db.session.add(todo)
                count += 1
        
        db.session.commit()
        print(f'[{datetime.now()}] 定时任务：已生成 {count} 条住宿费记录')

def check_arrears_and_send_reminder():
    from app import create_app
    app = create_app()
    
    with app.app_context():
        now = datetime.now()
        
        accounts_in_arrears = StudentAccount.query.filter(
            (StudentAccount.balance < StudentAccount.frozen_amount) |
            (StudentAccount.available_balance < 0)
        ).all()
        
        count = 0
        for account in accounts_in_arrears:
            student = account.student
            if not student:
                continue
            
            user = User.query.get(student.user_id)
            if not user:
                continue
            
            existing_notification = Notification.query.filter(
                Notification.user_id == user.id,
                Notification.title.contains('欠费'),
                Notification.created_at >= (now - timedelta(days=3))
            ).first()
            
            if existing_notification:
                continue
            
            notification = Notification(
                user_id=user.id,
                title='账户欠费提醒',
                content=f'您的账户当前可用余额为 {account.available_balance:.2f} 元，已处于欠费状态。请及时充值，否则可能影响您的住宿和设施使用。',
                notification_type='fee'
            )
            db.session.add(notification)
            
            existing_todo = Todo.query.filter(
                Todo.user_id == user.id,
                Todo.title.contains('欠费'),
                Todo.status == 'pending'
            ).first()
            
            if not existing_todo:
                todo = Todo(
                    user_id=user.id,
                    title='处理账户欠费',
                    description=f'当前可用余额：{account.available_balance:.2f} 元，请及时充值',
                    todo_type='fee',
                    priority='high'
                )
                db.session.add(todo)
            
            count += 1
        
        db.session.commit()
        if count > 0:
            print(f'[{datetime.now()}] 定时任务：已向 {count} 名欠费学生发送提醒')

def check_utility_billing():
    from app import create_app
    app = create_app()
    
    with app.app_context():
        now = datetime.now()
        billing_month = f'{now.year}-{now.month:02d}'
        
        dormitories = Dormitory.query.all()
        
        for dorm in dormitories:
            if dorm.current_occupants <= 0:
                continue
            
            for utility_type in ['electricity', 'water']:
                existing = UtilityUsage.query.filter_by(
                    dormitory_id=dorm.id,
                    utility_type=utility_type,
                    billing_month=billing_month
                ).first()
                
                if existing:
                    continue
                
                budget = Config.UTILITY_BUDGET.get(utility_type, {})
                per_person = budget.get('per_person', 50 if utility_type == 'electricity' else 30)
                unit_price = budget.get('unit_price', 0.8 if utility_type == 'electricity' else 3.5)
                
                usage_amount = per_person * dorm.current_occupants
                total_cost = usage_amount * unit_price
                
                usage = UtilityUsage(
                    dormitory_id=dorm.id,
                    utility_type=utility_type,
                    usage_amount=usage_amount,
                    unit_price=unit_price,
                    total_cost=total_cost,
                    billing_month=billing_month,
                    status='unpaid'
                )
                db.session.add(usage)
                
                per_person_cost = total_cost / max(dorm.current_occupants, 1)
                
                assignments = DormitoryAssignment.query.filter_by(
                    dormitory_id=dorm.id, status='active'
                ).all()
                
                for assignment in assignments:
                    student = assignment.student
                    account = StudentAccount.query.filter_by(
                        student_profile_id=student.id
                    ).first()
                    
                    if account and account.available_balance < per_person_cost:
                        user = User.query.get(student.user_id)
                        if user:
                            utility_name = '电费' if utility_type == 'electricity' else '水费'
                            notification = Notification(
                                user_id=user.id,
                                title=f'{billing_month} {utility_name}欠费提醒',
                                content=f'您所在的宿舍 {dorm.building}{dorm.floor}层{dorm.room_number} 本月{utility_name}人均费用为 {per_person_cost:.2f} 元，您的账户余额不足。请及时充值。',
                                notification_type='fee'
                            )
                            db.session.add(notification)
        
        db.session.commit()
        print(f'[{datetime.now()}] 定时任务：水电费计费检查完成')

def check_upcoming_reservations():
    from app import create_app
    app = create_app()
    
    with app.app_context():
        now = datetime.now()
        remind_before = timedelta(minutes=30)
        
        upcoming_reservations = FacilityReservation.query.filter(
            FacilityReservation.status == 'reserved',
            FacilityReservation.start_time <= (now + remind_before),
            FacilityReservation.start_time > now
        ).all()
        
        count = 0
        for reservation in upcoming_reservations:
            student = reservation.student
            if not student:
                continue
            
            user = User.query.get(student.user_id)
            if not user:
                continue
            
            existing_notification = Notification.query.filter(
                Notification.user_id == user.id,
                Notification.title.contains('预约提醒'),
                Notification.created_at >= (now - timedelta(minutes=10))
            ).first()
            
            if existing_notification:
                continue
            
            minutes_before = int((reservation.start_time - now).total_seconds() / 60)
            
            notification = Notification(
                user_id=user.id,
                title='设施预约提醒',
                content=f'您预约的 {reservation.facility.name} 将在 {minutes_before} 分钟后开始（{reservation.start_time.strftime("%Y-%m-%d %H:%M")} - {reservation.end_time.strftime("%H:%M")}）。请准时到场并扫码启动。',
                notification_type='facility'
            )
            db.session.add(notification)
            count += 1
        
        db.session.commit()
        if count > 0:
            print(f'[{datetime.now()}] 定时任务：已向 {count} 名学生发送预约提醒')

def auto_expire_reservations():
    from app import create_app
    app = create_app()
    
    with app.app_context():
        now = datetime.now()
        
        expired_reservations = FacilityReservation.query.filter(
            FacilityReservation.status == 'reserved',
            FacilityReservation.end_time < now
        ).all()
        
        count = 0
        for reservation in expired_reservations:
            if reservation.total_cost > 0 and not reservation.qr_verified:
                student = reservation.student
                if student:
                    account = StudentAccount.query.filter_by(
                        student_profile_id=student.id
                    ).first()
                    if account:
                        account.unfreeze_amount(reservation.total_cost)
            
            reservation.status = 'expired'
            count += 1
        
        db.session.commit()
        if count > 0:
            print(f'[{datetime.now()}] 定时任务：已处理 {count} 个过期预约')

def init_scheduler(app):
    scheduler.init_app(app)
    
    if not scheduler.running:
        scheduler.start()
        print(f'[{datetime.now()}] 定时任务调度器已启动')

def add_jobs():
    if not scheduler.get_job('monthly_billing'):
        scheduler.add_job(
            id='monthly_billing',
            func=generate_monthly_billing,
            trigger='cron',
            day=1,
            hour=0,
            minute=5
        )
    
    if not scheduler.get_job('daily_arrears_check'):
        scheduler.add_job(
            id='daily_arrears_check',
            func=check_arrears_and_send_reminder,
            trigger='cron',
            hour=9,
            minute=0
        )
    
    if not scheduler.get_job('utility_billing_check'):
        scheduler.add_job(
            id='utility_billing_check',
            func=check_utility_billing,
            trigger='cron',
            day=25,
            hour=10,
            minute=0
        )
    
    if not scheduler.get_job('upcoming_reservations'):
        scheduler.add_job(
            id='upcoming_reservations',
            func=check_upcoming_reservations,
            trigger='interval',
            minutes=15
        )
    
    if not scheduler.get_job('auto_expire_reservations'):
        scheduler.add_job(
            id='auto_expire_reservations',
            func=auto_expire_reservations,
            trigger='interval',
            hours=1
        )
    
    print(f'[{datetime.now()}] 定时任务已添加')
