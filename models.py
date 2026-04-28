from datetime import datetime, date
from typing import List, Optional
from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, Date, Float, Boolean, ForeignKey, Enum as SQLEnum
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship, sessionmaker
from enum import Enum
import config

Base = declarative_base()


class CaseStatus(Enum):
    DRAFT = "draft"
    REGISTERED = "registered"
    ASSIGNED = "assigned"
    HEARING = "hearing"
    PENDING = "pending"
    CLOSED = "closed"
    ARCHIVED = "archived"


class CaseType(Enum):
    CIVIL = "civil"
    CRIMINAL = "criminal"
    ADMINISTRATIVE = "administrative"
    EXECUTION = "execution"


class FeeStatus(Enum):
    UNPAID = "unpaid"
    PAID = "paid"
    PARTIAL = "partial"
    REFUNDED = "refunded"
    OVERPAID = "overpaid"


class AchievementType(Enum):
    TYPICAL_CASE = "typical_case"
    JUDGMENT = "judgment"
    MEDIATION = "mediation"


class AchievementStatus(Enum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    REVIEWING = "reviewing"
    APPROVED = "approved"
    REJECTED = "rejected"


class RoomType(Enum):
    COURTROOM = "courtroom"
    MEETING_ROOM = "meeting_room"


class ReservationStatus(Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    IN_USE = "in_use"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class MessageType(Enum):
    SYSTEM = "system"
    HEARING_REMINDER = "hearing_reminder"
    DEADLINE_WARNING = "deadline_warning"
    DOCUMENT_PENDING = "document_pending"
    APPROVAL_NOTICE = "approval_notice"


class TodoStatus(Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    EXPIRED = "expired"


class RefundStatus(Enum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    REVIEWING = "reviewing"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTED = "executed"


class RefundType(Enum):
    PARTIAL = "partial"
    FULL = "full"
    OVERPAYMENT = "overpayment"


class QRValidationStatus(Enum):
    VALID = "valid"
    INVALID = "invalid"
    EXPIRED = "expired"
    ALREADY_USED = "already_used"
    WRONG_ROOM = "wrong_room"


class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True)
    username = Column(String(50), unique=True, nullable=False)
    password_hash = Column(String(256), nullable=False)
    name = Column(String(100), nullable=False)
    role = Column(String(50), nullable=False)
    department = Column(String(100))
    email = Column(String(100))
    phone = Column(String(20))
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    cases_judge = relationship("Case", back_populates="judge", foreign_keys="Case.judge_id")
    cases_assignee = relationship("Case", back_populates="assignee", foreign_keys="Case.assignee_id")
    fees_paid = relationship("CourtFee", back_populates="payer")
    achievements = relationship("JudicialAchievement", back_populates="submitter")
    reservations = relationship("RoomReservation", back_populates="user")
    messages_sent = relationship("Message", back_populates="sender", foreign_keys="Message.sender_id")
    messages_received = relationship("Message", back_populates="recipient", foreign_keys="Message.recipient_id")
    todos = relationship("Todo", back_populates="user")


class Case(Base):
    __tablename__ = "cases"
    
    id = Column(Integer, primary_key=True)
    case_number = Column(String(50), unique=True, nullable=False)
    title = Column(String(200), nullable=False)
    case_type = Column(SQLEnum(CaseType), nullable=False)
    status = Column(SQLEnum(CaseStatus), default=CaseStatus.DRAFT)
    
    plaintiff = Column(String(200))
    defendant = Column(String(200))
    third_party = Column(String(200))
    
    subject_matter = Column(Text)
    claim_amount = Column(Float, default=0)
    
    judge_id = Column(Integer, ForeignKey("users.id"))
    assignee_id = Column(Integer, ForeignKey("users.id"))
    
    filing_date = Column(Date)
    hearing_date = Column(DateTime)
    deadline = Column(Date)
    
    description = Column(Text)
    notes = Column(Text)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    judge = relationship("User", back_populates="cases_judge", foreign_keys=[judge_id])
    assignee = relationship("User", back_populates="cases_assignee", foreign_keys=[assignee_id])
    fees = relationship("CourtFee", back_populates="case", cascade="all, delete-orphan")
    documents = relationship("CaseDocument", back_populates="case", cascade="all, delete-orphan")
    status_history = relationship("CaseStatusHistory", back_populates="case", cascade="all, delete-orphan")
    reservations = relationship("RoomReservation", back_populates="case")


class CaseStatusHistory(Base):
    __tablename__ = "case_status_history"
    
    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    from_status = Column(SQLEnum(CaseStatus))
    to_status = Column(SQLEnum(CaseStatus), nullable=False)
    changed_by = Column(Integer, ForeignKey("users.id"))
    change_reason = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    case = relationship("Case", back_populates="status_history")


class CaseDocument(Base):
    __tablename__ = "case_documents"
    
    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    document_type = Column(String(100), nullable=False)
    title = Column(String(200), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_size = Column(Integer)
    file_hash = Column(String(128))
    uploaded_by = Column(Integer, ForeignKey("users.id"))
    is_archived = Column(Boolean, default=False)
    
    latest_version_number = Column(Integer, default=1)
    latest_version_id = Column(Integer, ForeignKey("document_versions.id"))
    
    preview_path = Column(String(500))
    preview_generated = Column(Boolean, default=False)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    case = relationship("Case", back_populates="documents")
    versions = relationship("DocumentVersion", back_populates="document", cascade="all, delete-orphan")
    latest_version = relationship("DocumentVersion", foreign_keys=[latest_version_id], post_update=True)


class CourtFee(Base):
    __tablename__ = "court_fees"
    
    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    fee_type = Column(String(100), nullable=False)
    estimated_amount = Column(Float, default=0)
    frozen_amount = Column(Float, default=0)
    paid_amount = Column(Float, default=0)
    refunded_amount = Column(Float, default=0)
    remaining_amount = Column(Float, default=0)
    status = Column(SQLEnum(FeeStatus), default=FeeStatus.UNPAID)
    
    payer_id = Column(Integer, ForeignKey("users.id"))
    payment_date = Column(Date)
    refund_date = Column(Date)
    
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    case = relationship("Case", back_populates="fees")
    payer = relationship("User", back_populates="fees_paid")
    history = relationship("FeeHistory", back_populates="fee", cascade="all, delete-orphan")
    refund_requests = relationship("RefundRequest", back_populates="fee")


class FeeHistory(Base):
    __tablename__ = "fee_history"
    
    id = Column(Integer, primary_key=True)
    fee_id = Column(Integer, ForeignKey("court_fees.id"), nullable=False)
    action = Column(String(50), nullable=False)
    amount = Column(Float, default=0)
    previous_remaining = Column(Float, default=0)
    new_remaining = Column(Float, default=0)
    operator_id = Column(Integer, ForeignKey("users.id"))
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    fee = relationship("CourtFee", back_populates="history")


class JudicialAchievement(Base):
    __tablename__ = "judicial_achievements"
    
    id = Column(Integer, primary_key=True)
    title = Column(String(200), nullable=False)
    achievement_type = Column(SQLEnum(AchievementType), nullable=False)
    content = Column(Text, nullable=False)
    submitter_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    case_id = Column(Integer, ForeignKey("cases.id"))
    
    plagiarism_score = Column(Float, default=0)
    is_plagiarized = Column(Boolean, default=False)
    plagiarism_check_date = Column(DateTime)
    
    status = Column(SQLEnum(AchievementStatus), default=AchievementStatus.DRAFT)
    reviewer_id = Column(Integer, ForeignKey("users.id"))
    review_comments = Column(Text)
    review_date = Column(DateTime)
    
    keywords = Column(String(500))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    submitter = relationship("User", back_populates="achievements")


class Room(Base):
    __tablename__ = "rooms"
    
    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    room_type = Column(SQLEnum(RoomType), nullable=False)
    capacity = Column(Integer, default=0)
    location = Column(String(200))
    is_tech_enabled = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    qr_code = Column(String(500))
    description = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    reservations = relationship("RoomReservation", back_populates="room")


class RoomReservation(Base):
    __tablename__ = "room_reservations"
    
    id = Column(Integer, primary_key=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=False)
    case_id = Column(Integer, ForeignKey("cases.id"))
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)
    purpose = Column(String(200))
    participants = Column(String(500))
    
    status = Column(SQLEnum(ReservationStatus), default=ReservationStatus.PENDING)
    qr_code = Column(String(500))
    check_in_time = Column(DateTime)
    check_out_time = Column(DateTime)
    actual_duration = Column(Integer)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    room = relationship("Room", back_populates="reservations")
    case = relationship("Case", back_populates="reservations")
    user = relationship("User", back_populates="reservations")


class Message(Base):
    __tablename__ = "messages"
    
    id = Column(Integer, primary_key=True)
    sender_id = Column(Integer, ForeignKey("users.id"))
    recipient_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    message_type = Column(SQLEnum(MessageType), default=MessageType.SYSTEM)
    subject = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    
    is_read = Column(Boolean, default=False)
    read_at = Column(DateTime)
    is_archived = Column(Boolean, default=False)
    
    related_case_id = Column(Integer, ForeignKey("cases.id"))
    related_todo_id = Column(Integer, ForeignKey("todos.id"))
    
    created_at = Column(DateTime, default=datetime.utcnow)
    
    sender = relationship("User", back_populates="messages_sent", foreign_keys=[sender_id])
    recipient = relationship("User", back_populates="messages_received", foreign_keys=[recipient_id])


class Todo(Base):
    __tablename__ = "todos"
    
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text)
    
    priority = Column(String(20), default="medium")
    status = Column(SQLEnum(TodoStatus), default=TodoStatus.PENDING)
    
    due_date = Column(DateTime)
    reminder_days = Column(Integer, default=1)
    
    related_case_id = Column(Integer, ForeignKey("cases.id"))
    
    completed_at = Column(DateTime)
    completed_by = Column(Integer, ForeignKey("users.id"))
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    user = relationship("User", back_populates="todos")


class NotificationTemplate(Base):
    __tablename__ = "notification_templates"
    
    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)
    message_type = Column(SQLEnum(MessageType), nullable=False)
    subject = Column(String(200), nullable=False)
    content_template = Column(Text, nullable=False)
    description = Column(Text)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class RefundRequest(Base):
    __tablename__ = "refund_requests"
    
    id = Column(Integer, primary_key=True)
    fee_id = Column(Integer, ForeignKey("court_fees.id"), nullable=False)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    
    refund_type = Column(SQLEnum(RefundType), nullable=False)
    requested_amount = Column(Float, default=0)
    approved_amount = Column(Float, default=0)
    
    request_reason = Column(Text)
    supporting_documents = Column(Text)
    
    status = Column(SQLEnum(RefundStatus), default=RefundStatus.DRAFT)
    
    requester_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reviewer_id = Column(Integer, ForeignKey("users.id"))
    executor_id = Column(Integer, ForeignKey("users.id"))
    
    review_comments = Column(Text)
    execute_comments = Column(Text)
    
    submitted_at = Column(DateTime)
    reviewed_at = Column(DateTime)
    executed_at = Column(DateTime)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    fee = relationship("CourtFee", back_populates="refund_requests")
    case = relationship("Case")
    requester = relationship("User", foreign_keys=[requester_id])
    reviewer = relationship("User", foreign_keys=[reviewer_id])
    executor = relationship("User", foreign_keys=[executor_id])


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    
    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("case_documents.id"), nullable=False)
    
    version_number = Column(Integer, default=1)
    version_name = Column(String(100))
    
    file_path = Column(String(500), nullable=False)
    file_size = Column(Integer)
    file_hash = Column(String(128))
    
    change_description = Column(Text)
    
    parent_version_id = Column(Integer, ForeignKey("document_versions.id"))
    
    uploaded_by = Column(Integer, ForeignKey("users.id"))
    is_latest = Column(Boolean, default=True)
    
    preview_path = Column(String(500))
    preview_generated = Column(Boolean, default=False)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    
    document = relationship("CaseDocument", back_populates="versions")
    parent_version = relationship("DocumentVersion", remote_side=[id], backref="child_versions")


class QRValidationLog(Base):
    __tablename__ = "qr_validation_logs"
    
    id = Column(Integer, primary_key=True)
    reservation_id = Column(Integer, ForeignKey("room_reservations.id"))
    user_id = Column(Integer, ForeignKey("users.id"))
    
    qr_data = Column(String(500), nullable=False)
    validation_status = Column(SQLEnum(QRValidationStatus), nullable=False)
    
    room_id = Column(Integer, ForeignKey("rooms.id"))
    scan_time = Column(DateTime, default=datetime.utcnow)
    
    ip_address = Column(String(50))
    device_info = Column(String(200))
    
    error_message = Column(Text)
    
    reservation = relationship("RoomReservation")
    user = relationship("User")
    room = relationship("Room")


def init_db():
    engine = create_engine(config.DATABASE_URL, echo=config.DEBUG)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


if __name__ == "__main__":
    init_db()
    print("Database initialized successfully.")
