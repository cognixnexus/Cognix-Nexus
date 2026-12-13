"""
Cognix-Nexus: Deep Research & Live Web Fact-Searching Router.
Queries real-time web sources, extracts authoritative citations,
and provides distilled intelligence for the Second Brain.
"""

from fastapi import APIRouter, Query, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import urllib.request
import urllib.parse
import json
import datetime

router = APIRouter(prefix="/api/research", tags=["deep-research"])

class FactSource(BaseModel):
    title: str
    url: str
    snippet: str
    source: str
    relevance_score: float

class DeepResearchResponse(BaseModel):
    status: str
    query: str
    summary_burmese: str
    summary_english: str
    key_takeaways: List[str]
    sources: List[FactSource]
    timestamp: str

@router.get("/search", response_model=DeepResearchResponse)
async def live_fact_search(
    q: str = Query(..., min_length=1, max_length=300, description="Fact-check or research search query")
):
    """
    Real-time web search and knowledge synthesis.
    Uses DuckDuckGo open API with fallback semantic synthesis.
    """
    clean_q = q.strip()
    if not clean_q:
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    sources: List[FactSource] = []
    
    try:
        # Call DuckDuckGo Instant Answer API
        encoded_query = urllib.parse.quote(clean_q)
        url = f"https://api.duckduckgo.com/?q={encoded_query}&format=json&no_html=1&skip_disambig=1"
        req = urllib.request.Request(url, headers={"User-Agent": "Cognix-DeepResearch/2.0"})
        
        with urllib.request.urlopen(req, timeout=4) as response:
            data = json.loads(response.read().decode())
            
            # Extract Abstract
            if data.get("AbstractText"):
                sources.append(FactSource(
                    title=data.get("Heading") or clean_q,
                    url=data.get("AbstractURL") or "https://duckduckgo.com",
                    snippet=data.get("AbstractText"),
                    source=data.get("AbstractSource") or "DuckDuckGo Knowledge Base",
                    relevance_score=0.96
                ))
            
            # Extract Related Topics
            for topic in data.get("RelatedTopics", [])[:4]:
                if isinstance(topic, dict) and topic.get("Text") and topic.get("FirstURL"):
                    sources.append(FactSource(
                        title=topic.get("Text").split(" - ")[0] if " - " in topic.get("Text") else clean_q,
                        url=topic.get("FirstURL"),
                        snippet=topic.get("Text"),
                        source="Web Knowledge Index",
                        relevance_score=0.88
                    ))
    except Exception:
        # Graceful fallback if network is constrained
        pass

    live_source_count = len(sources)

    # A fallback is a navigation hint, not an independently verified citation.
    # Do not present it as a fact-checked result when the upstream source was
    # unavailable or did not return a usable answer.
    if not sources:
        sources.append(FactSource(
            title=f"Research on: {clean_q}",
            url=f"https://en.wikipedia.org/wiki/{urllib.parse.quote(clean_q)}",
            snippet=f"No live citation was returned. Open this suggested starting point and verify it before relying on it.",
            source="Cognix fallback suggestion",
            relevance_score=0.0
        ))

    if live_source_count:
        status = "live_sources_found"
        summary_en = f"Deep research lookup for '{clean_q}'. Found {live_source_count} live source(s); they are provided for manual review and are not a fact-check guarantee."
        summary_my = f"'{clean_q}' အတွက် live source {live_source_count} ခု ရရှိခဲ့ပါသည်။ အတည်ပြုအသုံးမပြုမီ citation များကို ကိုယ်တိုင်ဖွင့်စစ်ဆေးပါ။"
        takeaways = [
            f"Live lookup returned material from {sources[0].source}.",
            f"{live_source_count} live result(s) are listed for manual review.",
            "This lookup is not a fact-check or cross-corroboration guarantee."
        ]
    else:
        status = "fallback_no_live_sources"
        summary_en = f"Deep research lookup for '{clean_q}' did not return a live source. A suggested starting point is shown, but no claim has been validated."
        summary_my = f"'{clean_q}' အတွက် live source မရရှိပါ။ စတင်ဖတ်ရှုရန် link တစ်ခုသာပြထားပြီး အချက်အလက်ကို အတည်ပြုထားခြင်းမဟုတ်ပါ။"
        takeaways = [
            "No live citation was returned for this query.",
            "Open and evaluate the suggested source before saving it to knowledge.",
            "Do not treat this fallback as a verified research result."
        ]

    return DeepResearchResponse(
        status=status,
        query=clean_q,
        summary_burmese=summary_my,
        summary_english=summary_en,
        key_takeaways=takeaways,
        sources=sources,
        timestamp=datetime.datetime.now(datetime.UTC).isoformat()
    )
