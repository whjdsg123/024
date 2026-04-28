from datetime import datetime, timedelta, date
from typing import List, Optional, Dict, Any, Callable
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import config

from models import (
    Message, MessageType, Todo, TodoStatus, NotificationTemplate,
    User, Case, CaseStatus
)


class EmailSender:
    def __init__(self):
        self.smtp_server = config.SMTP_SERVER
        self.smtp_port = config.SMTP_PORT
        self.smtp_user = config.SMTP_USER
        self.smtp_password = config.SMTP_PASSWORD
        self.from_email = config.FROM_EMAIL

    def send_email(
        self,
        to_email: str,
        subject: str,
        body: str,
        is_html: bool = False
    ) -> bool:
        if not self.smtp_server:
            return False
        
        try:
            msg = MIMEMultipart()
            msg['From'] = self.from_email
            msg['To'] = to_email
            msg['Subject'] = subject
            
            if is_html:
                msg.attach(MIMEText(body, 'html'))
            else:
                msg.attach(MIMEText(body, 'plain'))
            
            with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
                if self.smtp_user and self.smtp_password:
                    server.starttls()
                    server.login(self.smtp_user, self.smtp_password)
                server.send_message(msg)
            
            return True
        except Exception as e:
            print(f"发送邮件失败: {e}")
            return False


class NotificationService:
    def __init__(self, db_session: Session):
        self.db = db_session
        self.email_sender = EmailSender()

    def create_message(
        self,
        recipient_id: int,
        subject: str,
        content: str,
        message_type: MessageType = MessageType.SYSTEM,
        sender_id: int = None,
        related_case_id: int = None,
        related_todo_id: int = None,
        send_email: bool = True
    ) -> Message:
        recipient = self.db.query(User).filter(User.id == recipient_id).first()
        if not recipient:
            raise ValueError(f"收件人不存在: {recipient_id}")
        
        message = Message(
            sender_id=sender_id,
            recipient_id=recipient_id,
            message_type=message_type,
            subject=subject,
            content=content,
            related_case_id=related_case_id,
            related_todo_id=related_todo_id
        )
        
        self.db.add(message)
        self.db.flush()
        
        if send_email and recipient.email:
            self.email_sender.send_email(
                to_email=recipient.email,
                subject=subject,
                body=self._format_email_body(subject, content)
            )
        
        return message

    def get_message_by_id(self, message_id: int) -> Optional[Message]:
        return self.db.query(Message).filter(Message.id == message_id).first()

    def get_user_messages(
        self,
        user_id: int,
        is_read: bool = None,
        message_type: MessageType = None,
        include_archived: bool = False,
        page: int = 1,
        page_size: int = 20
    ) -> Dict[str, Any]:
        query = self.db.query(Message).filter(Message.recipient_id == user_id)
        
        if not include_archived:
            query = query.filter(Message.is_archived == False)
        
        if is_read is not None:
            query = query.filter(Message.is_read == is_read)
        
        if message_type:
            query = query.filter(Message.message_type == message_type)
        
        total = query.count()
        
        messages = query.order_by(Message.created_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()
        
        return {
            "messages": messages,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size,
            "unread_count": self.get_unread_count(user_id)
        }

    def mark_message_as_read(self, message_id: int, user_id: int) -> Optional[Message]:
        message = self.get_message_by_id(message_id)
        if not message or message.recipient_id != user_id:
            return None
        
        if not message.is_read:
            message.is_read = True
            message.read_at = datetime.utcnow()
        
        return message

    def mark_all_messages_as_read(self, user_id: int) -> int:
        messages = self.db.query(Message).filter(
            and_(
                Message.recipient_id == user_id,
                Message.is_read == False
            )
        ).all()
        
        for msg in messages:
            msg.is_read = True
            msg.read_at = datetime.utcnow()
        
        return len(messages)

    def archive_message(self, message_id: int, user_id: int) -> bool:
        message = self.get_message_by_id(message_id)
        if not message or message.recipient_id != user_id:
            return False
        
        message.is_archived = True
        return True

    def get_unread_count(self, user_id: int) -> int:
        return self.db.query(Message).filter(
            and_(
                Message.recipient_id == user_id,
                Message.is_read == False,
                Message.is_archived == False
            )
        ).count()

    def create_todo(
        self,
        user_id: int,
        title: str,
        description: str = None,
        priority: str = "medium",
        due_date: datetime = None,
        reminder_days: int = 1,
        related_case_id: int = None,
        creator_id: int = None
    ) -> Todo:
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            raise ValueError(f"用户不存在: {user_id}")
        
        todo = Todo(
            user_id=user_id,
            title=title,
            description=description,
            priority=priority,
            status=TodoStatus.PENDING,
            due_date=due_date,
            reminder_days=reminder_days,
            related_case_id=related_case_id,
            completed_by=creator_id
        )
        
        self.db.add(todo)
        self.db.flush()
        
        if due_date and user.email:
            reminder_date = due_date - timedelta(days=reminder_days)
            if reminder_date <= datetime.now():
                self._send_todo_reminder(todo, user)
        
        return todo

    def get_todo_by_id(self, todo_id: int) -> Optional[Todo]:
        return self.db.query(Todo).filter(Todo.id == todo_id).first()

    def get_user_todos(
        self,
        user_id: int,
        status: TodoStatus = None,
        priority: str = None,
        include_completed: bool = False,
        page: int = 1,
        page_size: int = 20
    ) -> Dict[str, Any]:
        query = self.db.query(Todo).filter(Todo.user_id == user_id)
        
        if status:
            query = query.filter(Todo.status == status)
        elif not include_completed:
            query = query.filter(Todo.status == TodoStatus.PENDING)
        
        if priority:
            query = query.filter(Todo.priority == priority)
        
        total = query.count()
        
        todos = query.order_by(
            Todo.due_date.asc().nullslast(),
            Todo.created_at.desc()
        ).offset(
            (page - 1) * page_size
        ).limit(page_size).all()
        
        return {
            "todos": todos,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size,
            "pending_count": self.get_pending_todo_count(user_id)
        }

    def complete_todo(
        self,
        todo_id: int,
        user_id: int,
        completer_id: int = None
    ) -> Optional[Todo]:
        todo = self.get_todo_by_id(todo_id)
        if not todo or todo.user_id != user_id:
            return None
        
        if todo.status != TodoStatus.PENDING:
            return None
        
        todo.status = TodoStatus.COMPLETED
        todo.completed_at = datetime.utcnow()
        todo.completed_by = completer_id or user_id
        
        return todo

    def get_pending_todo_count(self, user_id: int) -> int:
        return self.db.query(Todo).filter(
            and_(
                Todo.user_id == user_id,
                Todo.status == TodoStatus.PENDING
            )
        ).count()

    def create_hearing_reminder(
        self,
        case: Case,
        judge: User,
        days_before: int = 3
    ) -> List[Message]:
        if not case.hearing_date:
            return []
        
        reminder_date = case.hearing_date - timedelta(days=days_before)
        if reminder_date < datetime.now():
            return []
        
        messages = []
        
        if judge and judge.id:
            subject = f"开庭提醒: 案件 {case.case_number} 将于 {case.hearing_date.strftime('%Y-%m-%d %H:%M')} 开庭"
            content = f"""
            尊敬的 {judge.name} 法官：
            
            您承办的案件将于 {case.hearing_date.strftime('%Y年%m月%d日 %H时%M分')} 开庭，请提前做好准备。
            
            案件信息：
            - 案号：{case.case_number}
            - 案件名称：{case.title}
            - 当事人：{case.plaintiff or ''} 诉 {case.defendant or ''}
            - 开庭时间：{case.hearing_date.strftime('%Y-%m-%d %H:%M')}
            
            请准时参加庭审。
            
            此消息由系统自动发送，请勿回复。
            """
            
            msg = self.create_message(
                recipient_id=judge.id,
                subject=subject,
                content=content,
                message_type=MessageType.HEARING_REMINDER,
                related_case_id=case.id
            )
            messages.append(msg)
        
        return messages

    def create_deadline_warning(
        self,
        case: Case,
        judge: User,
        days_before: int = 7
    ) -> List[Message]:
        if not case.deadline:
            return []
        
        today = date.today()
        warning_date = case.deadline - timedelta(days=days_before)
        
        if today < warning_date:
            return []
        
        days_remaining = (case.deadline - today).days
        
        messages = []
        
        if judge and judge.id:
            if days_remaining < 0:
                subject = f"审限逾期警告: 案件 {case.case_number} 已逾期 {abs(days_remaining)} 天"
                content = f"""
                尊敬的 {judge.name} 法官：
                
                您承办的案件已超过审理期限，请尽快处理。
                
                案件信息：
                - 案号：{case.case_number}
                - 案件名称：{case.title}
                - 原审限截止日期：{case.deadline.strftime('%Y-%m-%d')}
                - 逾期天数：{abs(days_remaining)} 天
                
                请尽快办理结案手续。
                
                此消息由系统自动发送，请勿回复。
                """
            else:
                subject = f"审限预警: 案件 {case.case_number} 审限剩余 {days_remaining} 天"
                content = f"""
                尊敬的 {judge.name} 法官：
                
                您承办的案件审理期限即将到期，请及时处理。
                
                案件信息：
                - 案号：{case.case_number}
                - 案件名称：{case.title}
                - 审限截止日期：{case.deadline.strftime('%Y-%m-%d')}
                - 剩余天数：{days_remaining} 天
                
                请及时办理相关手续。
                
                此消息由系统自动发送，请勿回复。
                """
            
            msg = self.create_message(
                recipient_id=judge.id,
                subject=subject,
                content=content,
                message_type=MessageType.DEADLINE_WARNING,
                related_case_id=case.id
            )
            messages.append(msg)
        
        return messages

    def create_document_pending_notification(
        self,
        case: Case,
        user: User,
        document_type: str
    ) -> Message:
        subject = f"文书待签: 案件 {case.case_number} 的 {document_type} 等待签署"
        content = f"""
        尊敬的 {user.name}：
        
        您有待签署的法律文书，请及时处理。
        
        案件信息：
        - 案号：{case.case_number}
        - 案件名称：{case.title}
        - 文书类型：{document_type}
        
        请登录系统查看并签署相关文书。
        
        此消息由系统自动发送，请勿回复。
        """
        
        return self.create_message(
            recipient_id=user.id,
            subject=subject,
            content=content,
            message_type=MessageType.DOCUMENT_PENDING,
            related_case_id=case.id
        )

    def create_approval_notification(
        self,
        achievement_title: str,
        submitter: User,
        reviewer: User,
        is_approved: bool,
        comments: str = None
    ) -> Message:
        if is_approved:
            subject = f"司法成果审核通过: {achievement_title}"
            content = f"""
            尊敬的 {submitter.name}：
            
            您提交的司法成果已通过审核。
            
            成果信息：
            - 成果名称：{achievement_title}
            - 审核人：{reviewer.name}
            - 审核状态：已通过
            - 审核意见：{comments or '无'}
            
            此消息由系统自动发送，请勿回复。
            """
        else:
            subject = f"司法成果审核驳回: {achievement_title}"
            content = f"""
            尊敬的 {submitter.name}：
            
            您提交的司法成果未通过审核，请根据审核意见修改后重新提交。
            
            成果信息：
            - 成果名称：{achievement_title}
            - 审核人：{reviewer.name}
            - 审核状态：已驳回
            - 审核意见：{comments or '无'}
            
            请修改后重新提交。
            
            此消息由系统自动发送，请勿回复。
            """
        
        return self.create_message(
            recipient_id=submitter.id,
            subject=subject,
            content=content,
            message_type=MessageType.APPROVAL_NOTICE
        )

    def run_scheduled_notifications(self) -> Dict[str, int]:
        results = {
            "hearing_reminders": 0,
            "deadline_warnings": 0,
            "todo_reminders": 0,
            "expired_todos": 0
        }
        
        from services.case_service import CaseService
        case_service = CaseService(self.db)
        
        approaching_cases = case_service.get_cases_approaching_deadline(days_before=7)
        for case in approaching_cases:
            if case.judge:
                warnings = self.create_deadline_warning(case, case.judge, days_before=7)
                results["deadline_warnings"] += len(warnings)
        
        overdue_cases = case_service.get_overdue_cases()
        for case in overdue_cases:
            if case.judge:
                warnings = self.create_deadline_warning(case, case.judge, days_before=0)
                results["deadline_warnings"] += len(warnings)
        
        today = date.today()
        pending_todos = self.db.query(Todo).filter(
            and_(
                Todo.status == TodoStatus.PENDING,
                Todo.due_date.isnot(None)
            )
        ).all()
        
        for todo in pending_todos:
            if todo.due_date.date() == today:
                user = self.db.query(User).filter(User.id == todo.user_id).first()
                if user:
                    self._send_todo_reminder(todo, user)
                    results["todo_reminders"] += 1
            
            if todo.due_date.date() < today:
                todo.status = TodoStatus.EXPIRED
                results["expired_todos"] += 1
        
        return results

    def _format_email_body(self, subject: str, content: str) -> str:
        html_template = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>{subject}</title>
            <style>
                body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
                .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                .header {{ border-bottom: 2px solid #0066cc; padding-bottom: 10px; margin-bottom: 20px; }}
                .footer {{ margin-top: 30px; padding-top: 20px; border-top: 1px solid #ddd; color: #666; font-size: 12px; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h2>{subject}</h2>
                </div>
                <div class="content">
                    {content.replace(chr(10), '<br>')}
                </div>
                <div class="footer">
                    <p>此消息由法院案件管理系统自动发送，请勿回复。</p>
                </div>
            </div>
        </body>
        </html>
        """
        return html_template

    def _send_todo_reminder(self, todo: Todo, user: User):
        subject = f"待办事项提醒: {todo.title}"
        content = f"""
        尊敬的 {user.name}：
        
        您有待办事项即将到期，请及时处理。
        
        待办信息：
        - 标题：{todo.title}
        - 描述：{todo.description or '无'}
        - 优先级：{self._format_priority(todo.priority)}
        - 截止日期：{todo.due_date.strftime('%Y-%m-%d %H:%M') if todo.due_date else '未设置'}
        
        请登录系统查看并处理。
        
        此消息由系统自动发送，请勿回复。
        """
        
        self.create_message(
            recipient_id=user.id,
            subject=subject,
            content=content,
            message_type=MessageType.SYSTEM,
            related_todo_id=todo.id
        )

    def _format_priority(self, priority: str) -> str:
        priority_map = {
            "high": "高",
            "medium": "中",
            "low": "低"
        }
        return priority_map.get(priority, priority)
