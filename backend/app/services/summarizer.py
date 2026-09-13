import re

from app.agent import prompts
from app.agent.schemas import SessionState
from app.providers.base import LLMProvider
from app.providers.factory import get_llm_provider
from app.services.duplicate_detector import normalize_area

PINCODE_RE = re.compile(r"^\d{6}$")


def summarize(session: SessionState, llm: LLMProvider | None = None) -> tuple[str, str | None]:
    """English-normalized summary + pincode_or_area for duplicate detection (Section 7).

    Returns (english_summary, pincode_or_area). pincode_or_area is None when no
    location was ever given in the conversation.
    """
    provider = llm if llm is not None else get_llm_provider()
    transcript_text = "\n".join(
        f"{'USER' if m['role'] == 'user' else 'AGENT'}: {m['content']}"
        for m in session.transcript
    )
    out = provider.chat(
        [{"role": "system", "content": prompts.summarize_system(
            session.language, session.category, transcript_text, session.collected_fields)}],
        tools=[prompts.SUMMARIZE_TOOL],
        tool_choice={"type": "function", "function": {"name": "summarize_complaint"}},
    )
    tc = (out.get("tool_calls") or [None])[0]
    args = tc["arguments"] if tc and tc.get("name") == "summarize_complaint" else {}
    summary = (args.get("english_summary") or "").strip() if isinstance(args, dict) else ""
    if not summary:
        # Last-resort deterministic fallback from collected fields — never block filing.
        parts = [session.category] + [v for v in session.collected_fields.values() if v.strip()]
        summary = "; ".join(parts)
    raw_area = (args.get("pincode_or_area") or "").strip() if isinstance(args, dict) else ""
    normalized = normalize_area(raw_area)
    if not normalized:
        return summary, None
    if PINCODE_RE.match(normalized):
        return summary, normalized
    return summary, normalized
