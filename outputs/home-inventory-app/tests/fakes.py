"""Test doubles (QW-4, decision PD-17)."""

from app.services.vision import HeuristicVisionProvider


class FakeLLMVisionProvider(HeuristicVisionProvider):
    """Stands in for a real LLM vision provider in tests.

    The app only creates suggestions from uploads when VISION_PROVIDER names
    an LLM provider. The ``fake_llm`` fixture sets one and returns this
    provider instead, which gives fixed, filename-based detections (the
    heuristic rules) with no network call and no model server.
    """
