from app import create_app, db
from app.models import User, StudentProfile, StudentAccount, Dormitory
from config import Config
from datetime import datetime

app = create_app(Config)

@app.shell_context_processor
def make_shell_context():
    return {
        'db': db,
        'User': User,
        'StudentProfile': StudentProfile,
        'StudentAccount': StudentAccount,
        'Dormitory': Dormitory
    }

@app.cli.command()
def initdb():
    db.drop_all()
    db.create_all()
    
    admin = User(
        username='admin',
        email='admin@dormitory.com',
        role='admin'
    )
    admin.set_password('admin123')
    db.session.add(admin)
    
    dorm_manager = User(
        username='manager',
        email='manager@dormitory.com',
        role='dorm_manager'
    )
    dorm_manager.set_password('manager123')
    db.session.add(dorm_manager)
    
    buildings = ['A栋', 'B栋', 'C栋']
    for building in buildings:
        for floor in range(1, 6):
            for room in range(1, 9):
                room_number = f'{floor:02d}{room:02d}'
                dorm_types = ['four_person', 'six_person', 'double', 'single']
                dorm_type = dorm_types[room % 4]
                
                dorm_config = Config.DORMITORY_TYPES[dorm_type]
                dorm = Dormitory(
                    building=building,
                    floor=floor,
                    room_number=room_number,
                    dorm_type=dorm_type,
                    capacity=dorm_config['capacity'],
                    current_occupants=0,
                    status='available'
                )
                db.session.add(dorm)
    
    db.session.commit()
    print('数据库初始化完成！')
    print('管理员账户: admin / admin123')
    print('宿管账户: manager / manager123')

@app.context_processor
def inject_now():
    return {'current_time': datetime.now()}

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
