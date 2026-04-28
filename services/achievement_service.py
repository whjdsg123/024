from datetime import datetime
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
import hashlib
import difflib

from models import JudicialAchievement, AchievementType, AchievementStatus, User


class PlagiarismChecker:
    @staticmethod
    def calculate_similarity(text1: str, text2: str) -> float:
        if not text1 or not text2:
            return 0.0
        
        normalized1 = PlagiarismChecker._normalize_text(text1)
        normalized2 = PlagiarismChecker._normalize_text(text2)
        
        similarity = difflib.SequenceMatcher(None, normalized1, normalized2).ratio()
        
        return similarity * 100

    @staticmethod
    def _normalize_text(text: str) -> str:
        import re
        text = re.sub(r'\s+', '', text)
        text = re.sub(r'[^\u4e00-\u9fa5a-zA-Z0-9]', '', text)
        return text.lower()

    @staticmethod
    def calculate_hash(text: str) -> str:
        normalized = PlagiarismChecker._normalize_text(text)
        return hashlib.sha256(normalized.encode('utf-8')).hexdigest()


class AchievementService:
    PLAGIARISM_THRESHOLD = 70.0
    HIGH_RISK_THRESHOLD = 85.0
    AUTO_BLOCK_THRESHOLD = 90.0

    def __init__(self, db_session: Session):
        self.db = db_session
        self.plagiarism_checker = PlagiarismChecker()

    def create_achievement(
        self,
        title: str,
        achievement_type: AchievementType,
        content: str,
        submitter_id: int,
        case_id: int = None,
        keywords: str = None
    ) -> JudicialAchievement:
        submitter = self.db.query(User).filter(User.id == submitter_id).first()
        if not submitter:
            raise ValueError(f"提交人不存在: {submitter_id}")
        
        achievement = JudicialAchievement(
            title=title,
            achievement_type=achievement_type,
            content=content,
            submitter_id=submitter_id,
            case_id=case_id,
            status=AchievementStatus.DRAFT,
            keywords=keywords
        )
        
        self.db.add(achievement)
        return achievement

    def get_achievement_by_id(self, achievement_id: int) -> Optional[JudicialAchievement]:
        return self.db.query(JudicialAchievement).filter(
            JudicialAchievement.id == achievement_id
        ).first()

    def submit_achievement(
        self,
        achievement_id: int,
        submitter_id: int = None,
        force_submit: bool = False
    ) -> JudicialAchievement:
        achievement = self.get_achievement_by_id(achievement_id)
        if not achievement:
            raise ValueError(f"司法成果不存在: {achievement_id}")
        
        if achievement.status != AchievementStatus.DRAFT:
            raise ValueError("只有草稿状态的成果才能提交")
        
        check_result = self.check_plagiarism(achievement_id)
        
        max_similarity = check_result['max_similarity']
        is_plagiarized = check_result['is_plagiarized']
        
        if max_similarity >= self.AUTO_BLOCK_THRESHOLD and not force_submit:
            most_similar = check_result.get('most_similar_id')
            raise ValueError(
                f"提交被拦截：检测到高度重复内容 (相似度 {max_similarity:.1f}%)。"
                f"请修改内容后重新提交，或联系审管办进行特殊审批。"
                f"相似成果ID: {most_similar}"
            )
        
        if max_similarity >= self.HIGH_RISK_THRESHOLD and not force_submit:
            pass
        
        achievement.status = AchievementStatus.SUBMITTED
        achievement.plagiarism_score = max_similarity
        achievement.is_plagiarized = is_plagiarized
        achievement.plagiarism_check_date = datetime.utcnow()
        
        return achievement

    def can_submit_with_high_similarity(
        self,
        achievement_id: int,
        reviewer_id: int
    ) -> Dict[str, Any]:
        achievement = self.get_achievement_by_id(achievement_id)
        if not achievement:
            raise ValueError(f"司法成果不存在: {achievement_id}")
        
        reviewer = self.db.query(User).filter(User.id == reviewer_id).first()
        if not reviewer:
            raise ValueError(f"审核人不存在: {reviewer_id}")
        
        if reviewer.role not in ["审管办", "管理员"]:
            raise ValueError("只有审管办或管理员可以审批高重复成果的提交")
        
        check_result = self.check_plagiarism(achievement_id)
        
        return {
            "achievement_id": achievement_id,
            "title": achievement.title,
            "plagiarism_score": check_result['max_similarity'],
            "is_plagiarized": check_result['is_plagiarized'],
            "similar_achievements": check_result.get('all_similarities', [])[:5],
            "can_force_submit": True,
            "reviewer_name": reviewer.name
        }

    def force_submit_achievement(
        self,
        achievement_id: int,
        reviewer_id: int,
        approval_reason: str
    ) -> JudicialAchievement:
        achievement = self.get_achievement_by_id(achievement_id)
        if not achievement:
            raise ValueError(f"司法成果不存在: {achievement_id}")
        
        reviewer = self.db.query(User).filter(User.id == reviewer_id).first()
        if not reviewer:
            raise ValueError(f"审核人不存在: {reviewer_id}")
        
        if reviewer.role not in ["审管办", "管理员"]:
            raise ValueError("只有审管办或管理员可以强制提交高重复成果")
        
        check_result = self.check_plagiarism(achievement_id)
        
        if check_result['max_similarity'] < self.HIGH_RISK_THRESHOLD:
            raise ValueError("该成果相似度不高，无需强制提交，请正常提交")
        
        achievement.status = AchievementStatus.SUBMITTED
        achievement.plagiarism_score = check_result['max_similarity']
        achievement.is_plagiarized = check_result['is_plagiarized']
        achievement.plagiarism_check_date = datetime.utcnow()
        
        if achievement.review_comments:
            achievement.review_comments = f"{achievement.review_comments}\n[强制提交审批: {reviewer.name} - {approval_reason}]"
        else:
            achievement.review_comments = f"[强制提交审批: {reviewer.name} - {approval_reason}]"
        
        return achievement

    def check_plagiarism(self, achievement_id: int) -> Dict[str, Any]:
        achievement = self.get_achievement_by_id(achievement_id)
        if not achievement:
            raise ValueError(f"司法成果不存在: {achievement_id}")
        
        existing_achievements = self.db.query(JudicialAchievement).filter(
            and_(
                JudicialAchievement.id != achievement_id,
                JudicialAchievement.status == AchievementStatus.APPROVED,
                JudicialAchievement.achievement_type == achievement.achievement_type
            )
        ).all()
        
        similarities = []
        max_similarity = 0.0
        most_similar_id = None
        
        for existing in existing_achievements:
            similarity = self.plagiarism_checker.calculate_similarity(
                achievement.content,
                existing.content
            )
            similarities.append({
                "achievement_id": existing.id,
                "title": existing.title,
                "similarity": similarity
            })
            
            if similarity > max_similarity:
                max_similarity = similarity
                most_similar_id = existing.id
        
        is_plagiarized = max_similarity >= self.PLAGIARISM_THRESHOLD
        
        return {
            "achievement_id": achievement_id,
            "max_similarity": max_similarity,
            "most_similar_id": most_similar_id,
            "is_plagiarized": is_plagiarized,
            "threshold": self.PLAGIARISM_THRESHOLD,
            "all_similarities": sorted(similarities, key=lambda x: x['similarity'], reverse=True)[:10]
        }

    def start_review(
        self,
        achievement_id: int,
        reviewer_id: int
    ) -> JudicialAchievement:
        achievement = self.get_achievement_by_id(achievement_id)
        if not achievement:
            raise ValueError(f"司法成果不存在: {achievement_id}")
        
        if achievement.status != AchievementStatus.SUBMITTED:
            raise ValueError("只有已提交状态的成果才能开始审核")
        
        reviewer = self.db.query(User).filter(User.id == reviewer_id).first()
        if not reviewer:
            raise ValueError(f"审核人不存在: {reviewer_id}")
        
        achievement.status = AchievementStatus.REVIEWING
        achievement.reviewer_id = reviewer_id
        
        return achievement

    def approve_achievement(
        self,
        achievement_id: int,
        reviewer_id: int,
        comments: str = None
    ) -> JudicialAchievement:
        achievement = self.get_achievement_by_id(achievement_id)
        if not achievement:
            raise ValueError(f"司法成果不存在: {achievement_id}")
        
        if achievement.status not in [AchievementStatus.SUBMITTED, AchievementStatus.REVIEWING]:
            raise ValueError("只有已提交或审核中的成果才能审核通过")
        
        achievement.status = AchievementStatus.APPROVED
        achievement.reviewer_id = reviewer_id
        achievement.review_comments = comments
        achievement.review_date = datetime.utcnow()
        
        return achievement

    def reject_achievement(
        self,
        achievement_id: int,
        reviewer_id: int,
        comments: str = None
    ) -> JudicialAchievement:
        achievement = self.get_achievement_by_id(achievement_id)
        if not achievement:
            raise ValueError(f"司法成果不存在: {achievement_id}")
        
        if achievement.status not in [AchievementStatus.SUBMITTED, AchievementStatus.REVIEWING]:
            raise ValueError("只有已提交或审核中的成果才能审核驳回")
        
        achievement.status = AchievementStatus.REJECTED
        achievement.reviewer_id = reviewer_id
        achievement.review_comments = comments
        achievement.review_date = datetime.utcnow()
        
        return achievement

    def get_achievements_by_submitter(
        self,
        submitter_id: int,
        status: AchievementStatus = None
    ) -> List[JudicialAchievement]:
        query = self.db.query(JudicialAchievement).filter(
            JudicialAchievement.submitter_id == submitter_id
        )
        
        if status:
            query = query.filter(JudicialAchievement.status == status)
        
        return query.order_by(JudicialAchievement.created_at.desc()).all()

    def get_achievements_for_review(
        self,
        reviewer_id: int = None,
        include_plagiarized: bool = False
    ) -> List[JudicialAchievement]:
        query = self.db.query(JudicialAchievement).filter(
            JudicialAchievement.status.in_([AchievementStatus.SUBMITTED, AchievementStatus.REVIEWING])
        )
        
        if reviewer_id:
            query = query.filter(JudicialAchievement.reviewer_id == reviewer_id)
        
        if not include_plagiarized:
            query = query.filter(
                or_(
                    JudicialAchievement.is_plagiarized == False,
                    JudicialAchievement.is_plagiarized == None
                )
            )
        
        return query.order_by(JudicialAchievement.created_at.asc()).all()

    def get_approved_achievements(
        self,
        achievement_type: AchievementType = None,
        submitter_id: int = None,
        keyword: str = None
    ) -> List[JudicialAchievement]:
        query = self.db.query(JudicialAchievement).filter(
            JudicialAchievement.status == AchievementStatus.APPROVED
        )
        
        if achievement_type:
            query = query.filter(JudicialAchievement.achievement_type == achievement_type)
        
        if submitter_id:
            query = query.filter(JudicialAchievement.submitter_id == submitter_id)
        
        if keyword:
            query = query.filter(
                or_(
                    JudicialAchievement.title.ilike(f"%{keyword}%"),
                    JudicialAchievement.keywords.ilike(f"%{keyword}%"),
                    JudicialAchievement.content.ilike(f"%{keyword}%")
                )
            )
        
        return query.order_by(JudicialAchievement.review_date.desc()).all()

    def update_achievement(
        self,
        achievement_id: int,
        title: str = None,
        content: str = None,
        keywords: str = None
    ) -> JudicialAchievement:
        achievement = self.get_achievement_by_id(achievement_id)
        if not achievement:
            raise ValueError(f"司法成果不存在: {achievement_id}")
        
        if achievement.status != AchievementStatus.DRAFT:
            raise ValueError("只有草稿状态的成果才能修改")
        
        if title:
            achievement.title = title
        if content:
            achievement.content = content
        if keywords:
            achievement.keywords = keywords
        
        return achievement

    def delete_achievement(self, achievement_id: int) -> bool:
        achievement = self.get_achievement_by_id(achievement_id)
        if not achievement:
            return False
        
        if achievement.status not in [AchievementStatus.DRAFT, AchievementStatus.REJECTED]:
            raise ValueError("只能删除草稿或已驳回的成果")
        
        self.db.delete(achievement)
        return True

    def search_achievements(
        self,
        keyword: str = None,
        achievement_type: AchievementType = None,
        status: AchievementStatus = None,
        submitter_id: int = None,
        start_date: datetime = None,
        end_date: datetime = None,
        page: int = 1,
        page_size: int = 20
    ) -> Dict[str, Any]:
        query = self.db.query(JudicialAchievement)
        
        if keyword:
            query = query.filter(
                or_(
                    JudicialAchievement.title.ilike(f"%{keyword}%"),
                    JudicialAchievement.keywords.ilike(f"%{keyword}%"),
                    JudicialAchievement.content.ilike(f"%{keyword}%")
                )
            )
        
        if achievement_type:
            query = query.filter(JudicialAchievement.achievement_type == achievement_type)
        
        if status:
            query = query.filter(JudicialAchievement.status == status)
        
        if submitter_id:
            query = query.filter(JudicialAchievement.submitter_id == submitter_id)
        
        if start_date:
            query = query.filter(JudicialAchievement.created_at >= start_date)
        
        if end_date:
            query = query.filter(JudicialAchievement.created_at <= end_date)
        
        total = query.count()
        
        achievements = query.order_by(JudicialAchievement.created_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()
        
        return {
            "achievements": achievements,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size
        }

    def get_statistics(self) -> Dict[str, Any]:
        total = self.db.query(JudicialAchievement).count()
        
        by_status = self.db.query(
            JudicialAchievement.status,
            self.db.func.count(JudicialAchievement.id)
        ).group_by(JudicialAchievement.status).all()
        
        by_type = self.db.query(
            JudicialAchievement.achievement_type,
            self.db.func.count(JudicialAchievement.id)
        ).group_by(JudicialAchievement.achievement_type).all()
        
        plagiarized_count = self.db.query(JudicialAchievement).filter(
            JudicialAchievement.is_plagiarized == True
        ).count()
        
        return {
            "total": total,
            "by_status": {s.value: c for s, c in by_status},
            "by_type": {t.value: c for t, c in by_type},
            "plagiarized_count": plagiarized_count
        }
