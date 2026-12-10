"""Recherche BM25 en Python pur : déterministe, sans dépendance, sans bonus codé en dur."""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

from src.rag.documents import Chunk

STOPWORDS = {
    # français
    "au", "aux", "avec", "ce", "ces", "cet", "cette", "dans", "de", "des", "du", "elle", "en", "est", "et", "il", "ils",
    "je", "la", "le", "les", "leur", "lui", "ma", "mais", "me", "mes", "moi", "mon", "ne", "nos", "notre", "nous", "on",
    "ou", "par", "pas", "pour", "qu", "que", "qui", "sa", "se", "ses", "son", "sont", "sur", "ta", "te", "tes", "toi",
    "ton", "tu", "un", "une", "vos", "votre", "vous", "quel", "quelle", "quels", "quelles", "est-ce", "y", "a", "d", "l",
    "s", "t", "c", "j", "n", "m", "donne", "dis", "peux", "peut", "tout", "tous", "toutes", "toute", "fait", "faire",
    # anglais
    "the", "and", "for", "of", "to", "in", "is", "are", "what", "which", "my", "me", "your", "you", "it", "be", "an",
    "on", "with", "can", "give", "tell", "please", "all", "this", "that", "do",
}


def normalize(text: str) -> str:
    """Minuscules, sans accents, apostrophes typographiques ramenées à ``'``."""
    text = unicodedata.normalize("NFKD", text.lower().replace("’", "'"))
    return "".join(c for c in text if not unicodedata.combining(c))


def tokenize(text: str) -> list[str]:
    tokens = []
    for token in re.findall(r"[a-z0-9]+", normalize(text)):
        if token in STOPWORDS:
            continue
        # Racinisation minimale : « notes » et « note », « rendus » et « rendu » se rejoignent.
        if len(token) > 3 and token.endswith(("s", "x")) and not token[-2].isdigit():
            token = token[:-1]
        tokens.append(token)
    return tokens


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float


class BM25Index:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75) -> None:
        self.chunks = chunks
        self.k1, self.b = k1, b
        # Le titre et l'identifiant du document comptent dans chaque morceau : ils situent le passage.
        self._tf = [Counter(tokenize(f"{c.doc.title} {c.doc.doc_id.replace('_', ' ')} {c.text}")) for c in chunks]
        self._len = [sum(tf.values()) for tf in self._tf]
        self._avg = (sum(self._len) / len(self._len)) if self._len else 0.0
        df: Counter[str] = Counter()
        for tf in self._tf:
            df.update(tf.keys())
        n = len(chunks)
        self._idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def search(self, query: str, k: int = 4, allow=None) -> list[Hit]:
        """Les ``k`` meilleurs morceaux de score > 0.

        ``allow(chunk) -> bool`` filtre **avant** le classement : un morceau refusé
        n'est jamais évalué, et ne peut donc pas remonter dans le contexte.
        """
        terms = tokenize(query)
        hits: list[Hit] = []
        for i, chunk in enumerate(self.chunks):
            if allow is not None and not allow(chunk):
                continue
            tf, length = self._tf[i], self._len[i]
            score = 0.0
            for term in terms:
                f = tf.get(term, 0)
                if f:
                    norm = self.k1 * (1 - self.b + self.b * length / self._avg)
                    score += self._idf[term] * f * (self.k1 + 1) / (f + norm)
            if score > 0:
                hits.append(Hit(chunk, round(score, 6)))
        # Tri stable : score décroissant, puis identifiant du morceau.
        hits.sort(key=lambda h: (-h.score, h.chunk.chunk_id))
        return hits[:k]
