from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
from app import db, login_manager

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256))
    role = db.Column(db.String(20), default='student')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)
    
    student_profile = db.relationship('StudentProfile', backref='user', uselist=False, lazy=True)
    notifications = db.relationship('Notification', backref='recipient', lazy='dynamic')
    todos = db.relationship('Todo', backref='user', lazy='dynamic')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def is_admin(self):
        return self.role == 'admin'
    
    def is_dorm_manager(self):
        return self.role in ['admin', 'dorm_manager']
    
    def __repr__(self):
        return f'<User {self.username}>'

@login_manager.user_loader
def load_user(id):
    return User.query.get(int(id))

class StudentProfile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    student_id = db.Column(db.String(20), unique=True, nullable=False, index=True)
    name = db.Column(db.String(50), nullable=False)
    gender = db.Column(db.String(10))
    phone = db.Column(db.String(20))
    department = db.Column(db.String(100))
    class_name = db.Column(db.String(50))
    grade = db.Column(db.String(10))
    
    dormitory_assignment = db.relationship('DormitoryAssignment', backref='student', uselist=False, lazy=True)
    account = db.relationship('StudentAccount', backref='student', uselist=False, lazy=True)
    civilization_applications = db.relationship('CivilizationApplication', backref='applicant', lazy='dynamic')
    facility_reservations = db.relationship('FacilityReservation', backref='student', lazy='dynamic')
    room_change_requests = db.relationship('RoomChangeRequest', backref='student', lazy='dynamic')
    check_out_records = db.relationship('CheckOutRecord', backref='student', lazy='dynamic')

class Dormitory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    building = db.Column(db.String(20), nullable=False)
    floor = db.Column(db.Integer, nullable=False)
    room_number = db.Column(db.String(20), nullable=False)
    dorm_type = db.Column(db.String(20), nullable=False)
    capacity = db.Column(db.Integer, nullable=False)
    current_occupants = db.Column(db.Integer, default=0)
    status = db.Column(db.String(20), default='available')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    assignments = db.relationship('DormitoryAssignment', backref='dormitory', lazy='dynamic')
    facilities = db.relationship('Facility', backref='dormitory', lazy='dynamic')
    utility_usages = db.relationship('UtilityUsage', backref='dormitory', lazy='dynamic')
    
    __table_args__ = (db.UniqueConstraint('building', 'floor', 'room_number'),)
    
    def is_available(self):
        return self.current_occupants < self.capacity and self.status == 'available'
    
    def get_available_beds(self):
        return self.capacity - self.current_occupants

class DormitoryAssignment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(db.Integer, db.ForeignKey('student_profile.id'), nullable=False)
    dormitory_id = db.Column(db.Integer, db.ForeignKey('dormitory.id'), nullable=False)
    bed_number = db.Column(db.Integer)
    check_in_date = db.Column(db.DateTime, default=datetime.utcnow)
    expected_check_out_date = db.Column(db.DateTime)
    actual_check_out_date = db.Column(db.DateTime)
    status = db.Column(db.String(20), default='active')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class RoomChangeRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(db.Integer, db.ForeignKey('student_profile.id'), nullable=False)
    current_dormitory_id = db.Column(db.Integer, db.ForeignKey('dormitory.id'), nullable=False)
    target_dormitory_id = db.Column(db.Integer, db.ForeignKey('dormitory.id'))
    reason = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default='pending')
    admin_comment = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    reviewed_at = db.Column(db.DateTime)
    reviewed_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    
    current_dormitory = db.relationship('Dormitory', foreign_keys=[current_dormitory_id])
    target_dormitory = db.relationship('Dormitory', foreign_keys=[target_dormitory_id])

class CheckOutRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(db.Integer, db.ForeignKey('student_profile.id'), nullable=False)
    dormitory_id = db.Column(db.Integer, db.ForeignKey('dormitory.id'), nullable=False)
    check_out_date = db.Column(db.DateTime, default=datetime.utcnow)
    reason = db.Column(db.Text)
    status = db.Column(db.String(20), default='pending')
    inspection_result = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    processed_by = db.Column(db.Integer, db.ForeignKey('user.id'))

class StudentAccount(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(db.Integer, db.ForeignKey('student_profile.id'), nullable=False)
    balance = db.Column(db.Float, default=0.0)
    frozen_amount = db.Column(db.Float, default=0.0)
    available_balance = db.Column(db.Float, default=0.0)
    status = db.Column(db.String(20), default='active')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    transactions = db.relationship('FeeTransaction', backref='account', lazy='dynamic')
    
    def update_available_balance(self):
        self.available_balance = self.balance - self.frozen_amount
    
    def freeze_amount(self, amount):
        if self.available_balance >= amount:
            self.frozen_amount += amount
            self.update_available_balance()
            db.session.commit()
            return True
        return False
    
    def unfreeze_amount(self, amount):
        if self.frozen_amount >= amount:
            self.frozen_amount -= amount
            self.update_available_balance()
            db.session.commit()
            return True
        return False
    
    def deduct_fee(self, amount, description, from_frozen=False):
        if from_frozen:
            if self.frozen_amount >= amount:
                self.frozen_amount -= amount
                transaction = FeeTransaction(
                    account_id=self.id,
                    amount=-amount,
                    transaction_type='deduction',
                    description=description,
                    from_frozen=True
                )
                db.session.add(transaction)
                self.update_available_balance()
                db.session.commit()
                return True
        else:
            if self.available_balance >= amount:
                self.balance -= amount
                transaction = FeeTransaction(
                    account_id=self.id,
                    amount=-amount,
                    transaction_type='deduction',
                    description=description
                )
                db.session.add(transaction)
                self.update_available_balance()
                db.session.commit()
                return True
        return False
    
    def recharge(self, amount, description='账户充值'):
        if amount > 0:
            self.balance += amount
            transaction = FeeTransaction(
                account_id=self.id,
                amount=amount,
                transaction_type='recharge',
                description=description
            )
            db.session.add(transaction)
            self.update_available_balance()
            db.session.commit()
            return True
        return False
    
    def is_in_arrears(self):
        return self.available_balance < 0 or self.balance < self.frozen_amount

class FeeTransaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    account_id = db.Column(db.Integer, db.ForeignKey('student_account.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    transaction_type = db.Column(db.String(20), nullable=False)
    description = db.Column(db.String(200))
    from_frozen = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class UtilityUsage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    dormitory_id = db.Column(db.Integer, db.ForeignKey('dormitory.id'), nullable=False)
    utility_type = db.Column(db.String(20), nullable=False)
    usage_amount = db.Column(db.Float, nullable=False)
    unit_price = db.Column(db.Float, nullable=False)
    total_cost = db.Column(db.Float, nullable=False)
    billing_month = db.Column(db.String(10), nullable=False)
    status = db.Column(db.String(20), default='unpaid')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    paid_at = db.Column(db.DateTime)

class DormFeeRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(db.Integer, db.ForeignKey('student_profile.id'), nullable=False)
    dormitory_id = db.Column(db.Integer, db.ForeignKey('dormitory.id'), nullable=False)
    fee_amount = db.Column(db.Float, nullable=False)
    billing_period = db.Column(db.String(20), nullable=False)
    status = db.Column(db.String(20), default='frozen')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    paid_at = db.Column(db.DateTime)

class CivilizationApplication(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    applicant_id = db.Column(db.Integer, db.ForeignKey('student_profile.id'), nullable=False)
    dormitory_id = db.Column(db.Integer, db.ForeignKey('dormitory.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    materials = db.Column(db.Text)
    plagiarism_score = db.Column(db.Float)
    is_plagiarized = db.Column(db.Boolean, default=False)
    status = db.Column(db.String(20), default='pending')
    admin_comment = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    reviewed_at = db.Column(db.DateTime)
    reviewed_by = db.Column(db.Integer, db.ForeignKey('user.id'))

class Facility(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    facility_type = db.Column(db.String(20), nullable=False)
    building = db.Column(db.String(20), nullable=False)
    floor = db.Column(db.Integer, nullable=False)
    location = db.Column(db.String(100))
    qr_code = db.Column(db.String(200))
    status = db.Column(db.String(20), default='available')
    price_per_hour = db.Column(db.Float, default=0.0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    reservations = db.relationship('FacilityReservation', backref='facility', lazy='dynamic')
    usage_records = db.relationship('FacilityUsageRecord', backref='facility', lazy='dynamic')

class FacilityReservation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(db.Integer, db.ForeignKey('student_profile.id'), nullable=False)
    facility_id = db.Column(db.Integer, db.ForeignKey('facility.id'), nullable=False)
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    total_hours = db.Column(db.Float, nullable=False)
    total_cost = db.Column(db.Float, default=0.0)
    status = db.Column(db.String(20), default='reserved')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    qr_verified = db.Column(db.Boolean, default=False)

class FacilityUsageRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    facility_id = db.Column(db.Integer, db.ForeignKey('facility.id'), nullable=False)
    student_profile_id = db.Column(db.Integer, db.ForeignKey('student_profile.id'))
    reservation_id = db.Column(db.Integer, db.ForeignKey('facility_reservation.id'))
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime)
    duration_minutes = db.Column(db.Integer)
    actual_cost = db.Column(db.Float, default=0.0)
    status = db.Column(db.String(20), default='active')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    notification_type = db.Column(db.String(20), default='system')
    is_read = db.Column(db.Boolean, default=False)
    sent_by_email = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    read_at = db.Column(db.DateTime)

class Todo(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    todo_type = db.Column(db.String(20), default='general')
    related_id = db.Column(db.Integer)
    priority = db.Column(db.String(20), default='medium')
    status = db.Column(db.String(20), default='pending')
    due_date = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    completed_at = db.Column(db.DateTime)
