"""Memory backends.

`HindsightMemory` is the real one: it talks to Hindsight (Cloud or self-hosted).
`LocalMemory` implements the same small interface in-process so tests and an
offline dry-run work with no server. The rest of the code only sees `Memory`.
"""

from __future__ import annotations

import json
import os
import logging
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

log = logging.getLogger(__name__)


@dataclass
class Recalled:
    text: str
    metadata: dict[str, str] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)
    occurred: str | None = None


class Memory(Protocol):
    name: str

    def ensure_bank(self, bank_id: str, *, mission: str, verbatim: bool) -> None: ...

    def retain(
        self,
        bank_id: str,
        content: str,
        *,
        timestamp: str | None = None,
        metadata: dict[str, str] | None = None,
        tags: list[str] | None = None,
        entities: list[dict[str, str]] | None = None,
        document_id: str | None = None,
    ) -> None: ...

    def recall(
        self, bank_id: str, query: str, *, tags: list[str] | None = None, match_all: bool = True
    ) -> list[Recalled]: ...

    def reflect(self, bank_id: str, query: str, *, tags: list[str] | None = None) -> str: ...

    def add_directive(self, bank_id: str, name: str, content: str) -> None: ...

    def reset(self, bank_id: str) -> None: ...


class HindsightMemory:
    """Thin wrapper over the official `hindsight-client`."""

    name = "Hindsight"

    def __init__(self, base_url: str, api_key: str | None = None):
        self.base_url, self.api_key = base_url, api_key
        self._local = threading.local()
        self._ready: set[str] = set()

    @property
    def client(self):
        """One client per thread: the sync client runs its own event loop, so it can't be shared."""
        if not hasattr(self._local, "client"):
            from hindsight_client import Hindsight

            self._local.client = Hindsight(base_url=self.base_url, api_key=self.api_key, timeout=180.0)
        return self._local.client

    def ensure_bank(self, bank_id: str, *, mission: str, verbatim: bool) -> None:
        if bank_id in self._ready:
            return
        kwargs = {"name": bank_id, "mission": mission}
        if verbatim:
            # One memory per claim, stored exactly as written, so the structured
            # metadata we attach comes back untouched on recall.
            kwargs["retain_extraction_mode"] = os.getenv("RECEIPTS_LEDGER_MODE", "chunks")
        try:
            self.client.create_bank(bank_id, **kwargs)
        except Exception as exc:  # bank already exists -> fine
            log.debug("create_bank(%s): %s", bank_id, exc)
        self._ready.add(bank_id)

    def retain(self, bank_id, content, *, timestamp=None, metadata=None, tags=None,
               entities=None, document_id=None):
        self.client.retain(
            bank_id=bank_id,
            content=content,
            timestamp=timestamp,
            metadata=metadata,
            tags=tags,
            entities=entities,
            document_id=document_id,
        )

    def recall(self, bank_id, query, *, tags=None, match_all=True):
        response = self.client.recall(
            bank_id=bank_id,
            query=query,
            tags=tags,
            tags_match="all_strict" if match_all else "any",
            budget="mid",
            max_tokens=8192,
        )
        out = []
        for r in response.results or []:
            occurred = r.occurred_start or r.mentioned_at
            out.append(
                Recalled(
                    text=r.text,
                    metadata=dict(r.metadata or {}),
                    tags=list(r.tags or []),
                    occurred=str(occurred) if occurred else None,
                )
            )
        return out

    def reflect(self, bank_id, query, *, tags=None):
        response = self.client.reflect(bank_id=bank_id, query=query, tags=tags, budget="mid")
        return response.text or ""

    def add_directive(self, bank_id, name, content):
        try:
            self.client.create_directive(bank_id=bank_id, name=name[:100], content=content)
        except Exception as exc:
            log.warning("create_directive failed: %s", exc)

    def reset(self, bank_id):
        try:
            self.client.delete_bank(bank_id)
        except Exception as exc:
            log.debug("delete_bank(%s): %s", bank_id, exc)
        self._ready.discard(bank_id)


class LocalMemory:
    """In-process stand-in with the same behaviour our code relies on.

    Recall is keyword overlap + exact tag filtering; reflect returns the matching
    memories. Good enough for tests and offline rehearsal, not a Hindsight
    replacement (no entity graph, no temporal reasoning, no LLM synthesis).
    """

    name = "Local (offline)"

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else None
        self.banks: dict[str, list[dict]] = {}
        self.directives: dict[str, list[str]] = {}
        self._lock = threading.RLock()
        if self.path and self.path.exists():
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            self.banks, self.directives = saved["banks"], saved["directives"]

    def _save(self):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps({"banks": self.banks, "directives": self.directives}, ensure_ascii=False),
                encoding="utf-8",
            )

    def ensure_bank(self, bank_id, *, mission, verbatim):
        self.banks.setdefault(bank_id, [])

    def retain(self, bank_id, content, *, timestamp=None, metadata=None, tags=None,
               entities=None, document_id=None):
        with self._lock:
            self.banks.setdefault(bank_id, []).append(
                {"text": content, "metadata": metadata or {}, "tags": tags or [], "occurred": timestamp}
            )
            self._save()

    def recall(self, bank_id, query, *, tags=None, match_all=True):
        words = set(re.findall(r"[a-z0-9]+", query.lower()))
        hits = []
        with self._lock:
            stored = list(self.banks.get(bank_id, []))
        for m in stored:
            if tags:
                have = set(m["tags"])
                ok = set(tags) <= have if match_all else bool(set(tags) & have)
                if not ok:
                    continue
            score = len(words & set(re.findall(r"[a-z0-9]+", m["text"].lower())))
            if tags or score:
                hits.append((score, m))
        hits.sort(key=lambda h: -h[0])
        return [Recalled(m["text"], dict(m["metadata"]), list(m["tags"]), m["occurred"]) for _, m in hits]

    def reflect(self, bank_id, query, *, tags=None):
        found = self.recall(bank_id, query, tags=tags, match_all=False)[:12]
        if not found:
            return "No memories match this question yet."
        return "Based on memory:\n" + "\n".join(f"- {r.text}" for r in found)

    def add_directive(self, bank_id, name, content):
        self.directives.setdefault(bank_id, []).append(content)
        self._save()

    def reset(self, bank_id):
        self.banks.pop(bank_id, None)
        self.directives.pop(bank_id, None)
        self._save()
