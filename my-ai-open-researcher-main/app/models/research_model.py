from sqlalchemy import Column, String, Integer, DateTime, JSON, Float, LargeBinary, Text
from sqlalchemy.sql import func
from app.models.database import Base


class ResearchPaper(Base):
    """Local research paper store — seeded w/ synthetic data or ingested from university DBs."""
    __tablename__ = "research_papers"

    id = Column(Integer, primary_key=True, index=True)
    paper_id = Column(String, unique=True, nullable=False, index=True)
    title = Column(String, nullable=False)
    abstract = Column(Text, nullable=True)
    authors = Column(JSON, nullable=True)
    methodology = Column(Text, nullable=True)
    year = Column(Integer, nullable=True)
    citation_count = Column(Integer, default=0)
    university = Column(String, nullable=True)
    journal = Column(String, nullable=True)
    url = Column(String, nullable=True)
    embedding = Column(LargeBinary, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AnalysisReport(Base):
    __tablename__ = "analysis_reports"

    id = Column(Integer, primary_key=True, index=True)
    topic = Column(String, nullable=False)
    query = Column(String, nullable=False)
    status = Column(String, default="pending")
    papers = Column(JSON, nullable=True)
    scores = Column(JSON, nullable=True)
    best_paper = Column(JSON, nullable=True)
    combined_summary = Column(JSON, nullable=True)
    research_gaps = Column(JSON, nullable=True)
    pdf_paths = Column(JSON, nullable=True)
    reproducible_report = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class TokenUsage(Base):
    __tablename__ = "token_usage"

    id = Column(Integer, primary_key=True, index=True)
    report_id = Column(Integer, nullable=True)
    model = Column(String, nullable=False)
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    cost = Column(Float, default=0.0)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())


class QueryHistory(Base):
    """Stores every research query and its full results for later retrieval."""
    __tablename__ = "query_history"

    id = Column(Integer, primary_key=True, index=True)
    query = Column(String, nullable=False)
    status = Column(String, default="completed")
    papers = Column(JSON, nullable=True)
    best_paper = Column(JSON, nullable=True)
    best_paper_summary = Column(Text, nullable=True)
    combined_summary = Column(Text, nullable=True)
    research_gaps = Column(Text, nullable=True)
    pdf_paths = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())