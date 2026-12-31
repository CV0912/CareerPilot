"""Local retrieval. The lightweight mode uses inverse document frequency."""

import math
import os
import re
from collections import Counter
from pathlib import Path

STOP = set(
    "the how what can you for with and who does are this that about tell more from there have where when which any please much".split()
)


def words(text):
    return {
        w.rstrip("s")
        for w in re.findall(r"\w+", text.lower())
        if len(w) >= 2
        and w not in STOP
        and w not in {"is", "of", "to", "in", "me", "it", "do", "an", "on"}
    }


def chunks(document, tokenizer=None):
    """Keep sentence boundaries where possible, carrying a short tail forward."""
    encode = tokenizer.tokenize if tokenizer else str.split
    decode = tokenizer.convert_tokens_to_string if tokenizer else " ".join
    heading = "Company overview"
    body = []
    for line in document.splitlines() + ["7.  End"]:
        line = line.strip().lstrip("\ufeff")
        if re.match(r"^\d(?:\.\d+|\.)\s{2,}", line):
            if body:
                yield heading, decode(body)
            heading, body = line, []
            continue
        limit = 200 - len(encode(heading))
        for sentence in re.split(r"(?<=[.!?])\s+", line):
            tokens = encode(sentence)
            if len(body) + len(tokens) > limit and body:
                yield heading, decode(body)
                body = body[-min(30, len(body)) :] if len(tokens) <= limit - 30 else []
            while len(tokens) > limit:
                yield heading, decode(tokens[:limit])
                tokens = tokens[limit - 30 :]
            body.extend(tokens)


class Knowledge:
    def __init__(self):
        self.encoder = None
        if os.getenv("SEMANTIC") == "1":
            import faiss
            from sentence_transformers import SentenceTransformer

            self.encoder = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
            self.index = faiss.IndexFlatIP(384)

        source = Path(__file__).with_name("kb.txt").read_text(encoding="utf-8-sig")
        self.pages = list(chunks(source, getattr(self.encoder, "tokenizer", None)))
        texts = [" ".join(page) for page in self.pages]
        self.terms = list(map(words, texts))
        self.frequency = Counter(term for terms in self.terms for term in terms)
        if self.encoder:
            self.index.add(self.encoder.encode(texts, normalize_embeddings=True))

    def search_kb(self, question):
        if self.encoder:
            vector = self.encoder.encode([question], normalize_embeddings=True)
            scores, ids = self.index.search(vector, 3)
            return [
                self.pages[i] for score, i in zip(scores[0], ids[0]) if score >= 0.34
            ]

        query = words(question)

        def relevance(i):
            common = self.terms[i] & query
            heading_terms = words(self.pages[i][0])
            title_bonus = 3 * len(query & heading_terms)
            return title_bonus + sum(
                math.log(1 + len(self.pages) / self.frequency[t]) for t in common
            )

        ranked = sorted(range(len(self.pages)), key=relevance, reverse=True)
        return [self.pages[i] for i in ranked[:3] if relevance(i) > 1]
