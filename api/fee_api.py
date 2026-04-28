from flask import Blueprint, request, jsonify
from datetime import date
from functools import wraps

from database import get_session
from models import FeeStatus
from services import FeeService

fee_bp = Blueprint('fee', __name__, url_prefix='/api/fees')


def require_db_session(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        with get_session() as session:
            return f(session, *args, **kwargs)
    return decorated


@fee_bp.route('/calculate', methods=['POST'])
def calculate_fee():
    data = request.get_json()
    
    claim_amount = data.get('claim_amount', 0)
    fee_type = data.get('fee_type', '财产案件')
    
    service = FeeService(None)
    estimated_amount = service.calculate_fee(claim_amount, fee_type)
    
    return jsonify({
        'success': True,
        'data': {
            'claim_amount': claim_amount,
            'fee_type': fee_type,
            'estimated_amount': estimated_amount
        }
    })


@fee_bp.route('', methods=['POST'])
@require_db_session
def create_fee(session):
    service = FeeService(session)
    data = request.get_json()
    
    case_id = data.get('case_id')
    if not case_id:
        return jsonify({'success': False, 'message': '缺少案件ID'}), 400
    
    try:
        fee = service.create_fee(
            case_id=case_id,
            fee_type=data.get('fee_type', '财产案件'),
            claim_amount=data.get('claim_amount', 0),
            estimated_amount=data.get('estimated_amount')
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '诉讼费记录创建成功',
            'data': _fee_to_dict(fee)
        }), 201
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@fee_bp.route('/<int:fee_id>', methods=['GET'])
@require_db_session
def get_fee(session, fee_id):
    service = FeeService(session)
    fee = service.get_fee_by_id(fee_id)
    
    if not fee:
        return jsonify({'success': False, 'message': '诉讼费记录不存在'}), 404
    
    return jsonify({
        'success': True,
        'data': _fee_to_dict(fee)
    })


@fee_bp.route('/case/<int:case_id>', methods=['GET'])
@require_db_session
def get_fees_by_case(session, case_id):
    service = FeeService(session)
    fees = service.get_fees_by_case(case_id)
    
    return jsonify({
        'success': True,
        'data': [_fee_to_dict(f) for f in fees]
    })


@fee_bp.route('/<int:fee_id>/pay', methods=['POST'])
@require_db_session
def pay_fee(session, fee_id):
    service = FeeService(session)
    data = request.get_json()
    
    amount = data.get('amount')
    if amount is None or amount <= 0:
        return jsonify({'success': False, 'message': '请输入有效的缴费金额'}), 400
    
    payer_id = data.get('payer_id')
    payment_date_str = data.get('payment_date')
    
    payment_date = None
    if payment_date_str:
        try:
            payment_date = date.fromisoformat(payment_date_str)
        except ValueError:
            return jsonify({'success': False, 'message': '无效的日期格式'}), 400
    
    try:
        fee = service.pay_fee(
            fee_id=fee_id,
            amount=amount,
            payer_id=payer_id,
            payment_date=payment_date
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '缴费成功',
            'data': _fee_to_dict(fee)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@fee_bp.route('/<int:fee_id>/refund', methods=['POST'])
@require_db_session
def request_refund(session, fee_id):
    service = FeeService(session)
    data = request.get_json()
    
    amount = data.get('amount')
    if amount is None or amount <= 0:
        return jsonify({'success': False, 'message': '请输入有效的退费金额'}), 400
    
    reason = data.get('reason')
    operator_id = data.get('operator_id')
    
    try:
        fee = service.request_refund(
            fee_id=fee_id,
            amount=amount,
            reason=reason,
            operator_id=operator_id
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '退费成功',
            'data': _fee_to_dict(fee)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@fee_bp.route('/<int:fee_id>/check-overpayment', methods=['GET'])
@require_db_session
def check_overpayment(session, fee_id):
    service = FeeService(session)
    
    is_overpaid = service.check_overpayment(fee_id)
    
    return jsonify({
        'success': True,
        'data': {
            'fee_id': fee_id,
            'is_overpaid': is_overpaid
        }
    })


@fee_bp.route('/overpaid', methods=['GET'])
@require_db_session
def get_overpaid_fees(session):
    service = FeeService(session)
    
    fees = service.get_overpaid_fees()
    
    return jsonify({
        'success': True,
        'data': [_fee_to_dict(f) for f in fees]
    })


@fee_bp.route('/<int:fee_id>/history', methods=['GET'])
@require_db_session
def get_fee_history(session, fee_id):
    service = FeeService(session)
    
    history = service.get_fee_history(fee_id)
    
    return jsonify({
        'success': True,
        'data': [_history_to_dict(h) for h in history]
    })


@fee_bp.route('/case/<int:case_id>/summary', methods=['GET'])
@require_db_session
def get_case_fee_summary(session, case_id):
    service = FeeService(session)
    
    summary = service.get_case_fee_summary(case_id)
    
    return jsonify({
        'success': True,
        'data': summary
    })


@fee_bp.route('/<int:fee_id>/status', methods=['PUT'])
@require_db_session
def update_fee_status(session, fee_id):
    service = FeeService(session)
    data = request.get_json()
    
    status_str = data.get('status')
    if not status_str:
        return jsonify({'success': False, 'message': '缺少状态参数'}), 400
    
    try:
        status = FeeStatus(status_str)
    except ValueError:
        return jsonify({'success': False, 'message': '无效的状态值'}), 400
    
    operator_id = data.get('operator_id')
    
    try:
        fee = service.update_fee_status(
            fee_id=fee_id,
            new_status=status,
            operator_id=operator_id
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '状态更新成功',
            'data': _fee_to_dict(fee)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 404


@fee_bp.route('', methods=['GET'])
@require_db_session
def search_fees(session):
    service = FeeService(session)
    
    case_id = request.args.get('case_id', type=int)
    status_str = request.args.get('status')
    start_date_str = request.args.get('start_date')
    end_date_str = request.args.get('end_date')
    page = request.args.get('page', 1, type=int)
    page_size = request.args.get('page_size', 20, type=int)
    
    status = FeeStatus(status_str) if status_str else None
    start_date = date.fromisoformat(start_date_str) if start_date_str else None
    end_date = date.fromisoformat(end_date_str) if end_date_str else None
    
    result = service.search_fees(
        case_id=case_id,
        status=status,
        start_date=start_date,
        end_date=end_date,
        page=page,
        page_size=page_size
    )
    
    return jsonify({
        'success': True,
        'data': {
            'fees': [_fee_to_dict(f) for f in result['fees']],
            'total': result['total'],
            'page': result['page'],
            'page_size': result['page_size'],
            'total_pages': result['total_pages']
        }
    })


def _fee_to_dict(fee):
    return {
        'id': fee.id,
        'case_id': fee.case_id,
        'fee_type': fee.fee_type,
        'estimated_amount': fee.estimated_amount,
        'frozen_amount': fee.frozen_amount,
        'paid_amount': fee.paid_amount,
        'refunded_amount': fee.refunded_amount,
        'remaining_amount': fee.remaining_amount,
        'status': fee.status.value if fee.status else None,
        'payer_id': fee.payer_id,
        'payment_date': fee.payment_date.isoformat() if fee.payment_date else None,
        'refund_date': fee.refund_date.isoformat() if fee.refund_date else None,
        'notes': fee.notes,
        'created_at': fee.created_at.isoformat() if fee.created_at else None,
        'updated_at': fee.updated_at.isoformat() if fee.updated_at else None
    }


def _history_to_dict(history):
    return {
        'id': history.id,
        'fee_id': history.fee_id,
        'action': history.action,
        'amount': history.amount,
        'previous_remaining': history.previous_remaining,
        'new_remaining': history.new_remaining,
        'operator_id': history.operator_id,
        'notes': history.notes,
        'created_at': history.created_at.isoformat() if history.created_at else None
    }
