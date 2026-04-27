from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_mail import Mail
from config import Config

db = SQLAlchemy()
login_manager = LoginManager()
mail = Mail()

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    
    app.config['SCHEDULER_API_ENABLED'] = True
    
    db.init_app(app)
    login_manager.init_app(app)
    mail.init_app(app)
    
    from app.scheduler import scheduler, init_scheduler, add_jobs
    init_scheduler(app)
    with app.app_context():
        add_jobs()
    
    login_manager.login_view = 'auth.login'
    login_manager.login_message = '请先登录访问此页面'
    
    from app.main import main as main_blueprint
    app.register_blueprint(main_blueprint)
    
    from app.auth import auth as auth_blueprint
    app.register_blueprint(auth_blueprint, url_prefix='/auth')
    
    from app.dormitory import dormitory as dormitory_blueprint
    app.register_blueprint(dormitory_blueprint, url_prefix='/dormitory')
    
    from app.fee import fee as fee_blueprint
    app.register_blueprint(fee_blueprint, url_prefix='/fee')
    
    from app.civilization import civilization as civilization_blueprint
    app.register_blueprint(civilization_blueprint, url_prefix='/civilization')
    
    from app.facility import facility as facility_blueprint
    app.register_blueprint(facility_blueprint, url_prefix='/facility')
    
    from app.notification import notification as notification_blueprint
    app.register_blueprint(notification_blueprint, url_prefix='/notification')
    
    from app.api import api as api_blueprint
    app.register_blueprint(api_blueprint, url_prefix='/api')
    
    with app.app_context():
        db.create_all()
    
    return app

from app import models
