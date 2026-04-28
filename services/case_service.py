from datetime import datetime, date
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
import uuid

from models import (
    Case, CaseStatus, CaseType, CaseStatusHistory, 
    CaseDocument, User
)


class CaseService:
    def __init__(self, db_session: Session):
        self.db = db_session

    def generate_case_number(self, case_type: CaseType, year: int = None) -> str:
        if year is None:
            year = datetime.now().year
        
        type_prefix = {
            CaseType.CIVIL: "民初",
            CaseType.CRIMINAL: "刑初",
            CaseType.ADMINISTRATIVE: "行初",
            CaseType.EXECUTION: "执"
        }.get(case_type, "民初")
        
        count = self.db.query(Case).filter(
            and_(
                Case.case_type == case_type,
                Case.filing_date >= date(year, 1, 1),
                Case.filing_date < date(year + 1, 1, 1)
            )
        ).count() + 1
        
        return f"({year}){type_prefix}字第{count:04d}号"

    def create_case(
        self,
        title: str,
        case_type: CaseType,
        plaintiff: str = None,
        defendant: str = None,
        third_party: str = None,
        subject_matter: str = None,
        claim_amount: float = 0,
        description: str = None,
        judge_id: int = None,
        assignee_id: int = None,
        filing_date: date = None
    ) -> Case:
        if filing_date is None:
            filing_date = date.today()
        
        case_number = self.generate_case_number(case_type, filing_date.year)
        
        case = Case(
            case_number=case_number,
            title=title,
            case_type=case_type,
            status=CaseStatus.REGISTERED,
            plaintiff=plaintiff,
            defendant=defendant,
            third_party=third_party,
            subject_matter=subject_matter,
            claim_amount=claim_amount,
            description=description,
            judge_id=judge_id,
            assignee_id=assignee_id,
            filing_date=filing_date
        )
        
        self.db.add(case)
        self.db.flush()
        
        self._add_status_history(
            case_id=case.id,
            from_status=None,
            to_status=CaseStatus.REGISTERED,
            changed_by=None,
            reason="案件立案"
        )
        
        return case

    def get_case_by_id(self, case_id: int) -> Optional[Case]:
        return self.db.query(Case).filter(Case.id == case_id).first()

    def get_case_by_number(self, case_number: str) -> Optional[Case]:
        return self.db.query(Case).filter(Case.case_number == case_number).first()

    def search_cases(
        self,
        keyword: str = None,
        case_type: CaseType = None,
        status: CaseStatus = None,
        judge_id: int = None,
        assignee_id: int = None,
        start_date: date = None,
        end_date: date = None,
        page: int = 1,
        page_size: int = 20
    ) -> Dict[str, Any]:
        query = self.db.query(Case)
        
        if keyword:
            query = query.filter(
                or_(
                    Case.title.ilike(f"%{keyword}%"),
                    Case.case_number.ilike(f"%{keyword}%"),
                    Case.plaintiff.ilike(f"%{keyword}%"),
                    Case.defendant.ilike(f"%{keyword}%")
                )
            )
        
        if case_type:
            query = query.filter(Case.case_type == case_type)
        
        if status:
            query = query.filter(Case.status == status)
        
        if judge_id:
            query = query.filter(Case.judge_id == judge_id)
        
        if assignee_id:
            query = query.filter(Case.assignee_id == assignee_id)
        
        if start_date:
            query = query.filter(Case.filing_date >= start_date)
        
        if end_date:
            query = query.filter(Case.filing_date <= end_date)
        
        total = query.count()
        
        cases = query.order_by(Case.created_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()
        
        return {
            "cases": cases,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size
        }

    def assign_case(
        self,
        case_id: int,
        judge_id: int,
        assignee_id: int = None,
        changed_by: int = None
    ) -> Case:
        case = self.get_case_by_id(case_id)
        if not case:
            raise ValueError(f"案件不存在: {case_id}")
        
        old_status = case.status
        case.judge_id = judge_id
        case.assignee_id = assignee_id
        case.status = CaseStatus.ASSIGNED
        
        self._add_status_history(
            case_id=case.id,
            from_status=old_status,
            to_status=CaseStatus.ASSIGNED,
            changed_by=changed_by,
            reason="案件分案"
        )
        
        return case

    def start_hearing(
        self,
        case_id: int,
        hearing_date: datetime = None,
        changed_by: int = None
    ) -> Case:
        case = self.get_case_by_id(case_id)
        if not case:
            raise ValueError(f"案件不存在: {case_id}")
        
        old_status = case.status
        case.status = CaseStatus.HEARING
        if hearing_date:
            case.hearing_date = hearing_date
        
        self._add_status_history(
            case_id=case.id,
            from_status=old_status,
            to_status=CaseStatus.HEARING,
            changed_by=changed_by,
            reason="开始审理"
        )
        
        return case

    def pause_case(
        self,
        case_id: int,
        reason: str = None,
        changed_by: int = None
    ) -> Case:
        case = self.get_case_by_id(case_id)
        if not case:
            raise ValueError(f"案件不存在: {case_id}")
        
        old_status = case.status
        case.status = CaseStatus.PENDING
        
        self._add_status_history(
            case_id=case.id,
            from_status=old_status,
            to_status=CaseStatus.PENDING,
            changed_by=changed_by,
            reason=f"案件中止: {reason}" if reason else "案件中止"
        )
        
        return case

    def close_case(
        self,
        case_id: int,
        close_reason: str = None,
        changed_by: int = None
    ) -> Case:
        case = self.get_case_by_id(case_id)
        if not case:
            raise ValueError(f"案件不存在: {case_id}")
        
        old_status = case.status
        case.status = CaseStatus.CLOSED
        
        self._add_status_history(
            case_id=case.id,
            from_status=old_status,
            to_status=CaseStatus.CLOSED,
            changed_by=changed_by,
            reason=f"案件结案: {close_reason}" if close_reason else "案件结案"
        )
        
        return case

    def archive_case(
        self,
        case_id: int,
        changed_by: int = None
    ) -> Case:
        case = self.get_case_by_id(case_id)
        if not case:
            raise ValueError(f"案件不存在: {case_id}")
        
        if case.status != CaseStatus.CLOSED:
            raise ValueError("只有已结案的案件才能归档")
        
        old_status = case.status
        case.status = CaseStatus.ARCHIVED
        
        for doc in case.documents:
            doc.is_archived = True
        
        self._add_status_history(
            case_id=case.id,
            from_status=old_status,
            to_status=CaseStatus.ARCHIVED,
            changed_by=changed_by,
            reason="案件归档"
        )
        
        return case

    def add_document(
        self,
        case_id: int,
        document_type: str,
        title: str,
        file_path: str,
        file_size: int = None,
        uploaded_by: int = None
    ) -> CaseDocument:
        case = self.get_case_by_id(case_id)
        if not case:
            raise ValueError(f"案件不存在: {case_id}")
        
        doc = CaseDocument(
            case_id=case_id,
            document_type=document_type,
            title=title,
            file_path=file_path,
            file_size=file_size,
            uploaded_by=uploaded_by
        )
        
        self.db.add(doc)
        return doc

    def get_status_history(self, case_id: int) -> List[CaseStatusHistory]:
        return self.db.query(CaseStatusHistory).filter(
            CaseStatusHistory.case_id == case_id
        ).order_by(CaseStatusHistory.created_at.asc()).all()

    def _add_status_history(
        self,
        case_id: int,
        from_status: Optional[CaseStatus],
        to_status: CaseStatus,
        changed_by: Optional[int],
        reason: str
    ) -> CaseStatusHistory:
        history = CaseStatusHistory(
            case_id=case_id,
            from_status=from_status,
            to_status=to_status,
            changed_by=changed_by,
            change_reason=reason
        )
        self.db.add(history)
        return history

    def update_case_deadline(
        self,
        case_id: int,
        deadline: date,
        changed_by: int = None
    ) -> Case:
        case = self.get_case_by_id(case_id)
        if not case:
            raise ValueError(f"案件不存在: {case_id}")
        
        case.deadline = deadline
        return case

    def get_cases_approaching_deadline(self, days_before: int = 7) -> List[Case]:
        from datetime import timedelta
        
        target_date = date.today() + timedelta(days=days_before)
        
        return self.db.query(Case).filter(
            and_(
                Case.status.in_([CaseStatus.ASSIGNED, CaseStatus.HEARING, CaseStatus.PENDING]),
                Case.deadline <= target_date,
                Case.deadline >= date.today()
            )
        ).all()

    def get_overdue_cases(self) -> List[Case]:
        return self.db.query(Case).filter(
            and_(
                Case.status.in_([CaseStatus.ASSIGNED, CaseStatus.HEARING, CaseStatus.PENDING]),
                Case.deadline < date.today()
            )
        ).all()
