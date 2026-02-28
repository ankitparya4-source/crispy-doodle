import json
from langchain_groq import ChatGroq
from langchain_core.prompts import PromptTemplate
from app.config import settings
from app.rag.prompts import (
    PLANNER_PROMPT,
    NOVELTY_SCORER_PROMPT,
    SUMMARIZE_PAPER_PROMPT,
    COMBINED_SUMMARY_PROMPT,
    RESEARCH_GAPS_PROMPT,
    MERMAID_WORKFLOW_PROMPT,
)
import aiohttp
import base64
import os
import uuid


def get_llm():
    return ChatGroq(
        temperature=0,
        groq_api_key=settings.GROQ_API_KEY,
        model_name=settings.LLM_MODEL,
    )


class ToolAgents:
    @staticmethod
    async def get_query_plan(query: str) -> dict:
        llm = get_llm()
        prompt = PromptTemplate(input_variables=["query"], template=PLANNER_PROMPT)
        chain = prompt | llm
        response = await chain.ainvoke({"query": query})
        try:
            content = response.content.replace("```json", "").replace("```", "").strip()
            return json.loads(content)
        except Exception:
            return {"query": query, "search_keywords": [query], "intent": "General research"}

    @staticmethod
    async def evaluate_novelty(abstract: str) -> float:
        if not abstract:
            return 0.0
        llm = get_llm()
        prompt = PromptTemplate(input_variables=["abstract"], template=NOVELTY_SCORER_PROMPT)
        chain = prompt | llm
        try:
            response = await chain.ainvoke({"abstract": abstract})
            return float(response.content.strip())
        except Exception:
            return 0.5

    @staticmethod
    async def summarize_paper(text: str) -> str:
        if not text:
            return ""
        llm = get_llm()
        prompt = PromptTemplate(input_variables=["text"], template=SUMMARIZE_PAPER_PROMPT)
        chain = prompt | llm
        response = await chain.ainvoke({"text": text})
        return response.content

    @staticmethod
    async def generate_combined_summary(texts: list[str]) -> str:
        if not texts:
            return ""
        combined_text = "\n\n---\n\n".join(texts)
        llm = get_llm()
        prompt = PromptTemplate(input_variables=["text"], template=COMBINED_SUMMARY_PROMPT)
        chain = prompt | llm
        response = await chain.ainvoke({"text": combined_text})
        return response.content

    @staticmethod
    async def extract_research_gaps(text: str) -> str:
        if not text:
            return ""
        llm = get_llm()
        prompt = PromptTemplate(input_variables=["text"], template=RESEARCH_GAPS_PROMPT)
        chain = prompt | llm
        response = await chain.ainvoke({"text": text})
        return response.content

    @staticmethod
    async def generate_workflow_mermaid(text: str) -> str:
        if not text:
            return ""
        llm = get_llm()
        prompt = PromptTemplate(input_variables=["text"], template=MERMAID_WORKFLOW_PROMPT)
        chain = prompt | llm
        try:
            response = await chain.ainvoke({"text": text})
            content = response.content.replace("```mermaid", "").replace("```", "").strip()
            if not content.startswith("graph ") and "->" in content:
                content = "graph TD;\n" + content
            elif not content.startswith("graph "):
                content = "graph TD;\n" + content
            return content
        except Exception:
            return ""

    @staticmethod
    async def download_mermaid_image(mermaid_syntax: str, output_dir: str) -> str | None:
        if not mermaid_syntax:
            return None
            
        try:
            graph_json = json.dumps({"code": mermaid_syntax, "mermaid": {"theme": "default"}})
            graph_b64 = base64.urlsafe_b64encode(graph_json.encode('utf-8')).decode('ascii')
            
            url = f"https://mermaid.ink/img/{graph_b64}"
            
            os.makedirs(output_dir, exist_ok=True)
            filename = f"workflow_{uuid.uuid4().hex[:8]}.png"
            filepath = os.path.join(output_dir, filename)
            
            async with aiohttp.ClientSession() as session:
                async with session.get(url) as resp:
                    if resp.status == 200:
                        with open(filepath, 'wb') as f:
                            f.write(await resp.read())
                        return filepath
                    else:
                        print(f"Failed to fetch mermaid image. Status: {resp.status}")
                        return None
        except Exception as e:
            print(f"Error downloading mermaid image: {e}")
            return None