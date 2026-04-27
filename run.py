import os
from app import create_app, db
from app.models import User, StudentProfile, StudentAccount, Dormitory, Facility
from config import Config
from datetime import datetime
import uuid

app = create_app(Config)

def init_upload_dirs():
    basedir = os.path.abspath(os.path.dirname(__file__))
    upload_dir = os.path.join(basedir, 'uploads')
    civilization_dir = os.path.join(upload_dir, 'civilization')
    
    for directory in [upload_dir, civilization_dir]:
        if not os.path.exists(directory):
            os.makedirs(directory, exist_ok=True)
            print(f'创建目录: {directory}')
    
    gitignore_path = os.path.join(upload_dir, '.gitignore')
    if not os.path.exists(gitignore_path):
        with open(gitignore_path, 'w') as f:
            f.write('*\n!.gitignore\n')
        print('创建上传目录.gitignore')

def generate_qr_code_data(facility_id):
    return f'facility_{facility_id}_{uuid.uuid4().hex[:8]}'

@app.shell_context_processor
def make_shell_context():
    return {
        'db': db,
        'User': User,
        'StudentProfile': StudentProfile,
        'StudentAccount': StudentAccount,
        'Dormitory': Dormitory,
        'Facility': Facility
    }

@app.cli.command()
def initdb():
    init_upload_dirs()
    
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
    
    db.session.flush()
    
    for building in buildings:
        for floor in range(1, 6):
            facility_types = [
                ('washing_machine', f'{floor}楼洗衣机-01', 2),
                ('washing_machine', f'{floor}楼洗衣机-02', 2),
                ('dryer', f'{floor}楼烘干机-01', 3),
            ]
            
            if floor == 1:
                facility_types.append(('activity_room', f'{building}活动室', 0))
            
            for facility_type, name, price in facility_types:
                facility = Facility(
                    name=name,
                    facility_type=facility_type,
                    building=building,
                    floor=floor,
                    location=f'{building} {floor}层',
                    price_per_hour=price,
                    status='available'
                )
                db.session.add(facility)
    
    db.session.commit()
    
    facilities = Facility.query.all()
    for facility in facilities:
        facility.qr_code = generate_qr_code_data(facility.id)
    db.session.commit()
    
    print('数据库初始化完成！')
    print('管理员账户: admin / admin123')
    print('宿管账户: manager / manager123')
    print(f'已创建 {Dormitory.query.count()} 个宿舍')
    print(f'已创建 {Facility.query.count()} 个公共设施')

@app.context_processor
def inject_now():
    return {'current_time': datetime.now()}

if __name__ == '__main__':
    init_upload_dirs()
    app.run(debug=True, host='0.0.0.0', port=5000)
