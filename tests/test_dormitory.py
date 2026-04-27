import pytest
from datetime import datetime
from app.models import Dormitory, DormitoryAssignment, StudentProfile
from app import db

class TestDormitory:
    def test_dormitory_list_requires_login(self, client):
        response = client.get('/dormitory/list', follow_redirects=True)
        assert b'\u8bf7\u5148\u767b\u5f55' in response.data
    
    def test_dormitory_list_as_manager(self, client, auth):
        auth.login_manager()
        response = client.get('/dormitory/list')
        assert response.status_code == 200
        assert b'A\u680b' in response.data
    
    def test_dormitory_detail(self, client, auth, app):
        auth.login_manager()
        
        with app.app_context():
            dorm = Dormitory.query.first()
            dorm_id = dorm.id
        
        response = client.get(f'/dormitory/{dorm_id}')
        assert response.status_code == 200
    
    def test_add_dormitory_as_manager(self, client, auth):
        auth.login_manager()
        
        response = client.post('/dormitory/add', data={
            'building': 'B栋',
            'floor': '1',
            'room_number': '0105',
            'dorm_type': 'four_person'
        }, follow_redirects=True)
        
        assert b'\u5bbf\u820d\u6dfb\u52a0\u6210\u529f' in response.data
    
    def test_my_assignments_student(self, client, auth):
        auth.login()
        response = client.get('/dormitory/my-assignments')
        assert response.status_code == 200
    
    def test_assign_dormitory(self, client, auth, app):
        auth.login_manager()
        
        with app.app_context():
            student = StudentProfile.query.filter_by(student_id='2024001').first()
            dorm = Dormitory.query.first()
            
            student_id = student.student_id
            dorm_id = dorm.id
            original_occupants = dorm.current_occupants
        
        response = client.post('/dormitory/assign', data={
            'student_id': student_id,
            'dorm_id': dorm_id,
            'bed_number': '1'
        }, follow_redirects=True)
        
        with app.app_context():
            dorm_updated = Dormitory.query.get(dorm_id)
            assert dorm_updated.current_occupants == original_occupants + 1
            
            assignment = DormitoryAssignment.query.filter_by(
                student_profile_id=StudentProfile.query.filter_by(student_id=student_id).first().id
            ).first()
            assert assignment is not None
            assert assignment.status == 'active'
    
    def test_room_change_request_page(self, client, auth, app):
        auth.login()
        
        with app.app_context():
            student = StudentProfile.query.filter_by(student_id='2024001').first()
            dorm = Dormitory.query.first()
            
            assignment = DormitoryAssignment(
                student_profile_id=student.id,
                dormitory_id=dorm.id,
                status='active'
            )
            db.session.add(assignment)
            db.session.commit()
        
        response = client.get('/dormitory/room-change/request')
        assert response.status_code == 200
    
    def test_check_out_request_page(self, client, auth, app):
        auth.login()
        
        with app.app_context():
            student = StudentProfile.query.filter_by(student_id='2024001').first()
            dorm = Dormitory.query.first()
            
            assignment = DormitoryAssignment(
                student_profile_id=student.id,
                dormitory_id=dorm.id,
                status='active'
            )
            db.session.add(assignment)
            db.session.commit()
        
        response = client.get('/dormitory/check-out/request')
        assert response.status_code == 200
