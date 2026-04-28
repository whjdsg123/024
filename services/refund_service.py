from datetime import datetime
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from models import (
    CourtFee, FeeStatus, FeeHistory,
    RefundRequest, RefundStatus, RefundType,
    Case, User
)


class RefundService:
    REFUND_APPROVAL_ROLES = ["审管办", "财务", "管理员"]
    REFUND_EXECUTE_ROLES = ["财务", "管理员"]

    def __init__(self, db_session: Session):
        self.db = db_session

    def create_refund_request(
        self,
        fee_id: int,
        requester_id: int,
        refund_type: RefundType,
        requested_amount: float,
        request_reason: str = None,
        supporting_documents: str = None
    ) -> RefundRequest:
        fee = self.db.query(CourtFee).filter(CourtFee.id == fee_id).first()
        if not fee:
            raise ValueError(f"诉讼费记录不存在: {fee_id}")
        
        requester = self.db.query(User).filter(User.id == requester_id).first()
        if not requester:
            raise ValueError(f"申请人不存在: {requester_id}")
        
        if fee.status == FeeStatus.UNPAID:
            raise ValueError("未缴费的案件不能申请退费")
        
        available_amount = fee.paid_amount - fee.refunded_amount
        if requested_amount <= 0:
            raise ValueError("退费金额必须大于0")
        
        if requested_amount > available_amount:
            raise ValueError(
                f"申请退费金额超过可退金额。可退金额: {available_amount} 元, 申请金额: {requested_amount} 元"
            )
        
        pending_requests = self.db.query(RefundRequest).filter(
            and_(
                RefundRequest.fee_id == fee_id,
                RefundRequest.status.in_([
                    RefundStatus.DRAFT,
                    RefundStatus.SUBMITTED,
                    RefundStatus.REVIEWING,
                    RefundStatus.APPROVED
                ])
            )
        ).all()
        
        if pending_requests:
            pending_total = sum(r.requested_amount for r in pending_requests)
            remaining_available = available_amount - pending_total
            if requested_amount > remaining_available:
                raise ValueError(
                    f"存在未完成的退费申请。剩余可申请金额: {remaining_available} 元"
                )
        
        refund_request = RefundRequest(
            fee_id=fee_id,
            case_id=fee.case_id,
            refund_type=refund_type,
            requested_amount=requested_amount,
            approved_amount=0,
            request_reason=request_reason,
            supporting_documents=supporting_documents,
            status=RefundStatus.DRAFT,
            requester_id=requester_id
        )
        
        self.db.add(refund_request)
        return refund_request

    def get_refund_request_by_id(self, request_id: int) -> Optional[RefundRequest]:
        return self.db.query(RefundRequest).filter(
            RefundRequest.id == request_id
        ).first()

    def submit_refund_request(
        self,
        request_id: int,
        submitter_id: int = None
    ) -> RefundRequest:
        request = self.get_refund_request_by_id(request_id)
        if not request:
            raise ValueError(f"退费申请不存在: {request_id}")
        
        if request.status != RefundStatus.DRAFT:
            raise ValueError("只有草稿状态的申请才能提交")
        
        request.status = RefundStatus.SUBMITTED
        request.submitted_at = datetime.utcnow()
        
        return request

    def start_review(
        self,
        request_id: int,
        reviewer_id: int
    ) -> RefundRequest:
        request = self.get_refund_request_by_id(request_id)
        if not request:
            raise ValueError(f"退费申请不存在: {request_id}")
        
        if request.status != RefundStatus.SUBMITTED:
            raise ValueError("只有已提交状态的申请才能开始审核")
        
        reviewer = self.db.query(User).filter(User.id == reviewer_id).first()
        if not reviewer:
            raise ValueError(f"审核人不存在: {reviewer_id}")
        
        if reviewer.role not in self.REFUND_APPROVAL_ROLES:
            raise ValueError(f"您没有审核权限。需要角色: {self.REFUND_APPROVAL_ROLES}")
        
        request.status = RefundStatus.REVIEWING
        request.reviewer_id = reviewer_id
        
        return request

    def approve_refund(
        self,
        request_id: int,
        reviewer_id: int,
        approved_amount: float = None,
        review_comments: str = None
    ) -> RefundRequest:
        request = self.get_refund_request_by_id(request_id)
        if not request:
            raise ValueError(f"退费申请不存在: {request_id}")
        
        if request.status not in [RefundStatus.SUBMITTED, RefundStatus.REVIEWING]:
            raise ValueError("只有已提交或审核中的申请才能审核通过")
        
        reviewer = self.db.query(User).filter(User.id == reviewer_id).first()
        if not reviewer:
            raise ValueError(f"审核人不存在: {reviewer_id}")
        
        if reviewer.role not in self.REFUND_APPROVAL_ROLES:
            raise ValueError(f"您没有审核权限。需要角色: {self.REFUND_APPROVAL_ROLES}")
        
        fee = self.db.query(CourtFee).filter(CourtFee.id == request.fee_id).first()
        if not fee:
            raise ValueError(f"诉讼费记录不存在: {request.fee_id}")
        
        available_amount = fee.paid_amount - fee.refunded_amount
        
        if approved_amount is None:
            approved_amount = request.requested_amount
        
        if approved_amount <= 0:
            raise ValueError("批准金额必须大于0")
        
        if approved_amount > available_amount:
            raise ValueError(
                f"批准金额超过可退金额。可退金额: {available_amount} 元, 批准金额: {approved_amount} 元"
            )
        
        if approved_amount > request.requested_amount:
            raise ValueError("批准金额不能超过申请金额")
        
        request.status = RefundStatus.APPROVED
        request.reviewer_id = reviewer_id
        request.approved_amount = approved_amount
        request.review_comments = review_comments
        request.reviewed_at = datetime.utcnow()
        
        return request

    def reject_refund(
        self,
        request_id: int,
        reviewer_id: int,
        review_comments: str = None
    ) -> RefundRequest:
        request = self.get_refund_request_by_id(request_id)
        if not request:
            raise ValueError(f"退费申请不存在: {request_id}")
        
        if request.status not in [RefundStatus.SUBMITTED, RefundStatus.REVIEWING]:
            raise ValueError("只有已提交或审核中的申请才能审核驳回")
        
        reviewer = self.db.query(User).filter(User.id == reviewer_id).first()
        if not reviewer:
            raise ValueError(f"审核人不存在: {reviewer_id}")
        
        if reviewer.role not in self.REFUND_APPROVAL_ROLES:
            raise ValueError(f"您没有审核权限。需要角色: {self.REFUND_APPROVAL_ROLES}")
        
        request.status = RefundStatus.REJECTED
        request.reviewer_id = reviewer_id
        request.review_comments = review_comments
        request.reviewed_at = datetime.utcnow()
        
        return request

    def execute_refund(
        self,
        request_id: int,
        executor_id: int,
        execute_comments: str = None
    ) -> RefundRequest:
        request = self.get_refund_request_by_id(request_id)
        if not request:
            raise ValueError(f"退费申请不存在: {request_id}")
        
        if request.status != RefundStatus.APPROVED:
            raise ValueError("只有已批准状态的申请才能执行退费")
        
        executor = self.db.query(User).filter(User.id == executor_id).first()
        if not executor:
            raise ValueError(f"执行人不存在: {executor_id}")
        
        if executor.role not in self.REFUND_EXECUTE_ROLES:
            raise ValueError(f"您没有执行权限。需要角色: {self.REFUND_EXECUTE_ROLES}")
        
        fee = self.db.query(CourtFee).filter(CourtFee.id == request.fee_id).first()
        if not fee:
            raise ValueError(f"诉讼费记录不存在: {request.fee_id}")
        
        available_amount = fee.paid_amount - fee.refunded_amount
        if request.approved_amount > available_amount:
            raise ValueError(
                f"退费金额超过可退金额。可退金额: {available_amount} 元, 退费金额: {request.approved_amount} 元"
            )
        
        previous_remaining = fee.remaining_amount
        
        fee.refunded_amount += request.approved_amount
        fee.remaining_amount += request.approved_amount
        fee.refund_date = date.today()
        
        if fee.paid_amount - fee.refunded_amount <= 0:
            fee.status = FeeStatus.REFUNDED
        else:
            fee.status = FeeStatus.PARTIAL
        
        fee_history = FeeHistory(
            fee_id=fee.id,
            action="退费执行",
            amount=request.approved_amount,
            previous_remaining=previous_remaining,
            new_remaining=fee.remaining_amount,
            operator_id=executor_id,
            notes=f"执行退费 {request.approved_amount} 元。退费申请ID: {request_id}"
        )
        self.db.add(fee_history)
        
        request.status = RefundStatus.EXECUTED
        request.executor_id = executor_id
        request.execute_comments = execute_comments
        request.executed_at = datetime.utcnow()
        
        return request

    def get_refunds_by_requester(
        self,
        requester_id: int,
        status: RefundStatus = None
    ) -> List[RefundRequest]:
        query = self.db.query(RefundRequest).filter(
            RefundRequest.requester_id == requester_id
        )
        
        if status:
            query = query.filter(RefundRequest.status == status)
        
        return query.order_by(RefundRequest.created_at.desc()).all()

    def get_refunds_for_review(
        self,
        reviewer_id: int = None,
        include_pending: bool = True
    ) -> List[RefundRequest]:
        query = self.db.query(RefundRequest)
        
        if include_pending:
            query = query.filter(
                RefundRequest.status.in_([
                    RefundStatus.SUBMITTED,
                    RefundStatus.REVIEWING
                ])
            )
        else:
            query = query.filter(
                RefundRequest.status == RefundStatus.REVIEWING
            )
        
        if reviewer_id:
            query = query.filter(RefundRequest.reviewer_id == reviewer_id)
        
        return query.order_by(RefundRequest.submitted_at.asc()).all()

    def get_refunds_for_execution(self) -> List[RefundRequest]:
        return self.db.query(RefundRequest).filter(
            RefundRequest.status == RefundStatus.APPROVED
        ).order_by(RefundRequest.reviewed_at.asc()).all()

    def get_refunds_by_fee(self, fee_id: int) -> List[RefundRequest]:
        return self.db.query(RefundRequest).filter(
            RefundRequest.fee_id == fee_id
        ).order_by(RefundRequest.created_at.desc()).all()

    def get_refunds_by_case(self, case_id: int) -> List[RefundRequest]:
        return self.db.query(RefundRequest).filter(
            RefundRequest.case_id == case_id
        ).order_by(RefundRequest.created_at.desc()).all()

    def update_refund_request(
        self,
        request_id: int,
        requested_amount: float = None,
        request_reason: str = None,
        supporting_documents: str = None
    ) -> RefundRequest:
        request = self.get_refund_request_by_id(request_id)
        if not request:
            raise ValueError(f"退费申请不存在: {request_id}")
        
        if request.status != RefundStatus.DRAFT:
            raise ValueError("只有草稿状态的申请才能修改")
        
        fee = self.db.query(CourtFee).filter(CourtFee.id == request.fee_id).first()
        if not fee:
            raise ValueError(f"诉讼费记录不存在: {request.fee_id}")
        
        if requested_amount is not None:
            available_amount = fee.paid_amount - fee.refunded_amount
            if requested_amount <= 0:
                raise ValueError("退费金额必须大于0")
            if requested_amount > available_amount:
                raise ValueError(
                    f"申请退费金额超过可退金额。可退金额: {available_amount} 元"
                )
            request.requested_amount = requested_amount
        
        if request_reason is not None:
            request.request_reason = request_reason
        
        if supporting_documents is not None:
            request.supporting_documents = supporting_documents
        
        return request

    def delete_refund_request(self, request_id: int) -> bool:
        request = self.get_refund_request_by_id(request_id)
        if not request:
            return False
        
        if request.status != RefundStatus.DRAFT:
            raise ValueError("只有草稿状态的申请才能删除")
        
        self.db.delete(request)
        return True

    def search_refunds(
        self,
        case_id: int = None,
        fee_id: int = None,
        requester_id: int = None,
        status: RefundStatus = None,
        refund_type: RefundType = None,
        page: int = 1,
        page_size: int = 20
    ) -> Dict[str, Any]:
        query = self.db.query(RefundRequest)
        
        if case_id:
            query = query.filter(RefundRequest.case_id == case_id)
        
        if fee_id:
            query = query.filter(RefundRequest.fee_id == fee_id)
        
        if requester_id:
            query = query.filter(RefundRequest.requester_id == requester_id)
        
        if status:
            query = query.filter(RefundRequest.status == status)
        
        if refund_type:
            query = query.filter(RefundRequest.refund_type == refund_type)
        
        total = query.count()
        
        refunds = query.order_by(RefundRequest.created_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()
        
        return {
            "refunds": refunds,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size
        }

    def get_statistics(self) -> Dict[str, Any]:
        total = self.db.query(RefundRequest).count()
        
        by_status = self.db.query(
            RefundRequest.status,
            self.db.func.count(RefundRequest.id),
            self.db.func.sum(RefundRequest.requested_amount)
        ).group_by(RefundRequest.status).all()
        
        total_approved_amount = self.db.query(
            self.db.func.sum(RefundRequest.approved_amount)
        ).filter(
            RefundRequest.status.in_([RefundStatus.APPROVED, RefundStatus.EXECUTED])
        ).scalar() or 0
        
        total_executed_amount = self.db.query(
            self.db.func.sum(RefundRequest.approved_amount)
        ).filter(
            RefundRequest.status == RefundStatus.EXECUTED
        ).scalar() or 0
        
        return {
            "total_requests": total,
            "by_status": {
                s.value: {
                    "count": c,
                    "total_amount": a
                }
                for s, c, a in by_status
            },
            "total_approved_amount": total_approved_amount,
            "total_executed_amount": total_executed_amount
        }


from datetime import date
