from flask import Blueprint, request, jsonify
from datetime import datetime, date, time
from functools import wraps

from database import get_session
from models import RoomType, ReservationStatus
from services import ReservationService

reservation_bp = Blueprint('reservation', __name__, url_prefix='/api/reservations')


def require_db_session(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        with get_session() as session:
            return f(session, *args, **kwargs)
    return decorated


@reservation_bp.route('/rooms', methods=['GET'])
@require_db_session
def get_all_rooms(session):
    service = ReservationService(session)
    
    room_type_str = request.args.get('room_type')
    is_active_str = request.args.get('is_active')
    
    room_type = RoomType(room_type_str) if room_type_str else None
    is_active = is_active_str.lower() == 'true' if is_active_str else None
    
    rooms = service.get_all_rooms(
        room_type=room_type,
        is_active=is_active
    )
    
    return jsonify({
        'success': True,
        'data': [_room_to_dict(r) for r in rooms]
    })


@reservation_bp.route('/rooms/<int:room_id>', methods=['GET'])
@require_db_session
def get_room(session, room_id):
    service = ReservationService(session)
    room = service.get_room_by_id(room_id)
    
    if not room:
        return jsonify({'success': False, 'message': '房间不存在'}), 404
    
    return jsonify({
        'success': True,
        'data': _room_to_dict(room)
    })


@reservation_bp.route('/rooms', methods=['POST'])
@require_db_session
def create_room(session):
    service = ReservationService(session)
    data = request.get_json()
    
    required_fields = ['name', 'room_type']
    for field in required_fields:
        if field not in data:
            return jsonify({'success': False, 'message': f'缺少必填字段: {field}'}), 400
    
    try:
        room_type = RoomType(data['room_type'])
    except ValueError:
        return jsonify({'success': False, 'message': '无效的房间类型'}), 400
    
    try:
        room = service.create_room(
            name=data['name'],
            room_type=room_type,
            capacity=data.get('capacity', 0),
            location=data.get('location'),
            is_tech_enabled=data.get('is_tech_enabled', False),
            description=data.get('description')
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '房间创建成功',
            'data': _room_to_dict(room)
        }), 201
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@reservation_bp.route('/rooms/<int:room_id>', methods=['PUT'])
@require_db_session
def update_room(session, room_id):
    service = ReservationService(session)
    data = request.get_json()
    
    try:
        room = service.update_room(
            room_id=room_id,
            name=data.get('name'),
            capacity=data.get('capacity'),
            location=data.get('location'),
            is_tech_enabled=data.get('is_tech_enabled'),
            description=data.get('description')
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '房间更新成功',
            'data': _room_to_dict(room)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 404


@reservation_bp.route('/rooms/<int:room_id>/deactivate', methods=['POST'])
@require_db_session
def deactivate_room(session, room_id):
    service = ReservationService(session)
    
    try:
        room = service.deactivate_room(room_id)
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '房间已停用，相关预约已取消',
            'data': _room_to_dict(room)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 404


@reservation_bp.route('/rooms/available', methods=['GET'])
@require_db_session
def get_available_rooms(session):
    service = ReservationService(session)
    
    start_time_str = request.args.get('start_time')
    end_time_str = request.args.get('end_time')
    room_type_str = request.args.get('room_type')
    capacity = request.args.get('capacity', 0, type=int)
    
    if not start_time_str or not end_time_str:
        return jsonify({'success': False, 'message': '请提供开始时间和结束时间'}), 400
    
    try:
        start_time = datetime.fromisoformat(start_time_str)
        end_time = datetime.fromisoformat(end_time_str)
    except ValueError:
        return jsonify({'success': False, 'message': '无效的日期时间格式'}), 400
    
    room_type = RoomType(room_type_str) if room_type_str else None
    
    try:
        rooms = service.get_available_rooms(
            start_time=start_time,
            end_time=end_time,
            room_type=room_type,
            capacity=capacity
        )
        
        return jsonify({
            'success': True,
            'data': [_room_to_dict(r) for r in rooms]
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@reservation_bp.route('', methods=['POST'])
@require_db_session
def create_reservation(session):
    service = ReservationService(session)
    data = request.get_json()
    
    required_fields = ['room_id', 'user_id', 'start_time', 'end_time']
    for field in required_fields:
        if field not in data:
            return jsonify({'success': False, 'message': f'缺少必填字段: {field}'}), 400
    
    try:
        start_time = datetime.fromisoformat(data['start_time'])
        end_time = datetime.fromisoformat(data['end_time'])
    except ValueError:
        return jsonify({'success': False, 'message': '无效的日期时间格式'}), 400
    
    check_permissions = data.get('check_permissions', True)
    
    try:
        reservation = service.create_reservation(
            room_id=data['room_id'],
            user_id=data['user_id'],
            start_time=start_time,
            end_time=end_time,
            purpose=data.get('purpose'),
            participants=data.get('participants'),
            case_id=data.get('case_id'),
            check_permissions=check_permissions
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '预约创建成功',
            'data': _reservation_to_dict(reservation)
        }), 201
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@reservation_bp.route('/<int:reservation_id>', methods=['GET'])
@require_db_session
def get_reservation(session, reservation_id):
    service = ReservationService(session)
    reservation = service.get_reservation_by_id(reservation_id)
    
    if not reservation:
        return jsonify({'success': False, 'message': '预约不存在'}), 404
    
    return jsonify({
        'success': True,
        'data': _reservation_to_dict(reservation)
    })


@reservation_bp.route('/<int:reservation_id>/confirm', methods=['POST'])
@require_db_session
def confirm_reservation(session, reservation_id):
    service = ReservationService(session)
    data = request.get_json()
    
    confirmer_id = data.get('confirmer_id')
    
    try:
        reservation = service.confirm_reservation(
            reservation_id=reservation_id,
            confirmer_id=confirmer_id
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '预约已确认',
            'data': _reservation_to_dict(reservation)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@reservation_bp.route('/<int:reservation_id>/check-in', methods=['POST'])
@require_db_session
def check_in(session, reservation_id):
    service = ReservationService(session)
    data = request.get_json()
    
    check_in_time_str = data.get('check_in_time')
    check_in_time = None
    if check_in_time_str:
        try:
            check_in_time = datetime.fromisoformat(check_in_time_str)
        except ValueError:
            return jsonify({'success': False, 'message': '无效的日期时间格式'}), 400
    
    try:
        reservation = service.check_in(
            reservation_id=reservation_id,
            check_in_time=check_in_time
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '签到成功',
            'data': _reservation_to_dict(reservation)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@reservation_bp.route('/<int:reservation_id>/check-out', methods=['POST'])
@require_db_session
def check_out(session, reservation_id):
    service = ReservationService(session)
    data = request.get_json()
    
    check_out_time_str = data.get('check_out_time')
    check_out_time = None
    if check_out_time_str:
        try:
            check_out_time = datetime.fromisoformat(check_out_time_str)
        except ValueError:
            return jsonify({'success': False, 'message': '无效的日期时间格式'}), 400
    
    try:
        reservation = service.check_out(
            reservation_id=reservation_id,
            check_out_time=check_out_time
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '签退成功，庭审时长已记录',
            'data': _reservation_to_dict(reservation)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@reservation_bp.route('/<int:reservation_id>/cancel', methods=['POST'])
@require_db_session
def cancel_reservation(session, reservation_id):
    service = ReservationService(session)
    data = request.get_json()
    
    canceller_id = data.get('canceller_id')
    reason = data.get('reason')
    
    try:
        reservation = service.cancel_reservation(
            reservation_id=reservation_id,
            canceller_id=canceller_id,
            reason=reason
        )
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': '预约已取消',
            'data': _reservation_to_dict(reservation)
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@reservation_bp.route('/user/<int:user_id>', methods=['GET'])
@require_db_session
def get_user_reservations(session, user_id):
    service = ReservationService(session)
    
    status_str = request.args.get('status')
    include_past = request.args.get('include_past', 'false').lower() == 'true'
    
    status = ReservationStatus(status_str) if status_str else None
    
    reservations = service.get_user_reservations(
        user_id=user_id,
        status=status,
        include_past=include_past
    )
    
    return jsonify({
        'success': True,
        'data': [_reservation_to_dict(r) for r in reservations]
    })


@reservation_bp.route('/room/<int:room_id>', methods=['GET'])
@require_db_session
def get_room_reservations(session, room_id):
    service = ReservationService(session)
    
    start_date_str = request.args.get('start_date')
    end_date_str = request.args.get('end_date')
    
    start_date = date.fromisoformat(start_date_str) if start_date_str else None
    end_date = date.fromisoformat(end_date_str) if end_date_str else None
    
    reservations = service.get_room_reservations(
        room_id=room_id,
        start_date=start_date,
        end_date=end_date
    )
    
    return jsonify({
        'success': True,
        'data': [_reservation_to_dict(r) for r in reservations]
    })


@reservation_bp.route('/rooms/<int:room_id>/daily-schedule', methods=['GET'])
@require_db_session
def get_daily_schedule(session, room_id):
    service = ReservationService(session)
    
    schedule_date_str = request.args.get('date')
    schedule_date = date.fromisoformat(schedule_date_str) if schedule_date_str else date.today()
    
    schedule = service.get_daily_schedule(
        room_id=room_id,
        schedule_date=schedule_date
    )
    
    result = []
    for slot in schedule:
        slot_dict = {
            'start_time': slot['start_time'].isoformat(),
            'end_time': slot['end_time'].isoformat(),
            'status': slot['status']
        }
        if slot['reservation']:
            slot_dict['reservation'] = _reservation_to_dict(slot['reservation'])
        result.append(slot_dict)
    
    return jsonify({
        'success': True,
        'data': {
            'room_id': room_id,
            'date': schedule_date.isoformat(),
            'slots': result
        }
    })


def _room_to_dict(room):
    return {
        'id': room.id,
        'name': room.name,
        'room_type': room.room_type.value if room.room_type else None,
        'capacity': room.capacity,
        'location': room.location,
        'is_tech_enabled': room.is_tech_enabled,
        'is_active': room.is_active,
        'description': room.description,
        'created_at': room.created_at.isoformat() if room.created_at else None
    }


def _reservation_to_dict(reservation):
    return {
        'id': reservation.id,
        'room_id': reservation.room_id,
        'case_id': reservation.case_id,
        'user_id': reservation.user_id,
        'start_time': reservation.start_time.isoformat() if reservation.start_time else None,
        'end_time': reservation.end_time.isoformat() if reservation.end_time else None,
        'purpose': reservation.purpose,
        'participants': reservation.participants,
        'status': reservation.status.value if reservation.status else None,
        'check_in_time': reservation.check_in_time.isoformat() if reservation.check_in_time else None,
        'check_out_time': reservation.check_out_time.isoformat() if reservation.check_out_time else None,
        'actual_duration': reservation.actual_duration,
        'created_at': reservation.created_at.isoformat() if reservation.created_at else None,
        'updated_at': reservation.updated_at.isoformat() if reservation.updated_at else None
    }
