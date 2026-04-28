from datetime import datetime, date
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_

from models import CourtFee, FeeStatus, FeeHistory, Case


class FeeService:
    FEE_RATES = {
        "财产案件": [
            (0, 10000, 50, 0),
            (10000, 100000, 0.025, -200),
            (100000, 200000, 0.02, 300),
            (200000, 500000, 0.015, 1300),
            (500000, 1000000, 0.01, 3800),
            (1000000, 2000000, 0.009, 4800),
            (2000000, 5000000, 0.008, 6800),
            (5000000, 10000000, 0.007, 11800),
            (10000000, 20000000, 0.006, 21800),
            (20000000, float('inf'), 0.005, 41800)
        ],
        "离婚案件": [
            (0, 200000, 50, 0),
            (200000, float('inf'), 0.005, -950)
        ],
        "侵害人格权案件": [
            (0, 50000, 100, 0),
            (50000, 100000, 0.01, -400),
            (100000, float('inf'), 0.005, 100)
        ],
        "知识产权民事案件": [
            (0, float('inf'), 500, 0)
        ],
        "劳动争议案件": [
            (0, float('inf'), 10, 0)
        ],
        "行政案件": [
            (0, float('inf'), 50, 0)
        ]
    }

    def __init__(self, db_session: Session):
        self.db = db_session

    def calculate_fee(self, claim_amount: float, fee_type: str = "财产案件") -> float:
        if fee_type not in self.FEE_RATES:
            fee_type = "财产案件"
        
        for min_amount, max_amount, rate, base in self.FEE_RATES[fee_type]:
            if min_amount < claim_amount <= max_amount:
                if rate < 1:
                    return round(claim_amount * rate + base, 2)
                else:
                    return round(rate, 2)
        
        return 50.0

    def create_fee(
        self,
        case_id: int,
        fee_type: str = "财产案件",
        claim_amount: float = 0,
        estimated_amount: float = None
    ) -> CourtFee:
        case = self.db.query(Case).filter(Case.id == case_id).first()
        if not case:
            raise ValueError(f"案件不存在: {case_id}")
        
        if estimated_amount is None:
            estimated_amount = self.calculate_fee(claim_amount, fee_type)
        
        fee = CourtFee(
            case_id=case_id,
            fee_type=fee_type,
            estimated_amount=estimated_amount,
            frozen_amount=estimated_amount,
            remaining_amount=estimated_amount,
            status=FeeStatus.UNPAID
        )
        
        self.db.add(fee)
        self.db.flush()
        
        self._add_fee_history(
            fee_id=fee.id,
            action="冻结",
            amount=estimated_amount,
            previous_remaining=0,
            new_remaining=estimated_amount,
            notes="根据诉讼标的额冻结诉讼费预交额度"
        )
        
        return fee

    def get_fee_by_id(self, fee_id: int) -> Optional[CourtFee]:
        return self.db.query(CourtFee).filter(CourtFee.id == fee_id).first()

    def get_fees_by_case(self, case_id: int) -> List[CourtFee]:
        return self.db.query(CourtFee).filter(
            CourtFee.case_id == case_id
        ).order_by(CourtFee.created_at.desc()).all()

    def pay_fee(
        self,
        fee_id: int,
        amount: float,
        payer_id: int = None,
        payment_date: date = None
    ) -> CourtFee:
        fee = self.get_fee_by_id(fee_id)
        if not fee:
            raise ValueError(f"诉讼费记录不存在: {fee_id}")
        
        if amount <= 0:
            raise ValueError("缴费金额必须大于0")
        
        if payment_date is None:
            payment_date = date.today()
        
        previous_paid = fee.paid_amount
        previous_remaining = fee.remaining_amount
        
        fee.paid_amount += amount
        fee.remaining_amount -= amount
        fee.payer_id = payer_id
        fee.payment_date = payment_date
        
        if fee.paid_amount >= fee.estimated_amount:
            fee.status = FeeStatus.PAID
            fee.frozen_amount = 0
        elif fee.paid_amount > 0:
            fee.status = FeeStatus.PARTIAL
        
        self._add_fee_history(
            fee_id=fee.id,
            action="缴费",
            amount=amount,
            previous_remaining=previous_remaining,
            new_remaining=fee.remaining_amount,
            operator_id=payer_id,
            notes=f"缴纳诉讼费 {amount} 元"
        )
        
        return fee

    def request_refund(
        self,
        fee_id: int,
        amount: float,
        reason: str = None,
        operator_id: int = None
    ) -> CourtFee:
        fee = self.get_fee_by_id(fee_id)
        if not fee:
            raise ValueError(f"诉讼费记录不存在: {fee_id}")
        
        if amount <= 0:
            raise ValueError("退费金额必须大于0")
        
        if fee.status == FeeStatus.UNPAID:
            raise ValueError("未缴费的案件不能申请退费")
        
        available_amount = fee.paid_amount - fee.refunded_amount
        if amount > available_amount:
            raise ValueError(
                f"退费金额超过可退金额。可退金额: {available_amount} 元, 申请退费: {amount} 元"
            )
        
        previous_refunded = fee.refunded_amount
        previous_remaining = fee.remaining_amount
        
        fee.refunded_amount += amount
        fee.remaining_amount += amount
        
        self._add_fee_history(
            fee_id=fee.id,
            action="退费",
            amount=amount,
            previous_remaining=previous_remaining,
            new_remaining=fee.remaining_amount,
            operator_id=operator_id,
            notes=f"退还诉讼费 {amount} 元。{reason or ''}"
        )
        
        return fee

    def check_overpayment(self, fee_id: int) -> bool:
        fee = self.get_fee_by_id(fee_id)
        if not fee:
            return False
        
        total_paid = fee.paid_amount - fee.refunded_amount
        return total_paid > fee.estimated_amount

    def get_overpaid_fees(self) -> List[CourtFee]:
        return self.db.query(CourtFee).filter(
            CourtFee.paid_amount - CourtFee.refunded_amount > CourtFee.estimated_amount
        ).all()

    def get_fee_history(self, fee_id: int) -> List[FeeHistory]:
        return self.db.query(FeeHistory).filter(
            FeeHistory.fee_id == fee_id
        ).order_by(FeeHistory.created_at.asc()).all()

    def get_case_fee_summary(self, case_id: int) -> Dict[str, float]:
        fees = self.get_fees_by_case(case_id)
        
        total_estimated = sum(f.estimated_amount for f in fees)
        total_paid = sum(f.paid_amount for f in fees)
        total_refunded = sum(f.refunded_amount for f in fees)
        total_remaining = sum(f.remaining_amount for f in fees)
        total_frozen = sum(f.frozen_amount for f in fees)
        
        return {
            "case_id": case_id,
            "total_estimated": total_estimated,
            "total_paid": total_paid,
            "total_refunded": total_refunded,
            "net_paid": total_paid - total_refunded,
            "total_remaining": total_remaining,
            "total_frozen": total_frozen
        }

    def update_fee_status(self, fee_id: int, new_status: FeeStatus, operator_id: int = None) -> CourtFee:
        fee = self.get_fee_by_id(fee_id)
        if not fee:
            raise ValueError(f"诉讼费记录不存在: {fee_id}")
        
        old_status = fee.status
        fee.status = new_status
        
        self._add_fee_history(
            fee_id=fee.id,
            action="状态变更",
            amount=0,
            previous_remaining=fee.remaining_amount,
            new_remaining=fee.remaining_amount,
            operator_id=operator_id,
            notes=f"状态从 {old_status.value} 变更为 {new_status.value}"
        )
        
        return fee

    def _add_fee_history(
        self,
        fee_id: int,
        action: str,
        amount: float,
        previous_remaining: float,
        new_remaining: float,
        operator_id: int = None,
        notes: str = None
    ) -> FeeHistory:
        history = FeeHistory(
            fee_id=fee_id,
            action=action,
            amount=amount,
            previous_remaining=previous_remaining,
            new_remaining=new_remaining,
            operator_id=operator_id,
            notes=notes
        )
        self.db.add(history)
        return history

    def search_fees(
        self,
        case_id: int = None,
        status: FeeStatus = None,
        start_date: date = None,
        end_date: date = None,
        page: int = 1,
        page_size: int = 20
    ) -> Dict[str, Any]:
        query = self.db.query(CourtFee)
        
        if case_id:
            query = query.filter(CourtFee.case_id == case_id)
        
        if status:
            query = query.filter(CourtFee.status == status)
        
        if start_date:
            query = query.filter(CourtFee.created_at >= start_date)
        
        if end_date:
            query = query.filter(CourtFee.created_at <= end_date)
        
        total = query.count()
        
        fees = query.order_by(CourtFee.created_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()
        
        return {
            "fees": fees,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size
        }
