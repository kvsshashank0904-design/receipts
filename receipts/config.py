"""Build a Receipts instance from environment variables (.env supported)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

from .engine import Receipts
from .extract import CachedExtractor, SmartExtractor
from .llm import LLM
from .memory import HindsightMemory, LocalMemory, Memory

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
TRANSCRIPTS = DATA / "transcripts"

load_dotenv(ROOT / ".env")

GROQ_URL = "https://api.groq.com/openai/v1"


def make_llm() -> LLM | None:
    key = os.getenv("LLM_API_KEY") or os.getenv("GROQ_API_KEY")
    base = os.getenv("LLM_BASE_URL") or (GROQ_URL if os.getenv("GROQ_API_KEY") else "")
    if not base:
        return None
    model = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")
    return LLM(base, model, key)


def make_memory() -> Memory:
    url = os.getenv("HINDSIGHT_URL", "").strip()
    if url and os.getenv("RECEIPTS_OFFLINE", "0") != "1":
        return HindsightMemory(url, os.getenv("HINDSIGHT_API_KEY") or None)
    return LocalMemory(DATA / ".local_memory.json")


def make_receipts(prefer_cache: bool | None = None, memory: Memory | None = None) -> Receipts:
    llm = make_llm()
    if prefer_cache is None:
        prefer_cache = os.getenv("RECEIPTS_USE_CACHE", "0") == "1"
    cache = CachedExtractor(DATA / "claims_gold.json")
    extractor = SmartExtractor(llm, cache, prefer_cache=prefer_cache)
    prefix = os.getenv("RECEIPTS_BANK_PREFIX", "receipts-fund-alpha")
    return Receipts(memory or make_memory(), extractor, llm, prefix)


def bundled_meetings():
    from .extract import Meeting

    return [Meeting.load(p) for p in sorted(TRANSCRIPTS.glob("*.md"))]
