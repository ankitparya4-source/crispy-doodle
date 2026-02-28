import os
import logging
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select, func
from app.graph.workflow import graph

logger = logging.getLogger(__name__)
router = APIRouter()


class ResearchRequest(BaseModel):
    query: str


class AuthorOut(BaseModel):
    name: str = ""
    affiliation: str = ""


class PaperOut(BaseModel):
    paperId: str
    title: str
    abstract: str | None = None
    authors: list[AuthorOut] = []
    methodology: str | None = None
    year: int | None = None
    citationCount: int | None = None
    university: str | None = None
    journal: str | None = None
    url: str | None = None
    similarity: float = 0.0
    citation_score: float = 0.0
    recency_score: float = 0.0
    novelty_score: float = 0.0
    final_score: float = 0.0


class ResearchResponse(BaseModel):
    query: str
    status: str
    papers: list[PaperOut] = []
    best_paper: PaperOut | None = None
    best_paper_summary: str | None = None
    combined_summary: str | None = None
    research_gaps: str | None = None
    pdf_paths: list[str] = []


class IngestRequest(BaseModel):
    paper_id: str
    title: str
    abstract: str | None = None
    authors: list[dict] = []
    methodology: str | None = None
    year: int | None = None
    citation_count: int = 0
    university: str | None = None
    journal: str | None = None
    url: str | None = None


@router.post("/research", response_model=ResearchResponse)
async def run_research(request: ResearchRequest):
    try:
        initial_state = {
            "query": request.query,
            "plan": None,
            "papers": [],
            "scores": [],
            "best_paper": None,
            "best_paper_summary": None,
            "combined_summary": None,
            "all_paper_summaries": [],
            "research_gaps": None,
            "pdf_paths": [],
            "reproducible_report": {},
            "status": "started",
        }

        final_state = await graph.ainvoke(initial_state)

        papers = final_state.get("papers") or []
        if not papers:
            result = ResearchResponse(
                query=final_state.get("query"),
                status="no_papers_found",
                papers=[],
                combined_summary="No matching papers were found in the database. Try modifying your search keywords or broading the topic.",
            )
        else:
            scores = final_state.get("scores", [])
            papers_out = []
            for s in scores:
                authors_out = [
                    AuthorOut(name=a.name, affiliation=a.affiliation)
                    for a in (s.authors or [])
                ]
                papers_out.append(PaperOut(
                    paperId=s.paperId, title=s.title, abstract=s.abstract,
                    authors=authors_out, methodology=s.methodology,
                    year=s.year, citationCount=s.citationCount,
                    university=s.university, journal=s.journal, url=s.url,
                    similarity=s.similarity, citation_score=s.citation_score,
                    recency_score=s.recency_score, novelty_score=s.novelty_score,
                    final_score=s.final_score,
                ))

            best = final_state.get("best_paper")
            best_out = papers_out[0] if papers_out else None

            result = ResearchResponse(
                query=final_state.get("query"),
                status=final_state.get("status", "failed"),
                papers=papers_out,
                best_paper=best_out,
                best_paper_summary=final_state.get("best_paper_summary"),
                combined_summary=final_state.get("combined_summary"),
                research_gaps=final_state.get("research_gaps"),
                pdf_paths=final_state.get("pdf_paths", []),
            )

        try:
            from app.models.database import AsyncSessionLocal
            from app.models.research_model import QueryHistory
            async with AsyncSessionLocal() as session:
                history = QueryHistory(
                    query=result.query,
                    status=result.status,
                    papers=[p.model_dump() for p in result.papers],
                    best_paper=result.best_paper.model_dump() if result.best_paper else None,
                    best_paper_summary=result.best_paper_summary,
                    combined_summary=result.combined_summary,
                    research_gaps=result.research_gaps,
                    pdf_paths=result.pdf_paths,
                )
                session.add(history)
                await session.commit()
        except Exception as he:
            logger.error(f"Failed to save history: {he}")

        return result
    except Exception as e:
        logger.error(f"Research error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/pdf")
async def get_pdf(path: str):
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="PDF not found")
    return FileResponse(path, media_type="application/pdf", filename=os.path.basename(path))


@router.get("/papers")
async def list_papers():
    from app.services.paper_retriever import get_paper_count
    from app.models.database import AsyncSessionLocal
    from app.models.research_model import ResearchPaper

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(ResearchPaper.paper_id, ResearchPaper.title,
                   ResearchPaper.year, ResearchPaper.university,
                   ResearchPaper.citation_count, ResearchPaper.authors)
        )
        rows = result.all()

    count = await get_paper_count()
    return {
        "total": count,
        "papers": [
            {
                "paper_id": r[0], "title": r[1], "year": r[2],
                "university": r[3], "citation_count": r[4],
                "authors": r[5],
            }
            for r in rows
        ]
    }


@router.get("/stats")
async def get_stats():
    """Return an overview of the platform stats for the dashboard."""
    from app.models.database import AsyncSessionLocal
    from app.models.research_model import ResearchPaper, QueryHistory

    async with AsyncSessionLocal() as session:
        paper_count = await session.execute(select(func.count(ResearchPaper.id)))
        paper_count = paper_count.scalar() or 0

        query_count = await session.execute(select(func.count(QueryHistory.id)))
        query_count = query_count.scalar() or 0

        agg = await session.execute(
            select(func.min(ResearchPaper.year), func.max(ResearchPaper.year), func.sum(ResearchPaper.citation_count))
        )
        stats = agg.first()
        min_year, max_year, total_citations = stats if stats else (None, None, 0)

    return {
        "total_papers": paper_count,
        "total_queries": query_count,
        "year_range": f"{min_year}-{max_year}" if min_year and max_year else "N/A",
        "total_citations": int(total_citations) if total_citations else 0,
    }


@router.post("/ingest")
async def ingest_paper(request: IngestRequest):
    from app.models.database import AsyncSessionLocal
    from app.models.research_model import ResearchPaper
    from app.utils.embeddings import compute_embedding, embedding_to_bytes

    async with AsyncSessionLocal() as session:
        existing = await session.execute(
            select(ResearchPaper).where(ResearchPaper.paper_id == request.paper_id)
        )
        if existing.scalar():
            raise HTTPException(status_code=409, detail="Paper already exists")

        text = f"{request.title} {request.abstract or ''}"
        vec = compute_embedding(text)
        paper = ResearchPaper(
            paper_id=request.paper_id,
            title=request.title,
            abstract=request.abstract,
            authors=request.authors,
            methodology=request.methodology,
            year=request.year,
            citation_count=request.citation_count,
            university=request.university,
            journal=request.journal,
            url=request.url,
            embedding=embedding_to_bytes(vec),
        )
        session.add(paper)
        await session.commit()

    return {"message": f"Paper '{request.title}' ingested successfully."}


@router.get("/history")
async def list_history():
    from app.models.database import AsyncSessionLocal
    from app.models.research_model import QueryHistory

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(QueryHistory).order_by(QueryHistory.created_at.desc())
        )
        rows = result.scalars().all()

    return {
        "total": len(rows),
        "history": [
            {
                "id": r.id,
                "query": r.query,
                "status": r.status,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "paper_count": len(r.papers) if r.papers else 0,
            }
            for r in rows
        ],
    }


@router.get("/history/{history_id}")
async def get_history(history_id: int):
    from app.models.database import AsyncSessionLocal
    from app.models.research_model import QueryHistory

    async with AsyncSessionLocal() as session:
        record = await session.get(QueryHistory, history_id)

    if not record:
        raise HTTPException(status_code=404, detail="History record not found")

    return {
        "id": record.id,
        "query": record.query,
        "status": record.status,
        "papers": record.papers,
        "best_paper": record.best_paper,
        "best_paper_summary": record.best_paper_summary,
        "combined_summary": record.combined_summary,
        "research_gaps": record.research_gaps,
        "pdf_paths": record.pdf_paths,
        "created_at": record.created_at.isoformat() if record.created_at else None,
    }
