from typing import List, Literal, Optional

from pydantic import BaseModel, Field

MAX_CHARS = 20_000


class HumanizeReq(BaseModel):
    text: str = Field(..., min_length=1, max_length=MAX_CHARS)
    preset: Literal["natural", "casual", "academic", "simple", "marketing"] = "natural"


class DiffPart(BaseModel):
    op: Literal["same", "removed", "added"]
    text: str


class HumanizeRes(BaseModel):
    output: str
    score_before: Optional[int] = None  # None means inconclusive (under 80 words)
    score_after: Optional[int] = None
    iterations: int = 0  # extra passes over marked sentences, 2 at most
    blocks_total: int = 0
    blocks_kept: int = 0  # blocks left as they were because no rewrite passed the fact checks
    diff: List[DiffPart] = []
    warnings: List[str] = []
