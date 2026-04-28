from datetime import datetime, timedelta
from typing import Dict, Any, Callable, Optional
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.events import EVENT_JOB_EXECUTED, EVENT_JOB_ERROR
import logging

from database import get_session
from services import NotificationService, CaseService
from models import Case, CaseStatus

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class SchedulerService:
    _instance = None
    _scheduler = None
    _initialized = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if SchedulerService._initialized:
            return
        SchedulerService._initialized = True
        
        self._scheduler = BackgroundScheduler()
        
        self._scheduler.add_listener(
            self._job_listener,
            EVENT_JOB_EXECUTED | EVENT_JOB_ERROR
        )

    def _job_listener(self, event):
        if event.exception:
            logger.error(f"Job {event.job_id} 执行失败: {event.exception}")
        else:
            logger.info(f"Job {event.job_id} 执行成功")

    def start(self):
        if self._scheduler and not self._scheduler.running:
            self._scheduler.start()
            logger.info("定时任务调度器已启动")
            
            self._setup_default_jobs()

    def stop(self):
        if self._scheduler and self._scheduler.running:
            self._scheduler.shutdown(wait=False)
            logger.info("定时任务调度器已停止")

    def _setup_default_jobs(self):
        self.add_cron_job(
            job_id="daily_hearing_reminder",
            func=self._send_hearing_reminders,
            hour=8,
            minute=0,
            name="每日开庭提醒"
        )
        
        self.add_cron_job(
            job_id="daily_deadline_check",
            func=self._check_deadlines,
            hour=9,
            minute=0,
            name="每日审限检查"
        )
        
        self.add_interval_job(
            job_id="hourly_todo_reminder",
            func=self._check_todo_reminders,
            hours=1,
            name="每小时待办提醒检查"
        )
        
        self.add_cron_job(
            job_id="daily_reservation_reminder",
            func=self._send_reservation_reminders,
            hour=7,
            minute=30,
            name="每日预约提醒"
        )
        
        logger.info("默认定时任务已设置")

    def add_cron_job(
        self,
        job_id: str,
        func: Callable,
        name: str = None,
        **cron_kwargs
    ) -> bool:
        if self._scheduler.get_job(job_id):
            logger.warning(f"Job {job_id} 已存在，跳过添加")
            return False
        
        trigger = CronTrigger(**cron_kwargs)
        
        self._scheduler.add_job(
            func=func,
            trigger=trigger,
            id=job_id,
            name=name or job_id,
            replace_existing=True
        )
        
        logger.info(f"已添加 Cron Job: {job_id} - {name}")
        return True

    def add_interval_job(
        self,
        job_id: str,
        func: Callable,
        name: str = None,
        **interval_kwargs
    ) -> bool:
        if self._scheduler.get_job(job_id):
            logger.warning(f"Job {job_id} 已存在，跳过添加")
            return False
        
        trigger = IntervalTrigger(**interval_kwargs)
        
        self._scheduler.add_job(
            func=func,
            trigger=trigger,
            id=job_id,
            name=name or job_id,
            replace_existing=True
        )
        
        logger.info(f"已添加 Interval Job: {job_id} - {name}")
        return True

    def add_date_job(
        self,
        job_id: str,
        func: Callable,
        run_date: datetime,
        name: str = None
    ) -> bool:
        if self._scheduler.get_job(job_id):
            logger.warning(f"Job {job_id} 已存在，跳过添加")
            return False
        
        self._scheduler.add_job(
            func=func,
            trigger='date',
            run_date=run_date,
            id=job_id,
            name=name or job_id,
            replace_existing=True
        )
        
        logger.info(f"已添加 Date Job: {job_id} - {name}, 执行时间: {run_date}")
        return True

    def remove_job(self, job_id: str) -> bool:
        if not self._scheduler.get_job(job_id):
            logger.warning(f"Job {job_id} 不存在")
            return False
        
        self._scheduler.remove_job(job_id)
        logger.info(f"已移除 Job: {job_id}")
        return True

    def pause_job(self, job_id: str) -> bool:
        if not self._scheduler.get_job(job_id):
            logger.warning(f"Job {job_id} 不存在")
            return False
        
        self._scheduler.pause_job(job_id)
        logger.info(f"已暂停 Job: {job_id}")
        return True

    def resume_job(self, job_id: str) -> bool:
        if not self._scheduler.get_job(job_id):
            logger.warning(f"Job {job_id} 不存在")
            return False
        
        self._scheduler.resume_job(job_id)
        logger.info(f"已恢复 Job: {job_id}")
        return True

    def get_all_jobs(self) -> list:
        if not self._scheduler:
            return []
        
        jobs = self._scheduler.get_jobs()
        return [
            {
                "id": job.id,
                "name": job.name,
                "next_run_time": job.next_run_time.isoformat() if job.next_run_time else None,
                "trigger": str(job.trigger)
            }
            for job in jobs
        ]

    def run_job_now(self, job_id: str) -> bool:
        job = self._scheduler.get_job(job_id)
        if not job:
            logger.warning(f"Job {job_id} 不存在")
            return False
        
        self._scheduler.modify_job(job_id, next_run_time=datetime.now())
        logger.info(f"已触发 Job {job_id} 立即执行")
        return True

    def _send_hearing_reminders(self):
        logger.info("执行每日开庭提醒任务...")
        
        try:
            with get_session() as session:
                case_service = CaseService(session)
                notification_service = NotificationService(session)
                
                tomorrow = datetime.now() + timedelta(days=1)
                
                from sqlalchemy import and_
                from models import Case, User
                
                upcoming_cases = session.query(Case).filter(
                    and_(
                        Case.status.in_([CaseStatus.ASSIGNED, CaseStatus.HEARING]),
                        Case.hearing_date >= datetime.now(),
                        Case.hearing_date <= tomorrow + timedelta(hours=24)
                    )
                ).all()
                
                count = 0
                for case in upcoming_cases:
                    if case.judge and case.judge.id:
                        try:
                            notification_service.create_hearing_reminder(
                                case=case,
                                judge=case.judge,
                                days_before=1
                            )
                            count += 1
                        except Exception as e:
                            logger.error(f"发送开庭提醒失败 - 案件 {case.id}: {e}")
                
                logger.info(f"开庭提醒任务完成，已发送 {count} 条提醒")
                
        except Exception as e:
            logger.error(f"执行开庭提醒任务失败: {e}")

    def _check_deadlines(self):
        logger.info("执行每日审限检查任务...")
        
        try:
            with get_session() as session:
                case_service = CaseService(session)
                notification_service = NotificationService(session)
                
                approaching_cases = case_service.get_cases_approaching_deadline(days_before=7)
                
                count = 0
                for case in approaching_cases:
                    if case.judge and case.judge.id:
                        try:
                            notification_service.create_deadline_warning(
                                case=case,
                                judge=case.judge,
                                days_before=7
                            )
                            count += 1
                        except Exception as e:
                            logger.error(f"发送审限预警失败 - 案件 {case.id}: {e}")
                
                overdue_cases = case_service.get_overdue_cases()
                
                overdue_count = 0
                for case in overdue_cases:
                    if case.judge and case.judge.id:
                        try:
                            notification_service.create_deadline_warning(
                                case=case,
                                judge=case.judge,
                                days_before=0
                            )
                            overdue_count += 1
                        except Exception as e:
                            logger.error(f"发送逾期警告失败 - 案件 {case.id}: {e}")
                
                logger.info(f"审限检查任务完成，已发送 {count} 条预警，{overdue_count} 条逾期警告")
                
        except Exception as e:
            logger.error(f"执行审限检查任务失败: {e}")

    def _check_todo_reminders(self):
        logger.info("执行待办提醒检查任务...")
        
        try:
            with get_session() as session:
                notification_service = NotificationService(session)
                notification_service.run_scheduled_notifications()
                
                logger.info("待办提醒检查任务完成")
                
        except Exception as e:
            logger.error(f"执行待办提醒任务失败: {e}")

    def _send_reservation_reminders(self):
        logger.info("执行每日预约提醒任务...")
        
        try:
            with get_session() as session:
                from models import RoomReservation, ReservationStatus, User
                from sqlalchemy import and_
                from datetime import timedelta as td
                
                tomorrow_start = datetime.now() + td(days=1)
                tomorrow_end = tomorrow_start + td(hours=24)
                
                upcoming_reservations = session.query(RoomReservation).filter(
                    and_(
                        RoomReservation.status == ReservationStatus.CONFIRMED,
                        RoomReservation.start_time >= tomorrow_start,
                        RoomReservation.start_time <= tomorrow_end
                    )
                ).all()
                
                count = 0
                for reservation in upcoming_reservations:
                    if reservation.user and reservation.user.id and reservation.user.email:
                        try:
                            notification_service = NotificationService(session)
                            notification_service.create_message(
                                recipient_id=reservation.user.id,
                                subject=f"预约提醒: 明日 {reservation.room.name} 预约",
                                content=f"""
                                尊敬的 {reservation.user.name}：
                                
                                您预约的房间 {reservation.room.name} 将于明日使用。
                                
                                预约信息：
                                - 房间：{reservation.room.name}
                                - 开始时间：{reservation.start_time.strftime('%Y-%m-%d %H:%M')}
                                - 结束时间：{reservation.end_time.strftime('%Y-%m-%d %H:%M')}
                                - 用途：{reservation.purpose or '未填写'}
                                
                                请提前准备，准时到场。签到二维码可在预约详情中查看。
                                
                                此消息由系统自动发送，请勿回复。
                                """,
                                message_type="system"
                            )
                            count += 1
                        except Exception as e:
                            logger.error(f"发送预约提醒失败 - 预约 {reservation.id}: {e}")
                
                logger.info(f"预约提醒任务完成，已发送 {count} 条提醒")
                
        except Exception as e:
            logger.error(f"执行预约提醒任务失败: {e}")

    def schedule_hearing_reminder(
        self,
        case_id: int,
        hearing_date: datetime,
        judge_id: int,
        days_before: int = 3
    ) -> bool:
        reminder_date = hearing_date - timedelta(days=days_before)
        
        if reminder_date < datetime.now():
            logger.warning("提醒时间已过，跳过调度")
            return False
        
        job_id = f"hearing_reminder_case_{case_id}_d{days_before}"
        
        def send_reminder():
            with get_session() as session:
                from models import Case, User
                case = session.query(Case).filter(Case.id == case_id).first()
                judge = session.query(User).filter(User.id == judge_id).first()
                
                if case and judge:
                    notification_service = NotificationService(session)
                    notification_service.create_hearing_reminder(case, judge, days_before)
        
        return self.add_date_job(
            job_id=job_id,
            func=send_reminder,
            run_date=reminder_date,
            name=f"开庭提醒 - 案件 {case_id}"
        )

    def schedule_todo_reminder(
        self,
        todo_id: int,
        due_date: datetime,
        user_id: int,
        reminder_days: int = 1
    ) -> bool:
        reminder_date = due_date - timedelta(days=reminder_days)
        
        if reminder_date < datetime.now():
            logger.warning("提醒时间已过，跳过调度")
            return False
        
        job_id = f"todo_reminder_{todo_id}_d{reminder_days}"
        
        def send_reminder():
            with get_session() as session:
                from models import Todo, User
                todo = session.query(Todo).filter(Todo.id == todo_id).first()
                user = session.query(User).filter(User.id == user_id).first()
                
                if todo and user and todo.status == "pending":
                    notification_service = NotificationService(session)
                    notification_service.create_message(
                        recipient_id=user.id,
                        subject=f"待办事项提醒: {todo.title}",
                        content=f"""
                        尊敬的 {user.name}：
                        
                        您有待办事项即将到期：
                        
                        - 标题：{todo.title}
                        - 描述：{todo.description or '无'}
                        - 优先级：{todo.priority}
                        - 截止日期：{todo.due_date.strftime('%Y-%m-%d %H:%M') if todo.due_date else '未设置'}
                        
                        请及时处理。
                        
                        此消息由系统自动发送，请勿回复。
                        """,
                        message_type="system",
                        related_todo_id=todo.id
                    )
        
        return self.add_date_job(
            job_id=job_id,
            func=send_reminder,
            run_date=reminder_date,
            name=f"待办提醒 - {todo_id}"
        )


scheduler_service = SchedulerService()


def start_scheduler():
    scheduler_service.start()


def stop_scheduler():
    scheduler_service.stop()
