import pytest
import tempfile
import os
from app import create_app, db
from app.models import User, StudentProfile, Dormitory, StudentAccount
from config import Config

class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    WTF_CSRF_ENABLED = False

@pytest.fixture
def app():
    app = create_app(TestConfig)
    
    with app.app_context():
        db.create_all()
        
        admin = User(
            username='test_admin',
            email='admin@test.com',
            role='admin'
        )
        admin.set_password('admin123')
        db.session.add(admin)
        
        manager = User(
            username='test_manager',
            email='manager@test.com',
            role='dorm_manager'
        )
        manager.set_password('manager123')
        db.session.add(manager)
        
        student_user = User(
            username='test_student',
            email='student@test.com',
            role='student'
        )
        student_user.set_password('student123')
        db.session.add(student_user)
        db.session.commit()
        
        student_profile = StudentProfile(
            user_id=student_user.id,
            student_id='2024001',
            name='测试学生',
            gender='male',
            phone='13800138000',
            department='计算机学院',
            class_name='计科2401',
            grade='2024'
        )
        db.session.add(student_profile)
        db.session.commit()
        
        student_account = StudentAccount(
            student_profile_id=student_profile.id,
            balance=1000.0,
            frozen_amount=0.0,
            available_balance=1000.0
        )
        db.session.add(student_account)
        
        for floor in range(1, 4):
            for room in range(1, 5):
                dorm = Dormitory(
                    building='A栋',
                    floor=floor,
                    room_number=f'{floor:02d}{room:02d}',
                    dorm_type='four_person',
                    capacity=4,
                    current_occupants=0,
                    status='available'
                )
                db.session.add(dorm)
        
        db.session.commit()
        
        yield app
        
        db.session.remove()
        db.drop_all()

@pytest.fixture
def client(app):
    return app.test_client()

@pytest.fixture
def runner(app):
    return app.test_cli_runner()

class AuthActions:
    def __init__(self, client):
        self._client = client
    
    def login(self, username='test_student', password='student123'):
        return self._client.post('/auth/login', data={
            'username': username,
            'password': password
        }, follow_redirects=True)
    
    def login_admin(self):
        return self.login('test_admin', 'admin123')
    
    def login_manager(self):
        return self.login('test_manager', 'manager123')
    
    def logout(self):
        return self._client.get('/auth/logout', follow_redirects=True)

@pytest.fixture
def auth(client):
    return AuthActions(client)
