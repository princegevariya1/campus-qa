import re
import time
import fitz  # PyMuPDF
import numpy as np
import ollama
from rank_bm25 import BM25Okapi

MODEL, EMBED, PDF = "qwen3.5:2b", "nomic-embed-text", "doc.pdf"
CHUNK, OVERLAP, TOP_K = 220, 40, 4  # sizes in words
NOT_FOUND = "Not found in the document"
SYSTEM = (
    "Answer using ONLY the passages given. "
    f"If they do not contain the answer, reply exactly: {NOT_FOUND}. "
    "Otherwise answer in at most 3 sentences and end with the page used, like [p. 12]."
)


def words(text):
    return re.findall(r"\w+", text.lower())


def load_chunks():
    chunks = []
    for page_no, page in enumerate(fitz.open(PDF), start=1):
        w = page.get_text().split()
        for i in range(0, len(w), CHUNK - OVERLAP):
            chunks.append({"page": page_no, "text": " ".join(w[i:i + CHUNK])})
            if i + CHUNK >= len(w):
                break
    return chunks


class Index:
    def __init__(self):
        self.chunks = load_chunks()
        vectors = []
        for i in range(0, len(self.chunks), 32):
            batch = ["search_document: " + c["text"] for c in self.chunks[i:i + 32]]
            vectors += ollama.embed(model=EMBED, input=batch).embeddings
        v = np.array(vectors)
        self.vectors = v / np.linalg.norm(v, axis=1, keepdims=True)
        self.bm25 = BM25Okapi([words(c["text"]) for c in self.chunks])

    def search(self, question, hybrid=True):
        q = np.array(ollama.embed(model=EMBED, input="search_query: " + question).embeddings[0])
        order = np.argsort(-(self.vectors @ q))
        if hybrid:  # combine meaning and keyword rankings
            keyword = np.argsort(-self.bm25.get_scores(words(question)))
            score = np.zeros(len(self.chunks))
            for ranking in (order, keyword):
                score[ranking] += 1 / (60 + np.arange(len(ranking)))
            order = np.argsort(-score)
        return [self.chunks[i] for i in order[:TOP_K]]


def ask(index, question, hybrid=True):
    start = time.time()
    hits = index.search(question, hybrid)
    context = "\n\n".join(f"[p. {h['page']}] {h['text']}" for h in hits)
    reply = ollama.chat(
        model=MODEL,
        think=False,
        options={"temperature": 0, "num_ctx": 4096, "num_predict": 300},
        messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Passages:\n{context}\n\nQuestion: {question}"},
        ],
    )
    return reply.message.content.strip(), hits, time.time() - start
