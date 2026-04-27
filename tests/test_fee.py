import pytest
from app.models import StudentProfile, StudentAccount, FeeTransaction
from app import db

class TestFee:
    def test_my_account_page(self, client, auth):
        auth.login()
        response = client.get('/fee/my-account')
        assert response.status_code == 200
    
    def test_recharge_page(self, client, auth):
        auth.login()
        response = client.get('/fee/recharge')
        assert response.status_code == 200
    
    def test_recharge_success(self, client, auth, app):
        auth.login()
        
        recharge_amount = 500.0
        
        with app.app_context():
            student = StudentProfile.query.filter_by(student_id='2024001').first()
            original_balance = student.account.balance
        
        response = client.post('/fee/recharge', data={
            'amount': recharge_amount
        }, follow_redirects=True)
        
        assert b'\u5145\u503c\u6210\u529f' in response.data
        
        with app.app_context():
            student = StudentProfile.query.filter_by(student_id='2024001').first()
            assert student.account.balance == original_balance + recharge_amount
            assert student.account.available_balance == original_balance + recharge_amount
    
    def test_account_freeze(self, app):
        with app.app_context():
            student = StudentProfile.query.filter_by(student_id='2024001').first()
            account = student.account
            
            original_balance = account.balance
            original_frozen = account.frozen_amount
            
            freeze_amount = 200.0
            result = account.freeze_amount(freeze_amount)
            
            assert result is True
            assert account.frozen_amount == original_frozen + freeze_amount
            assert account.available_balance == original_balance - freeze_amount
    
    def test_account_unfreeze(self, app):
        with app.app_context():
            student = StudentProfile.query.filter_by(student_id='2024001').first()
            account = student.account
            
            account.freeze_amount(200.0)
            
            original_frozen = account.frozen_amount
            result = account.unfreeze_amount(100.0)
            
            assert result is True
            assert account.frozen_amount == original_frozen - 100.0
    
    def test_account_deduct_fee(self, app):
        with app.app_context():
            student = StudentProfile.query.filter_by(student_id='2024001').first()
            account = student.account
            
            original_balance = account.balance
            deduct_amount = 100.0
            
            result = account.deduct_fee(deduct_amount, '测试扣费')
            
            assert result is True
            assert account.balance == original_balance - deduct_amount
    
    def test_account_deduct_from_frozen(self, app):
        with app.app_context():
            student = StudentProfile.query.filter_by(student_id='2024001').first()
            account = student.account
            
            freeze_amount = 200.0
            account.freeze_amount(freeze_amount)
            
            original_frozen = account.frozen_amount
            deduct_amount = 100.0
            
            result = account.deduct_fee(deduct_amount, '测试扣费', from_frozen=True)
            
            assert result is True
            assert account.frozen_amount == original_frozen - deduct_amount
    
    def test_account_is_in_arrears(self, app):
        with app.app_context():
            student = StudentProfile.query.filter_by(student_id='2024001').first()
            account = student.account
            
            assert account.is_in_arrears() is False
            
            account.balance = 50.0
            account.freeze_amount(100.0)
            
            assert account.is_in_arrears() is True
    
    def test_admin_accounts_requires_manager(self, client, auth):
        auth.login()
        response = client.get('/fee/admin/accounts', follow_redirects=True)
        assert b'\u6ca1\u6709\u6743\u9650' in response.data
    
    def test_admin_accounts_as_manager(self, client, auth):
        auth.login_manager()
        response = client.get('/fee/admin/accounts')
        assert response.status_code == 200
