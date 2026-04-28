from datetime import datetime, timedelta, date, time
from typing import List, Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
import uuid
import qrcode
import io
import base64

from models import (
    Room, RoomType, RoomReservation, ReservationStatus,
    Case, User
)


class QRCodeGenerator:
    @staticmethod
    def generate_qr_code(data: str) -> str:
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(data)
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        
        buffered = io.BytesIO()
        img.save(buffered, format="PNG")
        img_str = base64.b64encode(buffered.getvalue()).decode()
        
        return f"data:image/png;base64,{img_str}"


class ReservationService:
    BUSINESS_HOURS_START = time(8, 0)
    BUSINESS_HOURS_END = time(18, 0)
    MIN_RESERVATION_MINUTES = 30
    MAX_RESERVATION_HOURS = 8

    def __init__(self, db_session: Session):
        self.db = db_session
        self.qr_generator = QRCodeGenerator()

    def create_room(
        self,
        name: str,
        room_type: RoomType,
        capacity: int = 0,
        location: str = None,
        is_tech_enabled: bool = False,
        description: str = None
    ) -> Room:
        existing = self.db.query(Room).filter(Room.name == name).first()
        if existing:
            raise ValueError(f"房间名称已存在: {name}")
        
        qr_data = f"room:{uuid.uuid4()}:{name}"
        qr_code = self.qr_generator.generate_qr_code(qr_data)
        
        room = Room(
            name=name,
            room_type=room_type,
            capacity=capacity,
            location=location,
            is_tech_enabled=is_tech_enabled,
            description=description,
            qr_code=qr_code
        )
        
        self.db.add(room)
        return room

    def get_room_by_id(self, room_id: int) -> Optional[Room]:
        return self.db.query(Room).filter(Room.id == room_id).first()

    def get_all_rooms(self, room_type: RoomType = None, is_active: bool = None) -> List[Room]:
        query = self.db.query(Room)
        
        if room_type:
            query = query.filter(Room.room_type == room_type)
        
        if is_active is not None:
            query = query.filter(Room.is_active == is_active)
        
        return query.order_by(Room.name.asc()).all()

    def get_available_rooms(
        self,
        start_time: datetime,
        end_time: datetime,
        room_type: RoomType = None,
        capacity: int = 0
    ) -> List[Room]:
        self._validate_reservation_time(start_time, end_time)
        
        conflicting_reservations = self.db.query(RoomReservation).filter(
            and_(
                RoomReservation.status.in_([
                    ReservationStatus.PENDING,
                    ReservationStatus.CONFIRMED,
                    ReservationStatus.IN_USE
                ]),
                or_(
                    and_(
                        RoomReservation.start_time < end_time,
                        RoomReservation.end_time > start_time
                    )
                )
            )
        ).all()
        
        occupied_room_ids = [r.room_id for r in conflicting_reservations]
        
        query = self.db.query(Room).filter(
            Room.is_active == True
        )
        
        if room_type:
            query = query.filter(Room.room_type == room_type)
        
        if capacity > 0:
            query = query.filter(Room.capacity >= capacity)
        
        if occupied_room_ids:
            query = query.filter(Room.id.notin_(occupied_room_ids))
        
        return query.order_by(Room.name.asc()).all()

    def create_reservation(
        self,
        room_id: int,
        user_id: int,
        start_time: datetime,
        end_time: datetime,
        purpose: str = None,
        participants: str = None,
        case_id: int = None,
        check_permissions: bool = True
    ) -> RoomReservation:
        self._validate_reservation_time(start_time, end_time)
        
        room = self.get_room_by_id(room_id)
        if not room or not room.is_active:
            raise ValueError(f"房间不存在或不可用: {room_id}")
        
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            raise ValueError(f"用户不存在: {user_id}")
        
        if case_id:
            case = self.db.query(Case).filter(Case.id == case_id).first()
            if not case:
                raise ValueError(f"案件不存在: {case_id}")
        
        if check_permissions:
            self._check_reservation_permission(user, room)
        
        if not self._is_room_available(room_id, start_time, end_time):
            raise ValueError("该时间段房间已被预约")
        
        qr_data = f"reservation:{uuid.uuid4()}:{room_id}:{user_id}:{start_time.isoformat()}"
        qr_code = self.qr_generator.generate_qr_code(qr_data)
        
        reservation = RoomReservation(
            room_id=room_id,
            user_id=user_id,
            case_id=case_id,
            start_time=start_time,
            end_time=end_time,
            purpose=purpose,
            participants=participants,
            status=ReservationStatus.PENDING,
            qr_code=qr_code
        )
        
        self.db.add(reservation)
        return reservation

    def get_reservation_by_id(self, reservation_id: int) -> Optional[RoomReservation]:
        return self.db.query(RoomReservation).filter(
            RoomReservation.id == reservation_id
        ).first()

    def confirm_reservation(
        self,
        reservation_id: int,
        confirmer_id: int = None
    ) -> RoomReservation:
        reservation = self.get_reservation_by_id(reservation_id)
        if not reservation:
            raise ValueError(f"预约不存在: {reservation_id}")
        
        if reservation.status != ReservationStatus.PENDING:
            raise ValueError("只有待确认状态的预约才能确认")
        
        reservation.status = ReservationStatus.CONFIRMED
        return reservation

    def check_in(
        self,
        reservation_id: int,
        check_in_time: datetime = None
    ) -> RoomReservation:
        reservation = self.get_reservation_by_id(reservation_id)
        if not reservation:
            raise ValueError(f"预约不存在: {reservation_id}")
        
        if reservation.status != ReservationStatus.CONFIRMED:
            raise ValueError("只有已确认状态的预约才能签到")
        
        if check_in_time is None:
            check_in_time = datetime.now()
        
        reservation.status = ReservationStatus.IN_USE
        reservation.check_in_time = check_in_time
        
        return reservation

    def check_out(
        self,
        reservation_id: int,
        check_out_time: datetime = None
    ) -> RoomReservation:
        reservation = self.get_reservation_by_id(reservation_id)
        if not reservation:
            raise ValueError(f"预约不存在: {reservation_id}")
        
        if reservation.status != ReservationStatus.IN_USE:
            raise ValueError("只有使用中的预约才能签退")
        
        if check_out_time is None:
            check_out_time = datetime.now()
        
        reservation.status = ReservationStatus.COMPLETED
        reservation.check_out_time = check_out_time
        
        if reservation.check_in_time:
            duration = (check_out_time - reservation.check_in_time).total_seconds() / 60
            reservation.actual_duration = int(duration)
        
        return reservation

    def cancel_reservation(
        self,
        reservation_id: int,
        canceller_id: int = None,
        reason: str = None
    ) -> RoomReservation:
        reservation = self.get_reservation_by_id(reservation_id)
        if not reservation:
            raise ValueError(f"预约不存在: {reservation_id}")
        
        if reservation.status in [ReservationStatus.IN_USE, ReservationStatus.COMPLETED]:
            raise ValueError("使用中或已完成的预约不能取消")
        
        reservation.status = ReservationStatus.CANCELLED
        return reservation

    def get_user_reservations(
        self,
        user_id: int,
        status: ReservationStatus = None,
        include_past: bool = False
    ) -> List[RoomReservation]:
        query = self.db.query(RoomReservation).filter(
            RoomReservation.user_id == user_id
        )
        
        if status:
            query = query.filter(RoomReservation.status == status)
        elif not include_past:
            query = query.filter(
                or_(
                    RoomReservation.status.in_([
                        ReservationStatus.PENDING,
                        ReservationStatus.CONFIRMED,
                        ReservationStatus.IN_USE
                    ]),
                    RoomReservation.start_time >= datetime.now()
                )
            )
        
        return query.order_by(RoomReservation.start_time.asc()).all()

    def get_room_reservations(
        self,
        room_id: int,
        start_date: date = None,
        end_date: date = None
    ) -> List[RoomReservation]:
        query = self.db.query(RoomReservation).filter(
            RoomReservation.room_id == room_id
        )
        
        if start_date:
            start_datetime = datetime.combine(start_date, time.min)
            query = query.filter(RoomReservation.start_time >= start_datetime)
        
        if end_date:
            end_datetime = datetime.combine(end_date, time.max)
            query = query.filter(RoomReservation.end_time <= end_datetime)
        
        return query.order_by(RoomReservation.start_time.asc()).all()

    def get_daily_schedule(
        self,
        room_id: int,
        schedule_date: date = None
    ) -> List[Dict[str, Any]]:
        if schedule_date is None:
            schedule_date = date.today()
        
        start_of_day = datetime.combine(schedule_date, self.BUSINESS_HOURS_START)
        end_of_day = datetime.combine(schedule_date, self.BUSINESS_HOURS_END)
        
        reservations = self.db.query(RoomReservation).filter(
            and_(
                RoomReservation.room_id == room_id,
                RoomReservation.status.in_([
                    ReservationStatus.PENDING,
                    ReservationStatus.CONFIRMED,
                    ReservationStatus.IN_USE
                ]),
                RoomReservation.start_time < end_of_day,
                RoomReservation.end_time > start_of_day
            )
        ).order_by(RoomReservation.start_time.asc()).all()
        
        time_slots = []
        current_time = start_of_day
        
        for reservation in reservations:
            if current_time < reservation.start_time:
                time_slots.append({
                    "start_time": current_time,
                    "end_time": reservation.start_time,
                    "status": "available",
                    "reservation": None
                })
            
            time_slots.append({
                "start_time": reservation.start_time,
                "end_time": reservation.end_time,
                "status": reservation.status.value,
                "reservation": reservation
            })
            
            current_time = reservation.end_time
        
        if current_time < end_of_day:
            time_slots.append({
                "start_time": current_time,
                "end_time": end_of_day,
                "status": "available",
                "reservation": None
            })
        
        return time_slots

    def update_room(
        self,
        room_id: int,
        name: str = None,
        capacity: int = None,
        location: str = None,
        is_tech_enabled: bool = None,
        description: str = None
    ) -> Room:
        room = self.get_room_by_id(room_id)
        if not room:
            raise ValueError(f"房间不存在: {room_id}")
        
        if name:
            room.name = name
        if capacity is not None:
            room.capacity = capacity
        if location:
            room.location = location
        if is_tech_enabled is not None:
            room.is_tech_enabled = is_tech_enabled
        if description:
            room.description = description
        
        return room

    def deactivate_room(self, room_id: int) -> Room:
        room = self.get_room_by_id(room_id)
        if not room:
            raise ValueError(f"房间不存在: {room_id}")
        
        pending_reservations = self.db.query(RoomReservation).filter(
            and_(
                RoomReservation.room_id == room_id,
                RoomReservation.status.in_([
                    ReservationStatus.PENDING,
                    ReservationStatus.CONFIRMED
                ])
            )
        ).all()
        
        for r in pending_reservations:
            r.status = ReservationStatus.CANCELLED
        
        room.is_active = False
        return room

    def _validate_reservation_time(self, start_time: datetime, end_time: datetime):
        if end_time <= start_time:
            raise ValueError("结束时间必须晚于开始时间")
        
        duration = (end_time - start_time).total_seconds() / 60
        if duration < self.MIN_RESERVATION_MINUTES:
            raise ValueError(f"预约时长至少为 {self.MIN_RESERVATION_MINUTES} 分钟")
        
        if duration > self.MAX_RESERVATION_HOURS * 60:
            raise ValueError(f"预约时长最多为 {self.MAX_RESERVATION_HOURS} 小时")
        
        if start_time < datetime.now():
            raise ValueError("不能预约过去的时间")
        
        if start_time.time() < self.BUSINESS_HOURS_START:
            raise ValueError(f"预约开始时间不能早于 {self.BUSINESS_HOURS_START.strftime('%H:%M')}")
        
        if end_time.time() > self.BUSINESS_HOURS_END:
            raise ValueError(f"预约结束时间不能晚于 {self.BUSINESS_HOURS_END.strftime('%H:%M')}")

    def _is_room_available(
        self,
        room_id: int,
        start_time: datetime,
        end_time: datetime
    ) -> bool:
        conflicting = self.db.query(RoomReservation).filter(
            and_(
                RoomReservation.room_id == room_id,
                RoomReservation.status.in_([
                    ReservationStatus.PENDING,
                    ReservationStatus.CONFIRMED,
                    ReservationStatus.IN_USE
                ]),
                or_(
                    and_(
                        RoomReservation.start_time < end_time,
                        RoomReservation.end_time > start_time
                    )
                )
            )
        ).first()
        
        return conflicting is None

    def _check_reservation_permission(self, user: User, room: Room):
        if room.room_type == RoomType.COURTROOM and room.is_tech_enabled:
            allowed_roles = ["法官", "书记员", "法官助理", "审管办"]
            if user.role not in allowed_roles:
                raise ValueError(f"您没有权限预约科技法庭。需要角色: {allowed_roles}")
