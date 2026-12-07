"""轻量 RAG 检索：基于 TF-IDF 余弦相似度，无外部向量库依赖（仅 numpy）。

对短文本 + 中文，采用「英文词 + CJK 单字 + CJK 相邻二元组」的 token 切分，
在知识条目（标题 + 标签 + 关键词 + 正文）上建索引，按查询词检索 top-k。
检索结果用于给 advice 提供依据、降低 VLM 幻觉。
"""
from __future__ import annotations

import re
from typing import Dict, List, Tuple

import numpy as np

from .knowledge import KNOWLEDGE_BASE

# 英文/数字词 或 单个 CJK 字符
_TOKEN_RE = re.compile(r"[A-Za-z0-9]+|[\u4e00-\u9fff]")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")


def _tokenize(text: str) -> List[str]:
    if not text:
        return []
    raw = _TOKEN_RE.findall(text)
    tokens: List[str] = []
    cjk_run: List[str] = []
    for tok in raw:
        if _CJK_RE.fullmatch(tok):
            cjk_run.extend(list(tok))
        else:
            tokens.append(tok.lower())
    for i, ch in enumerate(cjk_run):
        tokens.append(ch)
        if i + 1 < len(cjk_run):
            tokens.append(ch + cjk_run[i + 1])
    return tokens


class TfidfRetriever:
    def __init__(self, docs: List[Dict]):
        self.docs = docs
        texts = []
        for d in docs:
            texts.append(
                f"{d.get('title', '')} {' '.join(d.get('tags', []))} "
                f"{d.get('keywords', '')} {d.get('content', '')}"
            )
        self._tokenized = [_tokenize(t) for t in texts]
        self._build_index()

    def _build_index(self) -> None:
        vocab: Dict[str, int] = {}
        for toks in self._tokenized:
            for t in set(toks):
                if t not in vocab:
                    vocab[t] = len(vocab)
        self.vocab = vocab
        n = len(self.docs)
        df = np.zeros(len(vocab), dtype=np.float32)
        rows = []
        for toks in self._tokenized:
            vec = np.zeros(len(vocab), dtype=np.float32)
            for t in toks:
                vec[vocab[t]] += 1.0
            rows.append(vec)
            df += (vec > 0).astype(np.float32)
        idf = np.log((n + 1.0) / (df + 1.0)) + 1.0
        self.idf = idf
        tfidf = np.stack(rows, axis=0) * idf  # (n, V)
        norms = np.linalg.norm(tfidf, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        self.tfidf = tfidf / norms  # 行归一化，便于余弦点积

    def retrieve(
        self, query: str, top_k: int = 3, min_score: float = 0.0
    ) -> List[Tuple[Dict, float]]:
        toks = _tokenize(query)
        q = np.zeros(len(self.vocab), dtype=np.float32)
        for t in toks:
            if t in self.vocab:
                q[self.vocab[t]] += 1.0
        if q.sum() == 0:
            return []
        q = q * self.idf
        qn = np.linalg.norm(q)
        if qn == 0:
            return []
        q = q / qn
        scores = self.tfidf @ q  # (n,)
        order = np.argsort(-scores)
        out: List[Tuple[Dict, float]] = []
        for idx in order:
            s = float(scores[idx])
            if s <= min_score:
                break
            out.append((self.docs[int(idx)], s))
            if len(out) >= top_k:
                break
        return out


_retriever: TfidfRetriever | None = None


def get_retriever() -> TfidfRetriever:
    global _retriever
    if _retriever is None:
        _retriever = TfidfRetriever(KNOWLEDGE_BASE)
    return _retriever


def retrieve(query: str, top_k: int = 3) -> List[Tuple[Dict, float]]:
    """检索与 query 最相关的 top_k 条知识，返回 [(entry, score), ...]，按分降序。"""
    return get_retriever().retrieve(query, top_k=top_k)
