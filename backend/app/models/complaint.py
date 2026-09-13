from sqlalchemy import Column, DateTime, Float, Integer, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from pgvector.sqlalchemy import Vector

from app.db import Base


class Complaint(Base):
    __tablename__ = "complaints"

    complaint_id = Column(Text, primary_key=True)
    category_id = Column(Text, nullable=False)
    subcategory_id = Column(Text)
    department = Column(Text, nullable=False)
    sla_days = Column(Integer, nullable=False)
    language = Column(Text, nullable=False)
    transcript = Column(JSONB, nullable=False)
    raw_text = Column(Text, nullable=False)
    collected_fields = Column(JSONB, nullable=False)
    english_summary = Column(Text, nullable=False)
    pincode_or_area = Column(Text)
    status = Column(Text, nullable=False, server_default=text("'filed'"))
    embedding = Column(Vector(384))
    primary_complaint_id = Column(Text)
    link_status = Column(Text)  # NULL = pending review | 'confirmed' | 'rejected'
    linked_complaint_ids = Column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    linked_count = Column(Integer, nullable=False, server_default=text("0"))
    base_priority = Column(Float, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
