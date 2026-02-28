"""Seed the local database with synthetic research papers."""
import asyncio
import logging

from sqlalchemy import select, func
from app.models.database import AsyncSessionLocal
from app.models.research_model import ResearchPaper
from app.utils.embeddings import compute_embedding, embedding_to_bytes
from app.data.paper_data import SYNTHETIC_PAPERS
from app.data.paper_generator import generate_papers

logger = logging.getLogger(__name__)

TARGET_PAPER_COUNT = 1520


async def seed_papers():
    """Insert synthetic papers into DB if not enough are present. Idempotent."""
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(func.count(ResearchPaper.id)))
        current_count = result.scalar() or 0

    if current_count >= TARGET_PAPER_COUNT:
        logger.info(f"Already have {current_count} papers, skipping seed.")
        return

    logger.info(f"Currently {current_count} papers. Seeding to {TARGET_PAPER_COUNT}...")

    all_papers = list(SYNTHETIC_PAPERS) + generate_papers(count=1500, seed=42)

    async with AsyncSessionLocal() as session:
        result = await session.execute(select(ResearchPaper.paper_id))
        existing_ids = {row[0] for row in result.all()}

        added = 0
        for p in all_papers:
            if p["paper_id"] in existing_ids:
                continue

            text_for_embed = f"{p['title']} {p.get('abstract', '')}"
            vec = compute_embedding(text_for_embed)

            paper = ResearchPaper(
                paper_id=p["paper_id"],
                title=p["title"],
                abstract=p.get("abstract"),
                authors=p.get("authors"),
                methodology=p.get("methodology"),
                year=p.get("year"),
                citation_count=p.get("citation_count", 0),
                university=p.get("university"),
                journal=p.get("journal"),
                url=p.get("url"),
                embedding=embedding_to_bytes(vec),
            )
            session.add(paper)
            added += 1

            if added % 50 == 0:
                await session.commit()
                logger.info(f"  Seeded {added} papers so far...")

        await session.commit()
        logger.info(f"Seeding complete. Added {added} new papers.")


if __name__ == "__main__":
    from app.models.database import init_db
    asyncio.run(init_db())
    asyncio.run(seed_papers())
