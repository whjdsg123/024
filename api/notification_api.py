from flask import Blueprint, request, jsonify
from datetime import datetime
from functools import wraps

from database import get_session
from models import MessageType, TodoStatus
from services import NotificationService

notification_bp = Blueprint('notification', __name__, url_prefix='/api/notifications')


def require_db_session(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        with get_session() as session:
            return f(session, *args, **kwargs)
    return decorated


@notification_bp.route('/messages', methods=['GET'])
@require_db_session
def get_user_messages(session):
    service = NotificationService(session)
    
    user_id = request.args.get('user_id', type=int)
    if not user_id:
        return jsonify({'success': False, 'message': '缺少用户ID'}), 400
    
    is_read_str = request.args.get('is_read')
    message_type_str = request.args.get('message_type')
    include_archived = request.args.get('include_archived', 'false').lower() == 'true'
    page = request.args.get('page', 1, type=int)
    page_size = request.args.get('page_size', 20, type=int)
    
    is_read = is_read_str.lower() == 'true' if is_read_str else None
    message_type = MessageType(message_type_str) if message_type_str else None
    
    result = service.get_user_messages(
        user_id=user_id,
        is_read=is_read,
        message_type=message_type,
        include_archived=include_archived,
        page=page,
        page_size=page_size
    )
    
    return jsonify({
        'success': True,
        'data': {
            'messages': [_message_to_dict(m) for m in result['messages']],
            'total': result['total'],
            'page': result['page'],
            'page_size': result['page_size'],
            'total_pages': result['total_pages'],
            'unread_count': result['unread_count']
        }
    })


@notification_bp.route('/messages/<int:message_id>', methods=['GET'])
@require_db_session
def get_message(session, message_id):
    service = NotificationService(session)
    
    message = service.get_message_by_id(message_id)
    if not message:
        return jsonify({'success': False, 'message': '消息不存在'}), 404
    
    return jsonify({
        'success': True,
        'data': _message_to_dict(message)
    })


@notification_bp.route('/messages/<int:message_id>/read', methods=['POST'])
@require_db_session
def mark_message_as_read(session, message_id):
    service = NotificationService(session)
    data = request.get_json()
    
    user_id = data.get('user_id')
    if not user_id:
        return jsonify({'success': False, 'message': '缺少用户ID'}), 400
    
    message = service.mark_message_as_read(message_id, user_id)
    
    if message:
        session.commit()
        return jsonify({
            'success': True,
            'message': '已标记为已读',
            'data': _message_to_dict(message)
        })
    else:
        return jsonify({'success': False, 'message': '消息不存在或无权限'}), 404


@notification_bp.route('/messages/read-all', methods=['POST'])
@require_db_session
def mark_all_messages_as_read(session):
    service = NotificationService(session)
    data = request.get_json()
    
    user_id = data.get('user_id')
    if not user_id:
        return jsonify({'success': False, 'message': '缺少用户ID'}), 400
    
    count = service.mark_all_messages_as_read(user_id)
    session.commit()
    
    return jsonify({
        'success': True,
        'message': f'已标记 {count} 条消息为已读',
        'data': {'marked_count': count}
    })


@notification_bp.route('/messages/<int:message_id>/archive', methods=['POST'])
@require_db_session
def archive_message(session, message_id):
    service = NotificationService(session)
    data = request.get_json()
    
    user_id = data.get('user_id')
    if not user_id:
        return jsonify({'success': False, 'message': '缺少用户ID'}), 400
    
    success = service.archive_message(message_id, user_id)
    
    if success:
        session.commit()
        return jsonify({
            'success': True,
            'message': '消息已归档'
        })
    else:
        return jsonify({'success': False, 'message': '消息不存在或无权限'}), 404


@notification_bp.route('/messages/unread-count', methods=['GET'])
@require_db_session
def get_unread_count(session):
    service = NotificationService(session)
    
    user_id = request.args.get('user_id', type=int)
    if not user_id:
        return jsonify({'success': False, 'message': '缺少用户ID'}), 400
    
    count = service.get_unread_count(user_id)
    
    return jsonify({
        'success': True,
        'data': {
            'user_id': user_id,
            'unread_count': count
        }
    })


@notification_bp.route('/messages', methods=['POST'])
@require_db_session
def create_message(session):
    service = NotificationService(session)
    data = request.get_json()
    
    required_fields = ['recipient_id', 'subject', 'content']
    for field in required_fields:
        if field not in data:
            return jsonify({'success': False, 'message': f'缺少必填字段: {field}'}), 400
    
    message_type_str = data.get('message_type', 'system')
    try:
        message_type = MessageType(message_type_str)
    except ValueError:
        message_type = MessageType.SYSTEM
    
    send_email = data.get('send_email', True)
    
    try:
        message = service.create_message(
            recipient_id=data['recipient_id'],
            subject=data['subject'],
            content=data['content'],
            message_type=message_type,
            sender_id=data.get('sender_id'),
            related_case_id=data.get('related_case_id'),
            related_todo_id=data.get('related_todo_id'),
            send_email=send_email
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '消息发送成功',
            'data': _message_to_dict(message)
        }), 201
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@notification_bp.route('/todos', methods=['GET'])
@require_db_session
def get_user_todos(session):
    service = NotificationService(session)
    
    user_id = request.args.get('user_id', type=int)
    if not user_id:
        return jsonify({'success': False, 'message': '缺少用户ID'}), 400
    
    status_str = request.args.get('status')
    priority = request.args.get('priority')
    include_completed = request.args.get('include_completed', 'false').lower() == 'true'
    page = request.args.get('page', 1, type=int)
    page_size = request.args.get('page_size', 20, type=int)
    
    status = TodoStatus(status_str) if status_str else None
    
    result = service.get_user_todos(
        user_id=user_id,
        status=status,
        priority=priority,
        include_completed=include_completed,
        page=page,
        page_size=page_size
    )
    
    return jsonify({
        'success': True,
        'data': {
            'todos': [_todo_to_dict(t) for t in result['todos']],
            'total': result['total'],
            'page': result['page'],
            'page_size': result['page_size'],
            'total_pages': result['total_pages'],
            'pending_count': result['pending_count']
        }
    })


@notification_bp.route('/todos/<int:todo_id>', methods=['GET'])
@require_db_session
def get_todo(session, todo_id):
    service = NotificationService(session)
    
    todo = service.get_todo_by_id(todo_id)
    if not todo:
        return jsonify({'success': False, 'message': '待办事项不存在'}), 404
    
    return jsonify({
        'success': True,
        'data': _todo_to_dict(todo)
    })


@notification_bp.route('/todos', methods=['POST'])
@require_db_session
def create_todo(session):
    service = NotificationService(session)
    data = request.get_json()
    
    required_fields = ['user_id', 'title']
    for field in required_fields:
        if field not in data:
            return jsonify({'success': False, 'message': f'缺少必填字段: {field}'}), 400
    
    due_date_str = data.get('due_date')
    due_date = None
    if due_date_str:
        try:
            due_date = datetime.fromisoformat(due_date_str)
        except ValueError:
            return jsonify({'success': False, 'message': '无效的日期时间格式'}), 400
    
    try:
        todo = service.create_todo(
            user_id=data['user_id'],
            title=data['title'],
            description=data.get('description'),
            priority=data.get('priority', 'medium'),
            due_date=due_date,
            reminder_days=data.get('reminder_days', 1),
            related_case_id=data.get('related_case_id'),
            creator_id=data.get('creator_id')
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '待办事项创建成功',
            'data': _todo_to_dict(todo)
        }), 201
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@notification_bp.route('/todos/<int:todo_id>/complete', methods=['POST'])
@require_db_session
def complete_todo(session, todo_id):
    service = NotificationService(session)
    data = request.get_json()
    
    user_id = data.get('user_id')
    completer_id = data.get('completer_id')
    
    if not user_id:
        return jsonify({'success': False, 'message': '缺少用户ID'}), 400
    
    todo = service.complete_todo(
        todo_id=todo_id,
        user_id=user_id,
        completer_id=completer_id
    )
    
    if todo:
        session.commit()
        return jsonify({
            'success': True,
            'message': '待办事项已完成',
            'data': _todo_to_dict(todo)
        })
    else:
        return jsonify({'success': False, 'message': '待办事项不存在或状态不正确'}), 404


@notification_bp.route('/todos/pending-count', methods=['GET'])
@require_db_session
def get_pending_todo_count(session):
    service = NotificationService(session)
    
    user_id = request.args.get('user_id', type=int)
    if not user_id:
        return jsonify({'success': False, 'message': '缺少用户ID'}), 400
    
    count = service.get_pending_todo_count(user_id)
    
    return jsonify({
        'success': True,
        'data': {
            'user_id': user_id,
            'pending_count': count
        }
    })


@notification_bp.route('/run-scheduled', methods=['POST'])
@require_db_session
def run_scheduled_notifications(session):
    service = NotificationService(session)
    
    results = service.run_scheduled_notifications()
    session.commit()
    
    return jsonify({
        'success': True,
        'message': '定时通知任务执行完成',
        'data': results
    })


def _message_to_dict(message):
    return {
        'id': message.id,
        'sender_id': message.sender_id,
        'recipient_id': message.recipient_id,
        'message_type': message.message_type.value if message.message_type else None,
        'subject': message.subject,
        'content': message.content,
        'is_read': message.is_read,
        'read_at': message.read_at.isoformat() if message.read_at else None,
        'is_archived': message.is_archived,
        'related_case_id': message.related_case_id,
        'related_todo_id': message.related_todo_id,
        'created_at': message.created_at.isoformat() if message.created_at else None
    }


def _todo_to_dict(todo):
    return {
        'id': todo.id,
        'user_id': todo.user_id,
        'title': todo.title,
        'description': todo.description,
        'priority': todo.priority,
        'status': todo.status.value if todo.status else None,
        'due_date': todo.due_date.isoformat() if todo.due_date else None,
        'reminder_days': todo.reminder_days,
        'related_case_id': todo.related_case_id,
        'completed_at': todo.completed_at.isoformat() if todo.completed_at else None,
        'completed_by': todo.completed_by,
        'created_at': todo.created_at.isoformat() if todo.created_at else None,
        'updated_at': todo.updated_at.isoformat() if todo.updated_at else None
    }
