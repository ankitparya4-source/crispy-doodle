"""Vector-based paper retrieval from local SQLite database."""
import logging
from typing import List

from sqlalchemy import select
from app.models.database import AsyncSessionLocal
from app.models.research_model import ResearchPaper
from app.models.state import PaperMetadata, AuthorInfo
from app.utils.embeddings import (
    compute_embedding, bytes_to_embedding, cosine_similarity_batch
)

logger = logging.getLogger(__name__)

MIN_SIMILARITY_THRESHOLD = 0.25


async def retrieve_papers(query: str, top_k: int = 10) -> List[PaperMetadata]:
    """Retrieve top-K similar papers from local DB using cosine similarity.
    
    Papers with similarity below MIN_SIMILARITY_THRESHOLD are filtered out
    so that garbage/irrelevant queries return empty results.
    """
    query_vec = compute_embedding(query)

    async with AsyncSessionLocal() as session:
        result = await session.execute(select(ResearchPaper))
        rows = result.scalars().all()

    if not rows:
        logger.warning("No papers in local DB.")
        return []

    papers_with_vecs = [r for r in rows if r.embedding]
    if not papers_with_vecs:
        return []

    vecs = [bytes_to_embedding(r.embedding) for r in papers_with_vecs]
    sims = cosine_similarity_batch(query_vec, vecs)

    paired = [
        (row, sim) for row, sim in zip(papers_with_vecs, sims)
        if sim >= MIN_SIMILARITY_THRESHOLD
    ]

    if not paired:
        logger.info(f"No papers above similarity threshold {MIN_SIMILARITY_THRESHOLD} for query: {query[:60]}")
        return []

    paired.sort(key=lambda x: x[1], reverse=True)
    top = paired[:top_k]

    results = []
    for row, sim in top:
        authors_raw = row.authors or []
        authors = [
            AuthorInfo(name=a.get("name", ""), affiliation=a.get("affiliation", ""))
            for a in authors_raw
        ]
        pm = PaperMetadata(
            paperId=row.paper_id,
            title=row.title,
            abstract=row.abstract,
            authors=authors,
            methodology=row.methodology,
            year=row.year,
            citationCount=row.citation_count,
            university=row.university,
            journal=row.journal,
            url=row.url,
        )
        results.append(pm)

    logger.info(f"Retrieved {len(results)} relevant papers (threshold={MIN_SIMILARITY_THRESHOLD}) for: {query[:60]}")
    return results


async def get_paper_count() -> int:
    """Return count of papers in the local database."""
    async with AsyncSessionLocal() as session:
        from sqlalchemy import func
        result = await session.execute(
            select(func.count(ResearchPaper.id))
        )
        return result.scalar() or 0
