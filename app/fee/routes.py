from flask import render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from datetime import datetime
from app.fee import fee
from app.models import (
    StudentAccount, FeeTransaction, UtilityUsage, DormFeeRecord,
    Dormitory, DormitoryAssignment, StudentProfile, Notification, Todo
)
from app import db
from config import Config

@fee.route('/my-account')
@login_required
def my_account():
    if current_user.role != 'student' or not current_user.student_profile:
        flash('只有学生可以查看此页面', 'danger')
        return redirect(url_for('main.index'))
    
    student = current_user.student_profile
    account = StudentAccount.query.filter_by(student_profile_id=student.id).first()
    
    if not account:
        account = StudentAccount(student_profile_id=student.id)
        db.session.add(account)
        db.session.commit()
    
    page = request.args.get('page', 1, type=int)
    pagination = FeeTransaction.query.filter_by(
        account_id=account.id
    ).order_by(FeeTransaction.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    transactions = pagination.items
    
    return render_template('fee/my_account.html',
                          account=account,
                          transactions=transactions,
                          pagination=pagination)

@fee.route('/recharge', methods=['GET', 'POST'])
@login_required
def recharge():
    if current_user.role != 'student' or not current_user.student_profile:
        flash('只有学生可以充值', 'danger')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        amount = request.form.get('amount', type=float)
        
        if not amount or amount <= 0:
            flash('请输入有效的充值金额', 'danger')
            return redirect(url_for('fee.recharge'))
        
        student = current_user.student_profile
        account = StudentAccount.query.filter_by(student_profile_id=student.id).first()
        
        if not account:
            account = StudentAccount(student_profile_id=student.id)
            db.session.add(account)
            db.session.commit()
        
        if account.recharge(amount, f'账户充值 - {amount}元'):
            flash(f'充值成功，已充值 {amount} 元', 'success')
            return redirect(url_for('fee.my_account'))
        else:
            flash('充值失败，请稍后重试', 'danger')
    
    return render_template('fee/recharge.html')

@fee.route('/utility-usage')
@login_required
def utility_usage():
    if current_user.role != 'student' or not current_user.student_profile:
        flash('只有学生可以查看此页面', 'danger')
        return redirect(url_for('main.index'))
    
    student = current_user.student_profile
    assignment = DormitoryAssignment.query.filter_by(
        student_profile_id=student.id, status='active'
    ).first()
    
    if not assignment:
        flash('您还没有分配宿舍', 'danger')
        return redirect(url_for('main.index'))
    
    dormitory = assignment.dormitory
    
    page = request.args.get('page', 1, type=int)
    utility_type = request.args.get('type', '')
    
    query = UtilityUsage.query.filter_by(dormitory_id=dormitory.id)
    if utility_type:
        query = query.filter(UtilityUsage.utility_type == utility_type)
    
    pagination = query.order_by(UtilityUsage.billing_month.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    usages = pagination.items
    
    return render_template('fee/utility_usage.html',
                          dormitory=dormitory,
                          usages=usages,
                          pagination=pagination,
                          utility_types=Config.UTILITY_BUDGET)

@fee.route('/dorm-fee')
@login_required
def dorm_fee():
    if current_user.role != 'student' or not current_user.student_profile:
        flash('只有学生可以查看此页面', 'danger')
        return redirect(url_for('main.index'))
    
    student = current_user.student_profile
    
    page = request.args.get('page', 1, type=int)
    pagination = DormFeeRecord.query.filter_by(
        student_profile_id=student.id
    ).order_by(DormFeeRecord.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    fee_records = pagination.items
    
    return render_template('fee/dorm_fee.html',
                          fee_records=fee_records,
                          pagination=pagination,
                          dorm_types=Config.DORMITORY_TYPES)

@fee.route('/admin/accounts')
@login_required
def admin_accounts():
    if not current_user.is_dorm_manager():
        flash('您没有权限查看此页面', 'danger')
        return redirect(url_for('main.index'))
    
    page = request.args.get('page', 1, type=int)
    student_id = request.args.get('student_id', '')
    status = request.args.get('status', '')
    
    query = StudentAccount.query.join(StudentProfile)
    
    if student_id:
        query = query.filter(StudentProfile.student_id.contains(student_id))
    if status == 'arrears':
        query = query.filter((StudentAccount.balance < StudentAccount.frozen_amount) | 
                            (StudentAccount.available_balance < 0))
    
    pagination = query.order_by(StudentAccount.updated_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    accounts = pagination.items
    
    return render_template('fee/admin_accounts.html',
                          accounts=accounts,
                          pagination=pagination,
                          request_args=request.args)

@fee.route('/admin/utility-billing', methods=['GET', 'POST'])
@login_required
def utility_billing():
    if not current_user.is_admin():
        flash('您没有权限执行此操作', 'danger')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        dormitory_id = request.form.get('dormitory_id')
        utility_type = request.form.get('utility_type')
        usage_amount = request.form.get('usage_amount', type=float)
        billing_month = request.form.get('billing_month')
        
        if not all([dormitory_id, utility_type, usage_amount, billing_month]):
            flash('请填写所有必填项', 'danger')
            return redirect(url_for('fee.utility_billing'))
        
        dormitory = Dormitory.query.get(dormitory_id)
        if not dormitory:
            flash('未找到该宿舍', 'danger')
            return redirect(url_for('fee.utility_billing'))
        
        existing = UtilityUsage.query.filter_by(
            dormitory_id=dormitory_id,
            utility_type=utility_type,
            billing_month=billing_month
        ).first()
        if existing:
            flash('该宿舍本月该类型费用已生成', 'danger')
            return redirect(url_for('fee.utility_billing'))
        
        budget = Config.UTILITY_BUDGET.get(utility_type, {})
        unit_price = budget.get('unit_price', 1.0)
        total_cost = usage_amount * unit_price
        
        usage = UtilityUsage(
            dormitory_id=dormitory_id,
            utility_type=utility_type,
            usage_amount=usage_amount,
            unit_price=unit_price,
            total_cost=total_cost,
            billing_month=billing_month,
            status='unpaid'
        )
        db.session.add(usage)
        
        per_person_cost = total_cost / max(dormitory.current_occupants, 1)
        
        assignments = DormitoryAssignment.query.filter_by(
            dormitory_id=dormitory_id, status='active'
        ).all()
        
        for assignment in assignments:
            student = assignment.student
            account = StudentAccount.query.filter_by(
                student_profile_id=student.id
            ).first()
            
            if account:
                if account.available_balance < per_person_cost:
                    notification = Notification(
                        user_id=student.user_id,
                        title=f'{billing_month} 水电费欠费提醒',
                        content=f'您所在的宿舍 {dormitory.building}{dormitory.floor}层{dormitory.room_number} 本月{utility_type}费用为 {per_person_cost:.2f} 元，请及时充值。',
                        notification_type='fee'
                    )
                    db.session.add(notification)
                    
                    todo = Todo(
                        user_id=student.user_id,
                        title=f'缴纳{billing_month}水电费',
                        description=f'需要缴纳 {per_person_cost:.2f} 元',
                        todo_type='fee',
                        priority='high'
                    )
                    db.session.add(todo)
        
        db.session.commit()
        flash('水电费账单生成成功', 'success')
        return redirect(url_for('fee.utility_billing'))
    
    page = request.args.get('page', 1, type=int)
    pagination = UtilityUsage.query.order_by(
        UtilityUsage.billing_month.desc(), UtilityUsage.created_at.desc()
    ).paginate(page=page, per_page=20, error_out=False)
    usages = pagination.items
    
    dormitories = Dormitory.query.all()
    
    return render_template('fee/utility_billing.html',
                          usages=usages,
                          pagination=pagination,
                          dormitories=dormitories,
                          utility_types=Config.UTILITY_BUDGET)

@fee.route('/admin/dorm-fee-billing', methods=['GET', 'POST'])
@login_required
def dorm_fee_billing():
    if not current_user.is_admin():
        flash('您没有权限执行此操作', 'danger')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        billing_period = request.form.get('billing_period')
        dormitory_id = request.form.get('dormitory_id')
        
        if not billing_period:
            flash('请选择计费周期', 'danger')
            return redirect(url_for('fee.dorm_fee_billing'))
        
        query = DormitoryAssignment.query.filter_by(status='active')
        if dormitory_id:
            query = query.filter_by(dormitory_id=dormitory_id)
        
        assignments = query.all()
        
        count = 0
        for assignment in assignments:
            dormitory = assignment.dormitory
            dorm_config = Config.DORMITORY_TYPES.get(dormitory.dorm_type, {})
            dorm_fee = dorm_config.get('fee', 0)
            
            existing = DormFeeRecord.query.filter_by(
                student_profile_id=assignment.student_profile_id,
                billing_period=billing_period
            ).first()
            
            if not existing:
                fee_record = DormFeeRecord(
                    student_profile_id=assignment.student_profile_id,
                    dormitory_id=dormitory.id,
                    fee_amount=dorm_fee,
                    billing_period=billing_period,
                    status='pending'
                )
                db.session.add(fee_record)
                
                student = assignment.student
                account = StudentAccount.query.filter_by(
                    student_profile_id=student.id
                ).first()
                
                if account:
                    if account.available_balance < dorm_fee:
                        notification = Notification(
                            user_id=student.user_id,
                            title=f'{billing_period} 住宿费缴费提醒',
                            content=f'本期住宿费为 {dorm_fee} 元，请及时充值以确保住宿正常。',
                            notification_type='fee'
                        )
                        db.session.add(notification)
                count += 1
        
        db.session.commit()
        flash(f'成功生成 {count} 条住宿费记录', 'success')
        return redirect(url_for('fee.dorm_fee_billing'))
    
    page = request.args.get('page', 1, type=int)
    pagination = DormFeeRecord.query.order_by(
        DormFeeRecord.created_at.desc()
    ).paginate(page=page, per_page=20, error_out=False)
    fee_records = pagination.items
    
    dormitories = Dormitory.query.all()
    
    return render_template('fee/dorm_fee_billing.html',
                          fee_records=fee_records,
                          pagination=pagination,
                          dormitories=dormitories)

@fee.route('/utility/<int:usage_id>/pay', methods=['POST'])
@login_required
def pay_utility(usage_id):
    if current_user.role != 'student' or not current_user.student_profile:
        return jsonify({'success': False, 'message': '只有学生可以缴费'}), 403
    
    usage = UtilityUsage.query.get_or_404(usage_id)
    
    if usage.status != 'unpaid':
        return jsonify({'success': False, 'message': '该账单已缴费'}), 400
    
    student = current_user.student_profile
    assignment = DormitoryAssignment.query.filter_by(
        student_profile_id=student.id, status='active'
    ).first()
    
    if not assignment or assignment.dormitory_id != usage.dormitory_id:
        return jsonify({'success': False, 'message': '您不属于该宿舍'}), 403
    
    dormitory = usage.dormitory
    per_person_cost = usage.total_cost / max(dormitory.current_occupants, 1)
    
    account = StudentAccount.query.filter_by(student_profile_id=student.id).first()
    if not account or account.available_balance < per_person_cost:
        return jsonify({'success': False, 'message': '账户余额不足'}), 400
    
    if account.deduct_fee(per_person_cost, f'{usage.billing_month} {usage.utility_type}费'):
        all_paid = True
        other_assignments = DormitoryAssignment.query.filter_by(
            dormitory_id=dormitory.id, status='active'
        ).all()
        
        for other_assignment in other_assignments:
            if other_assignment.student_profile_id != student.id:
                other_account = StudentAccount.query.filter_by(
                    student_profile_id=other_assignment.student_profile_id
                ).first()
                if other_account:
                    if other_account.balance >= per_person_cost and other_account.deduct_fee(
                        per_person_cost, 
                        f'{usage.billing_month} {usage.utility_type}费'
                    ):
                        pass
        
        usage.status = 'paid'
        usage.paid_at = datetime.utcnow()
        db.session.commit()
        
        return jsonify({'success': True, 'message': '缴费成功'})
    
    return jsonify({'success': False, 'message': '缴费失败'}), 500

@fee.route('/dorm-fee/<int:fee_id>/pay', methods=['POST'])
@login_required
def pay_dorm_fee(fee_id):
    if current_user.role != 'student' or not current_user.student_profile:
        return jsonify({'success': False, 'message': '只有学生可以缴费'}), 403
    
    fee_record = DormFeeRecord.query.get_or_404(fee_id)
    
    if fee_record.status == 'paid':
        return jsonify({'success': False, 'message': '该账单已缴费'}), 400
    
    if fee_record.student_profile_id != current_user.student_profile.id:
        return jsonify({'success': False, 'message': '您不能支付他人的账单'}), 403
    
    account = StudentAccount.query.filter_by(
        student_profile_id=current_user.student_profile.id
    ).first()
    
    if not account:
        return jsonify({'success': False, 'message': '账户不存在'}), 400
    
    if fee_record.status == 'frozen':
        if account.frozen_amount >= fee_record.fee_amount:
            if account.deduct_fee(fee_record.fee_amount, 
                                   f'{fee_record.billing_period} 住宿费', 
                                   from_frozen=True):
                fee_record.status = 'paid'
                fee_record.paid_at = datetime.utcnow()
                db.session.commit()
                return jsonify({'success': True, 'message': '缴费成功'})
    else:
        if account.available_balance >= fee_record.fee_amount:
            if account.deduct_fee(fee_record.fee_amount, 
                                   f'{fee_record.billing_period} 住宿费'):
                fee_record.status = 'paid'
                fee_record.paid_at = datetime.utcnow()
                db.session.commit()
                return jsonify({'success': True, 'message': '缴费成功'})
    
    return jsonify({'success': False, 'message': '账户余额不足'}), 400
