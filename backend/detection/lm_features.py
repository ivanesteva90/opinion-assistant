"""Predictability signals from a small local language model.

The text never leaves the server. If the model is missing or DETECTOR_LM=0,
`token_stats` returns None and the ensemble falls back to style signals only.
"""
import os
import threading
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np

from .fetch_model import model_dir

WINDOW = 256  # tokens scored per pass, keeps memory flat on long texts
CONTEXT = 64  # tokens of left context repeated between passes
BOS = 0

FEATURES = ["surprise", "surprise_std", "entropy", "discrepancy", "top1", "top5", "top20", "sentence_surprise_std"]

_lock = threading.Lock()
_state: Optional[Tuple] = None
_failed = False


@dataclass
class TokenStats:
    start: np.ndarray  # character offset of each token
    nll: np.ndarray  # surprise: -log p(token | previous tokens)
    entropy: np.ndarray  # how open the model thought the next word was
    variance: np.ndarray  # variance of log p under the model
    rank: np.ndarray  # 0 when the token was the model's first choice

    def slice(self, begin: int, end: int) -> "TokenStats":
        m = (self.start >= begin) & (self.start < end)
        return TokenStats(self.start[m], self.nll[m], self.entropy[m], self.variance[m], self.rank[m])


def _load() -> Optional[Tuple]:
    global _state, _failed
    if _state is not None or _failed:
        return _state
    with _lock:
        if _state is not None or _failed:
            return _state
        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer

            folder = model_dir()
            options = ort.SessionOptions()
            options.intra_op_num_threads = int(os.getenv("DETECTOR_LM_THREADS", "2"))
            options.enable_cpu_mem_arena = False
            session = ort.InferenceSession(
                str(folder / "model_int8.onnx"), options, providers=["CPUExecutionProvider"]
            )
            _state = (session, Tokenizer.from_file(str(folder / "tokenizer.json")))
        except Exception as e:
            print(f"Detector: local language model unavailable, using style signals only ({e})")
            _failed = True
    return _state


def available() -> bool:
    return os.getenv("DETECTOR_LM", "1") != "0" and _load() is not None


def _logits(session, ids: List[int]) -> np.ndarray:
    n = len(ids)
    feeds = {
        "input_ids": np.array([ids], dtype=np.int64),
        "attention_mask": np.ones((1, n), dtype=np.int64),
        "position_ids": np.arange(n, dtype=np.int64)[None],
    }
    for node in session.get_inputs():
        if node.name.startswith("past_key_values"):
            feeds[node.name] = np.zeros((1, node.shape[1], 0, node.shape[3]), dtype=np.float32)
    return session.run(["logits"], feeds)[0][0]


def token_stats(text: str) -> Optional[TokenStats]:
    if not available():
        return None
    session, tokenizer = _state  # type: ignore[misc]
    encoding = tokenizer.encode(text)
    ids = [BOS] + encoding.ids
    if len(ids) < 2:
        return None

    columns: List[List[np.ndarray]] = [[], [], [], []]
    pos = 1
    while pos < len(ids):
        end = min(len(ids), pos + WINDOW)
        left = max(0, pos - 1 - CONTEXT)
        logits = _logits(session, ids[left : end - 1])[pos - 1 - left :]
        targets = np.array(ids[pos:end])
        for i in range(0, len(targets), 64):
            part, tgt = logits[i : i + 64], targets[i : i + 64]
            shifted = part - part.max(axis=1, keepdims=True)
            logp = shifted - np.log(np.exp(shifted).sum(axis=1, keepdims=True))
            p = np.exp(logp)
            own = logp[np.arange(len(tgt)), tgt]
            expected = (p * logp).sum(axis=1)
            columns[0].append(-own)
            columns[1].append(-expected)
            columns[2].append((p * logp**2).sum(axis=1) - expected**2)
            columns[3].append((logp > own[:, None]).sum(axis=1))
        pos = end

    nll, entropy, variance, rank = (np.concatenate(c) for c in columns)
    start = np.array([a for a, _ in encoding.offsets])
    return TokenStats(start, nll, entropy, variance, rank)


def discrepancy(s: TokenStats) -> float:
    """How much more predictable the text is than a random sample from the model."""
    if len(s.nll) == 0:
        return 0.0
    return float((s.entropy - s.nll).mean() / np.sqrt(max(1e-6, float(s.variance.mean()))))


def lm_features(s: TokenStats, sentence_spans: List[Tuple[int, int]]) -> Dict[str, float]:
    per_sentence = [part.nll.mean() for part in (s.slice(a, b) for a, b in sentence_spans) if len(part.nll) >= 5]
    return {
        "surprise": float(s.nll.mean()),
        "surprise_std": float(s.nll.std()),
        "entropy": float(s.entropy.mean()),
        "discrepancy": discrepancy(s),
        "top1": float((s.rank < 1).mean()),
        "top5": float((s.rank < 5).mean()),
        "top20": float((s.rank < 20).mean()),
        "sentence_surprise_std": float(np.std(per_sentence)) if len(per_sentence) > 1 else 0.0,
    }
