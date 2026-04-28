from flask import Blueprint, request, jsonify
from datetime import datetime
from functools import wraps

from database import get_session
from models import AchievementType, AchievementStatus
from services import AchievementService

achievement_bp = Blueprint('achievement', __name__, url_prefix='/api/achievements')


def require_db_session(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        with get_session() as session:
            return f(session, *args, **kwargs)
    return decorated


@achievement_bp.route('', methods=['GET'])
@require_db_session
def search_achievements(session):
    service = AchievementService(session)
    
    keyword = request.args.get('keyword')
    achievement_type_str = request.args.get('achievement_type')
    status_str = request.args.get('status')
    submitter_id = request.args.get('submitter_id', type=int)
    start_date_str = request.args.get('start_date')
    end_date_str = request.args.get('end_date')
    page = request.args.get('page', 1, type=int)
    page_size = request.args.get('page_size', 20, type=int)
    
    achievement_type = AchievementType(achievement_type_str) if achievement_type_str else None
    status = AchievementStatus(status_str) if status_str else None
    
    start_date = None
    if start_date_str:
        try:
            start_date = datetime.fromisoformat(start_date_str)
        except ValueError:
            pass
    
    end_date = None
    if end_date_str:
        try:
            end_date = datetime.fromisoformat(end_date_str)
        except ValueError:
            pass
    
    result = service.search_achievements(
        keyword=keyword,
        achievement_type=achievement_type,
        status=status,
        submitter_id=submitter_id,
        start_date=start_date,
        end_date=end_date,
        page=page,
        page_size=page_size
    )
    
    return jsonify({
        'success': True,
        'data': {
            'achievements': [_achievement_to_dict(a) for a in result['achievements']],
            'total': result['total'],
            'page': result['page'],
            'page_size': result['page_size'],
            'total_pages': result['total_pages']
        }
    })


@achievement_bp.route('/<int:achievement_id>', methods=['GET'])
@require_db_session
def get_achievement(session, achievement_id):
    service = AchievementService(session)
    achievement = service.get_achievement_by_id(achievement_id)
    
    if not achievement:
        return jsonify({'success': False, 'message': '司法成果不存在'}), 404
    
    return jsonify({
        'success': True,
        'data': _achievement_to_dict(achievement)
    })


@achievement_bp.route('', methods=['POST'])
@require_db_session
def create_achievement(session):
    service = AchievementService(session)
    data = request.get_json()
    
    required_fields = ['title', 'achievement_type', 'content', 'submitter_id']
    for field in required_fields:
        if field not in data:
            return jsonify({'success': False, 'message': f'缺少必填字段: {field}'}), 400
    
    try:
        achievement_type = AchievementType(data['achievement_type'])
    except ValueError:
        return jsonify({'success': False, 'message': '无效的成果类型'}), 400
    
    try:
        achievement = service.create_achievement(
            title=data['title'],
            achievement_type=achievement_type,
            content=data['content'],
            submitter_id=data['submitter_id'],
            case_id=data.get('case_id'),
            keywords=data.get('keywords')
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '司法成果创建成功',
            'data': _achievement_to_dict(achievement)
        }), 201
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@achievement_bp.route('/<int:achievement_id>/submit', methods=['POST'])
@require_db_session
def submit_achievement(session, achievement_id):
    service = AchievementService(session)
    data = request.get_json()
    
    submitter_id = data.get('submitter_id')
    
    try:
        achievement = service.submit_achievement(
            achievement_id=achievement_id,
            submitter_id=submitter_id
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '提交成功，已完成查重检测',
            'data': _achievement_to_dict(achievement)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@achievement_bp.route('/<int:achievement_id>/check-plagiarism', methods=['POST'])
@require_db_session
def check_plagiarism(session, achievement_id):
    service = AchievementService(session)
    
    try:
        result = service.check_plagiarism(achievement_id)
        
        return jsonify({
            'success': True,
            'data': result
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 404


@achievement_bp.route('/<int:achievement_id>/start-review', methods=['POST'])
@require_db_session
def start_review(session, achievement_id):
    service = AchievementService(session)
    data = request.get_json()
    
    reviewer_id = data.get('reviewer_id')
    if not reviewer_id:
        return jsonify({'success': False, 'message': '缺少审核人ID'}), 400
    
    try:
        achievement = service.start_review(
            achievement_id=achievement_id,
            reviewer_id=reviewer_id
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '开始审核',
            'data': _achievement_to_dict(achievement)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@achievement_bp.route('/<int:achievement_id>/approve', methods=['POST'])
@require_db_session
def approve_achievement(session, achievement_id):
    service = AchievementService(session)
    data = request.get_json()
    
    reviewer_id = data.get('reviewer_id')
    comments = data.get('comments')
    
    if not reviewer_id:
        return jsonify({'success': False, 'message': '缺少审核人ID'}), 400
    
    try:
        achievement = service.approve_achievement(
            achievement_id=achievement_id,
            reviewer_id=reviewer_id,
            comments=comments
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '审核通过',
            'data': _achievement_to_dict(achievement)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@achievement_bp.route('/<int:achievement_id>/reject', methods=['POST'])
@require_db_session
def reject_achievement(session, achievement_id):
    service = AchievementService(session)
    data = request.get_json()
    
    reviewer_id = data.get('reviewer_id')
    comments = data.get('comments')
    
    if not reviewer_id:
        return jsonify({'success': False, 'message': '缺少审核人ID'}), 400
    
    try:
        achievement = service.reject_achievement(
            achievement_id=achievement_id,
            reviewer_id=reviewer_id,
            comments=comments
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '审核驳回',
            'data': _achievement_to_dict(achievement)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@achievement_bp.route('/submitter/<int:submitter_id>', methods=['GET'])
@require_db_session
def get_achievements_by_submitter(session, submitter_id):
    service = AchievementService(session)
    
    status_str = request.args.get('status')
    status = AchievementStatus(status_str) if status_str else None
    
    achievements = service.get_achievements_by_submitter(
        submitter_id=submitter_id,
        status=status
    )
    
    return jsonify({
        'success': True,
        'data': [_achievement_to_dict(a) for a in achievements]
    })


@achievement_bp.route('/for-review', methods=['GET'])
@require_db_session
def get_achievements_for_review(session):
    service = AchievementService(session)
    
    reviewer_id = request.args.get('reviewer_id', type=int)
    include_plagiarized = request.args.get('include_plagiarized', 'false').lower() == 'true'
    
    achievements = service.get_achievements_for_review(
        reviewer_id=reviewer_id,
        include_plagiarized=include_plagiarized
    )
    
    return jsonify({
        'success': True,
        'data': [_achievement_to_dict(a) for a in achievements]
    })


@achievement_bp.route('/approved', methods=['GET'])
@require_db_session
def get_approved_achievements(session):
    service = AchievementService(session)
    
    achievement_type_str = request.args.get('achievement_type')
    submitter_id = request.args.get('submitter_id', type=int)
    keyword = request.args.get('keyword')
    
    achievement_type = AchievementType(achievement_type_str) if achievement_type_str else None
    
    achievements = service.get_approved_achievements(
        achievement_type=achievement_type,
        submitter_id=submitter_id,
        keyword=keyword
    )
    
    return jsonify({
        'success': True,
        'data': [_achievement_to_dict(a) for a in achievements]
    })


@achievement_bp.route('/<int:achievement_id>', methods=['PUT'])
@require_db_session
def update_achievement(session, achievement_id):
    service = AchievementService(session)
    data = request.get_json()
    
    try:
        achievement = service.update_achievement(
            achievement_id=achievement_id,
            title=data.get('title'),
            content=data.get('content'),
            keywords=data.get('keywords')
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '更新成功',
            'data': _achievement_to_dict(achievement)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@achievement_bp.route('/<int:achievement_id>', methods=['DELETE'])
@require_db_session
def delete_achievement(session, achievement_id):
    service = AchievementService(session)
    
    try:
        success = service.delete_achievement(achievement_id)
        
        if success:
            session.commit()
            return jsonify({
                'success': True,
                'message': '删除成功'
            })
        else:
            return jsonify({
                'success': False,
                'message': '成果不存在'
            }), 404
            
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@achievement_bp.route('/statistics', methods=['GET'])
@require_db_session
def get_statistics(session):
    service = AchievementService(session)
    
    stats = service.get_statistics()
    
    return jsonify({
        'success': True,
        'data': stats
    })


def _achievement_to_dict(achievement):
    return {
        'id': achievement.id,
        'title': achievement.title,
        'achievement_type': achievement.achievement_type.value if achievement.achievement_type else None,
        'content': achievement.content,
        'submitter_id': achievement.submitter_id,
        'case_id': achievement.case_id,
        'plagiarism_score': achievement.plagiarism_score,
        'is_plagiarized': achievement.is_plagiarized,
        'plagiarism_check_date': achievement.plagiarism_check_date.isoformat() if achievement.plagiarism_check_date else None,
        'status': achievement.status.value if achievement.status else None,
        'reviewer_id': achievement.reviewer_id,
        'review_comments': achievement.review_comments,
        'review_date': achievement.review_date.isoformat() if achievement.review_date else None,
        'keywords': achievement.keywords,
        'created_at': achievement.created_at.isoformat() if achievement.created_at else None,
        'updated_at': achievement.updated_at.isoformat() if achievement.updated_at else None
    }
