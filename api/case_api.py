from flask import Blueprint, request, jsonify
from datetime import datetime, date
from functools import wraps

from database import get_session
from models import CaseStatus, CaseType
from services import CaseService

case_bp = Blueprint('case', __name__, url_prefix='/api/cases')


def require_db_session(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        with get_session() as session:
            return f(session, *args, **kwargs)
    return decorated


@case_bp.route('', methods=['GET'])
@require_db_session
def get_cases(session):
    service = CaseService(session)
    
    keyword = request.args.get('keyword')
    case_type = request.args.get('case_type')
    status = request.args.get('status')
    judge_id = request.args.get('judge_id', type=int)
    assignee_id = request.args.get('assignee_id', type=int)
    
    start_date_str = request.args.get('start_date')
    end_date_str = request.args.get('end_date')
    
    page = request.args.get('page', 1, type=int)
    page_size = request.args.get('page_size', 20, type=int)
    
    case_type_enum = CaseType(case_type) if case_type else None
    status_enum = CaseStatus(status) if status else None
    
    start_date = date.fromisoformat(start_date_str) if start_date_str else None
    end_date = date.fromisoformat(end_date_str) if end_date_str else None
    
    result = service.search_cases(
        keyword=keyword,
        case_type=case_type_enum,
        status=status_enum,
        judge_id=judge_id,
        assignee_id=assignee_id,
        start_date=start_date,
        end_date=end_date,
        page=page,
        page_size=page_size
    )
    
    return jsonify({
        'success': True,
        'data': {
            'cases': [_case_to_dict(c) for c in result['cases']],
            'total': result['total'],
            'page': result['page'],
            'page_size': result['page_size'],
            'total_pages': result['total_pages']
        }
    })


@case_bp.route('/<int:case_id>', methods=['GET'])
@require_db_session
def get_case(session, case_id):
    service = CaseService(session)
    case = service.get_case_by_id(case_id)
    
    if not case:
        return jsonify({'success': False, 'message': '案件不存在'}), 404
    
    return jsonify({
        'success': True,
        'data': _case_to_dict(case)
    })


@case_bp.route('/number/<case_number>', methods=['GET'])
@require_db_session
def get_case_by_number(session, case_number):
    service = CaseService(session)
    case = service.get_case_by_number(case_number)
    
    if not case:
        return jsonify({'success': False, 'message': '案件不存在'}), 404
    
    return jsonify({
        'success': True,
        'data': _case_to_dict(case)
    })


@case_bp.route('', methods=['POST'])
@require_db_session
def create_case(session):
    service = CaseService(session)
    data = request.get_json()
    
    required_fields = ['title', 'case_type']
    for field in required_fields:
        if field not in data:
            return jsonify({'success': False, 'message': f'缺少必填字段: {field}'}), 400
    
    try:
        case_type = CaseType(data['case_type'])
    except ValueError:
        return jsonify({'success': False, 'message': '无效的案件类型'}), 400
    
    try:
        case = service.create_case(
            title=data['title'],
            case_type=case_type,
            plaintiff=data.get('plaintiff'),
            defendant=data.get('defendant'),
            third_party=data.get('third_party'),
            subject_matter=data.get('subject_matter'),
            claim_amount=data.get('claim_amount', 0),
            description=data.get('description'),
            judge_id=data.get('judge_id'),
            assignee_id=data.get('assignee_id'),
            filing_date=date.fromisoformat(data['filing_date']) if data.get('filing_date') else None
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '案件创建成功',
            'data': _case_to_dict(case)
        }), 201
        
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@case_bp.route('/<int:case_id>/assign', methods=['POST'])
@require_db_session
def assign_case(session, case_id):
    service = CaseService(session)
    data = request.get_json()
    
    judge_id = data.get('judge_id')
    assignee_id = data.get('assignee_id')
    changed_by = data.get('changed_by')
    
    if not judge_id:
        return jsonify({'success': False, 'message': '缺少法官ID'}), 400
    
    try:
        case = service.assign_case(
            case_id=case_id,
            judge_id=judge_id,
            assignee_id=assignee_id,
            changed_by=changed_by
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '案件分案成功',
            'data': _case_to_dict(case)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 404


@case_bp.route('/<int:case_id>/start-hearing', methods=['POST'])
@require_db_session
def start_hearing(session, case_id):
    service = CaseService(session)
    data = request.get_json()
    
    hearing_date_str = data.get('hearing_date')
    changed_by = data.get('changed_by')
    
    hearing_date = None
    if hearing_date_str:
        try:
            hearing_date = datetime.fromisoformat(hearing_date_str)
        except ValueError:
            return jsonify({'success': False, 'message': '无效的日期格式'}), 400
    
    try:
        case = service.start_hearing(
            case_id=case_id,
            hearing_date=hearing_date,
            changed_by=changed_by
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '案件开始审理',
            'data': _case_to_dict(case)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 404


@case_bp.route('/<int:case_id>/pause', methods=['POST'])
@require_db_session
def pause_case(session, case_id):
    service = CaseService(session)
    data = request.get_json()
    
    reason = data.get('reason')
    changed_by = data.get('changed_by')
    
    try:
        case = service.pause_case(
            case_id=case_id,
            reason=reason,
            changed_by=changed_by
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '案件已中止',
            'data': _case_to_dict(case)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 404


@case_bp.route('/<int:case_id>/close', methods=['POST'])
@require_db_session
def close_case(session, case_id):
    service = CaseService(session)
    data = request.get_json()
    
    close_reason = data.get('close_reason')
    changed_by = data.get('changed_by')
    
    try:
        case = service.close_case(
            case_id=case_id,
            close_reason=close_reason,
            changed_by=changed_by
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '案件已结案',
            'data': _case_to_dict(case)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 404


@case_bp.route('/<int:case_id>/archive', methods=['POST'])
@require_db_session
def archive_case(session, case_id):
    service = CaseService(session)
    data = request.get_json()
    
    changed_by = data.get('changed_by')
    
    try:
        case = service.archive_case(
            case_id=case_id,
            changed_by=changed_by
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '案件已归档',
            'data': _case_to_dict(case)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@case_bp.route('/<int:case_id>/history', methods=['GET'])
@require_db_session
def get_status_history(session, case_id):
    service = CaseService(session)
    
    try:
        history = service.get_status_history(case_id)
        
        return jsonify({
            'success': True,
            'data': [_history_to_dict(h) for h in history]
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 404


@case_bp.route('/approaching-deadline', methods=['GET'])
@require_db_session
def get_approaching_deadline(session):
    service = CaseService(session)
    
    days_before = request.args.get('days_before', 7, type=int)
    
    cases = service.get_cases_approaching_deadline(days_before=days_before)
    
    return jsonify({
        'success': True,
        'data': [_case_to_dict(c) for c in cases]
    })


@case_bp.route('/overdue', methods=['GET'])
@require_db_session
def get_overdue_cases(session):
    service = CaseService(session)
    
    cases = service.get_overdue_cases()
    
    return jsonify({
        'success': True,
        'data': [_case_to_dict(c) for c in cases]
    })


def _case_to_dict(case):
    return {
        'id': case.id,
        'case_number': case.case_number,
        'title': case.title,
        'case_type': case.case_type.value if case.case_type else None,
        'status': case.status.value if case.status else None,
        'plaintiff': case.plaintiff,
        'defendant': case.defendant,
        'third_party': case.third_party,
        'subject_matter': case.subject_matter,
        'claim_amount': case.claim_amount,
        'judge_id': case.judge_id,
        'assignee_id': case.assignee_id,
        'filing_date': case.filing_date.isoformat() if case.filing_date else None,
        'hearing_date': case.hearing_date.isoformat() if case.hearing_date else None,
        'deadline': case.deadline.isoformat() if case.deadline else None,
        'description': case.description,
        'notes': case.notes,
        'created_at': case.created_at.isoformat() if case.created_at else None,
        'updated_at': case.updated_at.isoformat() if case.updated_at else None
    }


def _history_to_dict(history):
    return {
        'id': history.id,
        'case_id': history.case_id,
        'from_status': history.from_status.value if history.from_status else None,
        'to_status': history.to_status.value if history.to_status else None,
        'changed_by': history.changed_by,
        'change_reason': history.change_reason,
        'created_at': history.created_at.isoformat() if history.created_at else None
    }
