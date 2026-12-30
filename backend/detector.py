"""Entry point of the AI detector. The logic lives in backend/detection."""
from .detection.ensemble import analyze as analyze_text

__all__ = ["analyze_text"]
