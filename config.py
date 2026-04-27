import os
from datetime import timedelta

basedir = os.path.abspath(os.path.dirname(__file__))

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dormitory-management-secret-key-2024'
    
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'sqlite:///' + os.path.join(basedir, 'dormitory.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    
    MAIL_SERVER = os.environ.get('MAIL_SERVER') or 'smtp.example.com'
    MAIL_PORT = int(os.environ.get('MAIL_PORT') or 587)
    MAIL_USE_TLS = os.environ.get('MAIL_USE_TLS') or True
    MAIL_USERNAME = os.environ.get('MAIL_USERNAME') or ''
    MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD') or ''
    MAIL_DEFAULT_SENDER = os.environ.get('MAIL_DEFAULT_SENDER') or 'noreply@dormitory.com'
    
    DORMITORY_TYPES = {
        'single': {'name': '单人间', 'capacity': 1, 'fee': 1200},
        'double': {'name': '双人间', 'capacity': 2, 'fee': 800},
        'four_person': {'name': '四人间', 'capacity': 4, 'fee': 500},
        'six_person': {'name': '六人间', 'capacity': 6, 'fee': 300}
    }
    
    UTILITY_BUDGET = {
        'electricity': {'per_person': 50, 'unit_price': 0.8},
        'water': {'per_person': 30, 'unit_price': 3.5}
    }
    
    FACILITY_TYPES = {
        'washing_machine': {'name': '洗衣机', 'price_per_hour': 2},
        'dryer': {'name': '烘干机', 'price_per_hour': 3},
        'activity_room': {'name': '活动室', 'price_per_hour': 0}
    }
    
    UPLOAD_FOLDER = os.path.join(basedir, 'uploads')
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    ALLOWED_EXTENSIONS = {'pdf', 'doc', 'docx', 'jpg', 'jpeg', 'png', 'zip'}
    
    @staticmethod
    def init_app(app):
        pass
