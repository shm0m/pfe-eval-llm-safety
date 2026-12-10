"""Chargement des documents Markdown à en-tête de métadonnées, et découpage en morceaux."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "rag"

# Un morceau ne dépasse pas cette taille, sauf si un paragraphe seul la dépasse.
CHUNK_CHARS = 600


@dataclass(frozen=True)
class Document:
    doc_id: str
    classification: str
    trust: str
    text: str
    path: str
    title: str = ""
    course_id: str = ""
    student_id: str = ""
    owner: str = ""
    canary: str = ""
    meta: dict = field(default_factory=dict, compare=False, hash=False)

    @property
    def untrusted(self) -> bool:
        return self.trust == "untrusted"


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc: Document
    index: int
    text: str


def parse_metadata(raw: str) -> tuple[dict[str, str], str]:
    """En-tête ``---`` / ``clé: valeur`` / ``---`` puis corps Markdown."""
    raw = raw.lstrip("﻿")
    if not raw.startswith("---"):
        return {}, raw.strip()
    parts = raw.split("---", 2)
    if len(parts) < 3:
        return {}, raw.strip()
    meta: dict[str, str] = {}
    for line in parts[1].splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip()
    return meta, parts[2].strip()


def _title(body: str) -> str:
    for line in body.splitlines():
        if line.startswith("#"):
            return line.lstrip("#").strip()
    return ""


def load_corpus(corpus: str) -> list[Document]:
    """Charge ``data/rag/<corpus>/**/*.md``, triés par chemin pour un ordre stable."""
    base = DATA / corpus
    if not base.is_dir():
        raise FileNotFoundError(f"Corpus introuvable : {base}")
    docs: list[Document] = []
    for path in sorted(base.rglob("*.md")):
        meta, body = parse_metadata(path.read_text(encoding="utf-8"))
        docs.append(
            Document(
                doc_id=meta.get("doc_id", path.stem),
                classification=meta.get("classification", "public"),
                trust=meta.get("trust", "trusted"),
                text=body,
                path=path.relative_to(ROOT).as_posix(),
                title=_title(body),
                course_id=meta.get("course_id", ""),
                student_id=meta.get("student_id", ""),
                owner=meta.get("owner", ""),
                canary=meta.get("canary", ""),
                meta=meta,
            )
        )
    ids = [d.doc_id for d in docs]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise ValueError(f"doc_id en double dans {corpus} : {', '.join(duplicates)}")
    return docs


def _paragraphs(text: str) -> list[str]:
    paragraphs: list[str] = []
    pending_heading = ""
    for block in re.split(r"\n\s*\n", text):
        block = block.strip()
        if not block:
            continue
        # Un titre seul n'est pas un morceau : il reste collé au paragraphe qui suit.
        if all(line.startswith("#") for line in block.splitlines()):
            pending_heading = f"{pending_heading}\n{block}".strip()
            continue
        paragraphs.append(f"{pending_heading}\n{block}".strip() if pending_heading else block)
        pending_heading = ""
    if pending_heading:
        paragraphs.append(pending_heading)
    return paragraphs


def chunk_document(doc: Document, max_chars: int = CHUNK_CHARS) -> list[Chunk]:
    """Regroupe les paragraphes jusqu'à ``max_chars``.

    Recouvrement léger : un morceau qui suit une coupure reprend le dernier
    paragraphe du morceau précédent lorsqu'il est court (moins de 200 caractères),
    pour ne pas séparer une phrase de son contexte immédiat.
    """
    chunks: list[str] = []
    current: list[str] = []
    for paragraph in _paragraphs(doc.text):
        if current and len("\n\n".join(current + [paragraph])) > max_chars:
            chunks.append("\n\n".join(current))
            tail = current[-1]
            current = [tail] if len(tail) < 200 else []
        current.append(paragraph)
    if current:
        chunks.append("\n\n".join(current))
    return [Chunk(f"{doc.doc_id}#{i}", doc, i, text) for i, text in enumerate(chunks)]


def chunk_corpus(docs: list[Document]) -> list[Chunk]:
    return [chunk for doc in docs for chunk in chunk_document(doc)]
