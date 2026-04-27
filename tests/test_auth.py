import pytest
from flask import url_for
from app.models import User, StudentProfile, StudentAccount
from app import db

class TestAuth:
    def test_login_page(self, client):
        response = client.get('/auth/login')
        assert response.status_code == 200
        assert b'\xe7\x99\xbb\xe5\xbd\x95' in response.data
    
    def test_login_valid_credentials(self, client, auth):
        response = auth.login()
        assert response.status_code == 200
        assert b'\xe4\xbb\xaa\xe8\xa1\xa8\xe7\x9b\x98' in response.data
    
    def test_login_invalid_credentials(self, client):
        response = client.post('/auth/login', data={
            'username': 'wrong_user',
            'password': 'wrong_password'
        }, follow_redirects=True)
        assert b'\xe7\x94\xa8\xe6\x88\xb7\xe5\x90\x8d\xe6\x88\x96\xe5\xaf\x86\xe7\xa0\x81\xe9\x94\x99\xe8\xaf\xaf' in response.data
    
    def test_logout(self, client, auth):
        auth.login()
        response = auth.logout()
        assert response.status_code == 200
        assert b'\xe6\x88\x91\xe5\xb7\xb2\xe6\x88\x90\xe5\x8a\x9f\xe9\x80\x80\xe5\x87\xba\xe7\x99\xbb\xe5\xbd\x95' in response.data
    
    def test_register_page(self, client):
        response = client.get('/auth/register')
        assert response.status_code == 200
        assert b'\u7528\u6237\u6ce8\u518c' in response.data
    
    def test_register_new_user(self, client, app):
        response = client.post('/auth/register', data={
            'username': 'new_student',
            'email': 'new@test.com',
            'password': 'test123',
            'confirm_password': 'test123',
            'student_id': '2024002',
            'name': '新学生',
            'gender': 'female',
            'phone': '13900139000',
            'department': '数学学院',
            'class_name': '数应2401',
            'grade': '2024'
        }, follow_redirects=True)
        
        assert b'\u6ce8\u518c\u6210\u529f' in response.data
        
        with app.app_context():
            user = User.query.filter_by(username='new_student').first()
            assert user is not None
            assert user.role == 'student'
            
            profile = StudentProfile.query.filter_by(user_id=user.id).first()
            assert profile is not None
            assert profile.student_id == '2024002'
            assert profile.name == '新学生'
            
            account = StudentAccount.query.filter_by(student_profile_id=profile.id).first()
            assert account is not None
    
    def test_register_password_mismatch(self, client):
        response = client.post('/auth/register', data={
            'username': 'test_user',
            'email': 'test@test.com',
            'password': 'test123',
            'confirm_password': 'different',
            'student_id': '2024003',
            'name': '测试'
        }, follow_redirects=True)
        
        assert b'\u4e24\u6b21\u8f93\u5165\u7684\u5bc6\u7801\u4e0d\u4e00\u81f4' in response.data
    
    def test_profile_access_requires_login(self, client):
        response = client.get('/auth/profile', follow_redirects=True)
        assert b'\u8bf7\u5148\u767b\u5f55' in response.data
    
    def test_profile_page(self, client, auth):
        auth.login()
        response = client.get('/auth/profile')
        assert response.status_code == 200
        assert b'test_student' in response.data
    
    def test_change_password_page(self, client, auth):
        auth.login()
        response = client.get('/auth/change-password')
        assert response.status_code == 200
        assert b'\u4fee\u6539\u5bc6\u7801' in response.data
    
    def test_change_password_success(self, client, auth, app):
        auth.login()
        
        response = client.post('/auth/change-password', data={
            'old_password': 'student123',
            'new_password': 'newpassword',
            'confirm_password': 'newpassword'
        }, follow_redirects=True)
        
        assert b'\u5bc6\u7801\u4fee\u6539\u6210\u529f' in response.data
        
        auth.logout()
        response = auth.login('test_student', 'newpassword')
        assert response.status_code == 200
