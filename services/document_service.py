from datetime import datetime
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_
import hashlib
import os
import mimetypes
import subprocess

from models import (
    CaseDocument, DocumentVersion, Case, User
)
import config


class DocumentService:
    SUPPORTED_PREVIEW_TYPES = {
        'application/pdf': 'pdf',
        'image/jpeg': 'image',
        'image/jpg': 'image',
        'image/png': 'image',
        'image/gif': 'image',
        'image/bmp': 'image',
        'text/plain': 'text',
        'text/html': 'html',
    }

    MAX_PREVIEW_SIZE = 50 * 1024 * 1024

    def __init__(self, db_session: Session):
        self.db = db_session

    def create_document(
        self,
        case_id: int,
        document_type: str,
        title: str,
        file_path: str,
        file_size: int = None,
        uploaded_by: int = None,
        change_description: str = None,
        generate_preview: bool = True
    ) -> CaseDocument:
        case = self.db.query(Case).filter(Case.id == case_id).first()
        if not case:
            raise ValueError(f"案件不存在: {case_id}")
        
        file_hash = self._calculate_file_hash(file_path)
        
        document = CaseDocument(
            case_id=case_id,
            document_type=document_type,
            title=title,
            file_path=file_path,
            file_size=file_size,
            file_hash=file_hash,
            uploaded_by=uploaded_by,
            latest_version_number=1
        )
        
        self.db.add(document)
        self.db.flush()
        
        version = DocumentVersion(
            document_id=document.id,
            version_number=1,
            version_name="v1",
            file_path=file_path,
            file_size=file_size,
            file_hash=file_hash,
            change_description=change_description or "初始版本",
            uploaded_by=uploaded_by,
            is_latest=True
        )
        
        self.db.add(version)
        self.db.flush()
        
        document.latest_version_id = version.id
        
        if generate_preview:
            self._generate_preview(document, version)
        
        return document

    def get_document_by_id(self, document_id: int) -> Optional[CaseDocument]:
        return self.db.query(CaseDocument).filter(
            CaseDocument.id == document_id
        ).first()

    def get_documents_by_case(
        self,
        case_id: int,
        document_type: str = None,
        include_archived: bool = False
    ) -> List[CaseDocument]:
        query = self.db.query(CaseDocument).filter(
            CaseDocument.case_id == case_id
        )
        
        if document_type:
            query = query.filter(CaseDocument.document_type == document_type)
        
        if not include_archived:
            query = query.filter(CaseDocument.is_archived == False)
        
        return query.order_by(CaseDocument.created_at.desc()).all()

    def create_new_version(
        self,
        document_id: int,
        file_path: str,
        uploaded_by: int = None,
        change_description: str = None,
        version_name: str = None,
        generate_preview: bool = True
    ) -> DocumentVersion:
        document = self.get_document_by_id(document_id)
        if not document:
            raise ValueError(f"文档不存在: {document_id}")
        
        if document.is_archived:
            raise ValueError("已归档的文档不能创建新版本")
        
        file_hash = self._calculate_file_hash(file_path)
        
        latest_version = self.db.query(DocumentVersion).filter(
            and_(
                DocumentVersion.document_id == document_id,
                DocumentVersion.is_latest == True
            )
        ).first()
        
        if latest_version and latest_version.file_hash == file_hash:
            raise ValueError("文件内容未发生变化，无需创建新版本")
        
        new_version_number = document.latest_version_number + 1
        
        if not version_name:
            version_name = f"v{new_version_number}"
        
        if latest_version:
            latest_version.is_latest = False
        
        new_version = DocumentVersion(
            document_id=document_id,
            version_number=new_version_number,
            version_name=version_name,
            file_path=file_path,
            file_size=document.file_size,
            file_hash=file_hash,
            change_description=change_description or "更新版本",
            parent_version_id=latest_version.id if latest_version else None,
            uploaded_by=uploaded_by,
            is_latest=True
        )
        
        self.db.add(new_version)
        self.db.flush()
        
        document.latest_version_number = new_version_number
        document.latest_version_id = new_version.id
        document.file_path = file_path
        document.file_hash = file_hash
        document.updated_at = datetime.utcnow()
        
        if generate_preview:
            self._generate_preview(document, new_version)
        
        return new_version

    def get_version_by_id(self, version_id: int) -> Optional[DocumentVersion]:
        return self.db.query(DocumentVersion).filter(
            DocumentVersion.id == version_id
        ).first()

    def get_document_versions(
        self,
        document_id: int
    ) -> List[DocumentVersion]:
        return self.db.query(DocumentVersion).filter(
            DocumentVersion.document_id == document_id
        ).order_by(DocumentVersion.version_number.desc()).all()

    def get_latest_version(
        self,
        document_id: int
    ) -> Optional[DocumentVersion]:
        return self.db.query(DocumentVersion).filter(
            and_(
                DocumentVersion.document_id == document_id,
                DocumentVersion.is_latest == True
            )
        ).first()

    def restore_version(
        self,
        document_id: int,
        version_id: int,
        restored_by: int = None
    ) -> DocumentVersion:
        document = self.get_document_by_id(document_id)
        if not document:
            raise ValueError(f"文档不存在: {document_id}")
        
        if document.is_archived:
            raise ValueError("已归档的文档不能恢复版本")
        
        version = self.get_version_by_id(version_id)
        if not version or version.document_id != document_id:
            raise ValueError(f"版本不存在或不属于该文档: {version_id}")
        
        latest_version = self.get_latest_version(document_id)
        
        if latest_version and latest_version.file_hash == version.file_hash:
            raise ValueError("该版本已是最新版本，无需恢复")
        
        if latest_version:
            latest_version.is_latest = False
        
        restored_version = DocumentVersion(
            document_id=document_id,
            version_number=document.latest_version_number + 1,
            version_name=f"恢复自 v{version.version_number}",
            file_path=version.file_path,
            file_size=version.file_size,
            file_hash=version.file_hash,
            change_description=f"恢复至版本 v{version.version_number} ({version.version_name})",
            parent_version_id=latest_version.id if latest_version else None,
            uploaded_by=restored_by,
            is_latest=True
        )
        
        self.db.add(restored_version)
        self.db.flush()
        
        document.latest_version_number = restored_version.version_number
        document.latest_version_id = restored_version.id
        document.file_path = version.file_path
        document.file_hash = version.file_hash
        document.updated_at = datetime.utcnow()
        
        return restored_version

    def compare_versions(
        self,
        version_id_1: int,
        version_id_2: int
    ) -> Dict[str, Any]:
        version1 = self.get_version_by_id(version_id_1)
        version2 = self.get_version_by_id(version_id_2)
        
        if not version1 or not version2:
            raise ValueError("版本不存在")
        
        if version1.document_id != version2.document_id:
            raise ValueError("只能比较同一文档的不同版本")
        
        content1 = self._read_file_content(version1.file_path)
        content2 = self._read_file_content(version2.file_path)
        
        changes = []
        if content1 and content2:
            lines1 = content1.splitlines()
            lines2 = content2.splitlines()
            
            import difflib
            diff = difflib.unified_diff(
                lines1, lines2,
                fromfile=f"v{version1.version_number}",
                tofile=f"v{version2.version_number}",
                lineterm='',
                n=3
            )
            
            changes = list(diff)
        
        return {
            "document_id": version1.document_id,
            "version1": {
                "id": version1.id,
                "version_number": version1.version_number,
                "version_name": version1.version_name,
                "file_hash": version1.file_hash,
                "created_at": version1.created_at.isoformat() if version1.created_at else None
            },
            "version2": {
                "id": version2.id,
                "version_number": version2.version_number,
                "version_name": version2.version_name,
                "file_hash": version2.file_hash,
                "created_at": version2.created_at.isoformat() if version2.created_at else None
            },
            "content_changed": version1.file_hash != version2.file_hash,
            "diff": changes[:100] if changes else [],
            "has_more_changes": len(changes) > 100 if changes else False
        }

    def archive_document(
        self,
        document_id: int,
        archived_by: int = None
    ) -> CaseDocument:
        document = self.get_document_by_id(document_id)
        if not document:
            raise ValueError(f"文档不存在: {document_id}")
        
        if document.is_archived:
            raise ValueError("该文档已归档")
        
        document.is_archived = True
        document.updated_at = datetime.utcnow()
        
        return document

    def get_preview_info(
        self,
        document_id: int,
        version_id: int = None
    ) -> Dict[str, Any]:
        if version_id:
            version = self.get_version_by_id(version_id)
            if not version:
                raise ValueError(f"版本不存在: {version_id}")
            document_id = version.document_id
            document = self.get_document_by_id(document_id)
            preview_path = version.preview_path
            preview_generated = version.preview_generated
        else:
            document = self.get_document_by_id(document_id)
            if not document:
                raise ValueError(f"文档不存在: {document_id}")
            version = self.get_latest_version(document_id)
            preview_path = document.preview_path
            preview_generated = document.preview_generated
        
        if not document:
            raise ValueError(f"文档不存在: {document_id}")
        
        file_path = version.file_path if version else document.file_path
        mime_type, _ = mimetypes.guess_type(file_path)
        preview_type = self.SUPPORTED_PREVIEW_TYPES.get(mime_type)
        
        return {
            "document_id": document_id,
            "version_id": version.id if version else None,
            "version_number": version.version_number if version else None,
            "title": document.title,
            "document_type": document.document_type,
            "file_path": file_path,
            "mime_type": mime_type,
            "preview_type": preview_type,
            "preview_available": preview_generated and bool(preview_path),
            "preview_path": preview_path if preview_generated else None,
            "can_preview": preview_type is not None and os.path.exists(file_path),
            "file_size": version.file_size if version else document.file_size,
            "created_at": document.created_at.isoformat() if document.created_at else None,
            "updated_at": document.updated_at.isoformat() if document.updated_at else None
        }

    def regenerate_preview(
        self,
        document_id: int,
        version_id: int = None
    ) -> bool:
        if version_id:
            version = self.get_version_by_id(version_id)
            if not version:
                raise ValueError(f"版本不存在: {version_id}")
            document = self.get_document_by_id(version.document_id)
        else:
            document = self.get_document_by_id(document_id)
            if not document:
                raise ValueError(f"文档不存在: {document_id}")
            version = self.get_latest_version(document_id)
        
        if not version:
            raise ValueError("没有可用的版本")
        
        success = self._generate_preview(document, version)
        return success

    def _calculate_file_hash(self, file_path: str) -> str:
        if not os.path.exists(file_path):
            return ""
        
        sha256_hash = hashlib.sha256()
        
        try:
            with open(file_path, "rb") as f:
                for byte_block in iter(lambda: f.read(4096), b""):
                    sha256_hash.update(byte_block)
            return sha256_hash.hexdigest()
        except Exception:
            return ""

    def _read_file_content(self, file_path: str, max_lines: int = 1000) -> Optional[str]:
        if not os.path.exists(file_path):
            return None
        
        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                lines = []
                for i, line in enumerate(f):
                    if i >= max_lines:
                        break
                    lines.append(line.rstrip('\n'))
                return '\n'.join(lines)
        except Exception:
            return None

    def _generate_preview(
        self,
        document: CaseDocument,
        version: DocumentVersion
    ) -> bool:
        file_path = version.file_path
        if not os.path.exists(file_path):
            return False
        
        file_size = os.path.getsize(file_path)
        if file_size > self.MAX_PREVIEW_SIZE:
            return False
        
        mime_type, _ = mimetypes.guess_type(file_path)
        preview_type = self.SUPPORTED_PREVIEW_TYPES.get(mime_type)
        
        if not preview_type:
            return False
        
        try:
            preview_dir = os.path.join(
                config.UPLOAD_FOLDER if hasattr(config, 'UPLOAD_FOLDER') else './uploads',
                'previews'
            )
            os.makedirs(preview_dir, exist_ok=True)
            
            preview_filename = f"{document.id}_{version.version_number}_preview.pdf"
            preview_path = os.path.join(preview_dir, preview_filename)
            
            if preview_type == 'pdf':
                version.preview_path = file_path
                version.preview_generated = True
                document.preview_path = file_path
                document.preview_generated = True
                return True
            
            elif preview_type in ['image', 'text', 'html']:
                version.preview_path = file_path
                version.preview_generated = True
                document.preview_path = file_path
                document.preview_generated = True
                return True
            
            return False
            
        except Exception as e:
            print(f"生成预览失败: {e}")
            return False

    def search_documents(
        self,
        keyword: str = None,
        case_id: int = None,
        document_type: str = None,
        uploaded_by: int = None,
        include_archived: bool = False,
        page: int = 1,
        page_size: int = 20
    ) -> Dict[str, Any]:
        query = self.db.query(CaseDocument)
        
        if keyword:
            query = query.filter(
                or_(
                    CaseDocument.title.ilike(f"%{keyword}%"),
                    CaseDocument.document_type.ilike(f"%{keyword}%")
                )
            )
        
        if case_id:
            query = query.filter(CaseDocument.case_id == case_id)
        
        if document_type:
            query = query.filter(CaseDocument.document_type == document_type)
        
        if uploaded_by:
            query = query.filter(CaseDocument.uploaded_by == uploaded_by)
        
        if not include_archived:
            query = query.filter(CaseDocument.is_archived == False)
        
        total = query.count()
        
        documents = query.order_by(CaseDocument.updated_at.desc()).offset(
            (page - 1) * page_size
        ).limit(page_size).all()
        
        return {
            "documents": documents,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size
        }

from sqlalchemy import or_
