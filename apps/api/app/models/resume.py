"""Private resume artifacts linked to the existing owner profile and application."""
from datetime import datetime
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped,mapped_column
from app.models.base import Base

class ResumeDocument(Base):
    __tablename__="resume_documents"
    __table_args__=(UniqueConstraint("profile_id","sha256","kind",name="uq_resume_document_content"),)
    id:Mapped[int]=mapped_column(primary_key=True)
    profile_id:Mapped[int]=mapped_column(ForeignKey("profiles.id",ondelete="CASCADE"),index=True)
    kind:Mapped[str]=mapped_column(String(30),default="RESUME")
    filename:Mapped[str]=mapped_column(String(255))
    storage_key:Mapped[str|None]=mapped_column(String(100))
    sha256:Mapped[str]=mapped_column(String(64))
    media_type:Mapped[str|None]=mapped_column(String(100))
    byte_size:Mapped[int]=mapped_column(Integer,default=0)
    status:Mapped[str]=mapped_column(String(30),default="UPLOADED")
    scan_status:Mapped[str]=mapped_column(String(30),default="NOT_CONFIGURED")
    parsed:Mapped[dict]=mapped_column(JSON,default=dict)
    options:Mapped[dict]=mapped_column(JSON,default=dict)
    expires_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
    updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now(),onupdate=func.now())

class ResumeClaim(Base):
    __tablename__="resume_claims"
    __table_args__=(UniqueConstraint("document_id","fingerprint",name="uq_resume_claim_evidence"),CheckConstraint("confidence >= 0 AND confidence <= 1",name="ck_resume_claim_confidence"),)
    id:Mapped[int]=mapped_column(primary_key=True)
    document_id:Mapped[int]=mapped_column(ForeignKey("resume_documents.id",ondelete="CASCADE"),index=True)
    field:Mapped[str]=mapped_column(String(200))
    category:Mapped[str]=mapped_column(String(80))
    value:Mapped[dict]=mapped_column(JSON)
    extracted_value:Mapped[dict]=mapped_column(JSON)
    original_text:Mapped[str]=mapped_column(Text)
    source_kind:Mapped[str]=mapped_column(String(40))
    source_identifier:Mapped[str]=mapped_column(String(1000))
    page:Mapped[int|None]=mapped_column(Integer)
    confidence:Mapped[float]
    status:Mapped[str]=mapped_column(String(30),default="REQUIRES_CONFIRMATION",index=True)
    proficiency:Mapped[str]=mapped_column(String(30),default="NOT_ASSESSED")
    fingerprint:Mapped[str]=mapped_column(String(64))
    details:Mapped[dict]=mapped_column(JSON,default=dict)
    verified_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())

class ResumeQuestion(Base):
    __tablename__="resume_questions"
    __table_args__=(UniqueConstraint("document_id","key",name="uq_resume_question"),)
    id:Mapped[int]=mapped_column(primary_key=True)
    document_id:Mapped[int]=mapped_column(ForeignKey("resume_documents.id",ondelete="CASCADE"),index=True)
    key:Mapped[str]=mapped_column(String(200))
    question:Mapped[str]=mapped_column(Text)
    priority:Mapped[str]=mapped_column(String(10),default="HIGH")
    status:Mapped[str]=mapped_column(String(30),default="OPEN")
    answer:Mapped[str|None]=mapped_column(Text)
    claim_id:Mapped[int|None]=mapped_column(ForeignKey("resume_claims.id",ondelete="SET NULL"))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
    answered_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))

class ResumeVersion(Base):
    __tablename__="resume_versions"
    id:Mapped[int]=mapped_column(primary_key=True)
    document_id:Mapped[int]=mapped_column(ForeignKey("resume_documents.id",ondelete="CASCADE"),index=True)
    parent_id:Mapped[int|None]=mapped_column(ForeignKey("resume_versions.id",ondelete="SET NULL"))
    opportunity_id:Mapped[int|None]=mapped_column(ForeignKey("opportunities.id",ondelete="SET NULL"),index=True)
    template:Mapped[str]=mapped_column(String(40),default="minimal")
    label:Mapped[str]=mapped_column(String(150))
    status:Mapped[str]=mapped_column(String(30),default="DRAFT")
    items:Mapped[list]=mapped_column(JSON,default=list)
    changes:Mapped[list]=mapped_column(JSON,default=list)
    section_order:Mapped[list]=mapped_column(JSON,default=list)
    analysis:Mapped[dict]=mapped_column(JSON,default=dict)
    preview:Mapped[dict]=mapped_column(JSON,default=dict)
    approved_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())

class ResumeExport(Base):
    __tablename__="resume_exports"
    id:Mapped[int]=mapped_column(primary_key=True)
    version_id:Mapped[int]=mapped_column(ForeignKey("resume_versions.id",ondelete="CASCADE"),index=True)
    format:Mapped[str]=mapped_column(String(10))
    storage_key:Mapped[str]=mapped_column(String(100))
    content_hash:Mapped[str]=mapped_column(String(64))
    validation:Mapped[dict]=mapped_column(JSON,default=dict)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())

class ResumeAudit(Base):
    __tablename__="resume_audit"
    id:Mapped[int]=mapped_column(primary_key=True)
    profile_id:Mapped[int]=mapped_column(ForeignKey("profiles.id",ondelete="CASCADE"),index=True)
    document_id:Mapped[int|None]=mapped_column(ForeignKey("resume_documents.id",ondelete="SET NULL"))
    event:Mapped[str]=mapped_column(String(60))
    details:Mapped[dict]=mapped_column(JSON,default=dict)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
