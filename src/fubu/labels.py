"""Decode 32-bit packed LabelFlags from status records.

Bit layout matches LabelFlags.java exactly:
  Bits 0-1:   sentiment (0=negative, 1=neutral, 2=positive)
  Bits 2-3:   toxicity_severity (0=none, 1=mild, 2=moderate, 3=severe)
  Bits 4-6:   bot_likelihood (0=definitely_not .. 4=definitely_bot)
  Bit 7:      is_conspiracy
  Bit 8:      is_misinfo
  Bit 9:      has_labels
  Bits 10-13: conspiracy_type (0=none, 1=reports, 2=implies, 3=debunks, 4=questions)
  Bits 14-17: misinfo_type (0=none .. 5=unverified)
  Bits 18-21: frame_type (0=none .. 7=health, 15=other)
  Bit 22:     mobilization
  Bits 23-25: persuasive_strength (0=none .. 3=strong)
  Bits 26-29: moral_emotion (0=none .. 4=other_praising)
  Bits 30-31: reserved
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

# --- Enum tables (index → string) ---

SENTIMENT = ("negative", "neutral", "positive")
TOXICITY_SEVERITY = ("none", "mild", "moderate", "severe")
BOT_LIKELIHOOD = ("definitely_not", "probably_not", "uncertain", "probably_bot", "definitely_bot")
CONSPIRACY_TYPE = ("none", "reports", "implies", "debunks", "questions")
MISINFO_TYPE = ("none", "false_claim", "misleading", "out_of_context", "satire", "unverified")
FRAME_TYPE = {0: "none", 1: "corruption", 2: "rights", 3: "safety", 4: "economy",
              5: "morality", 6: "fairness", 7: "health", 15: "other"}
PERSUASIVE_STRENGTH = ("none", "weak", "moderate", "strong")
MORAL_EMOTION = ("none", "self_condemning", "self_praising", "other_condemning", "other_praising")

NO_LABELS = 0


@dataclass(frozen=True, slots=True)
class Labels:
    """Decoded label flags from a single status."""

    raw: int

    sentiment: str
    toxicity_severity: str
    bot_likelihood: str
    is_conspiracy: bool
    is_misinfo: bool
    has_labels: bool
    conspiracy_type: str
    misinfo_type: str
    frame_type: str
    mobilization: bool
    persuasive_strength: str
    moral_emotion: str

    @property
    def is_toxic(self) -> bool:
        return self.toxicity_severity != "none"


def decode(flags: int) -> Optional[Labels]:
    """Decode a 32-bit packed label integer into a Labels object.

    Returns None if flags == 0 (NO_LABELS).
    """
    if flags == NO_LABELS:
        return None

    sentiment_i = (flags >> 0) & 0b11
    toxicity_i = (flags >> 2) & 0b11
    bot_i = (flags >> 4) & 0b111
    conspiracy_type_i = (flags >> 10) & 0b1111
    misinfo_type_i = (flags >> 14) & 0b1111
    frame_type_i = (flags >> 18) & 0b1111
    persuasive_i = (flags >> 23) & 0b111
    moral_i = (flags >> 26) & 0b1111

    return Labels(
        raw=flags,
        sentiment=SENTIMENT[sentiment_i] if sentiment_i < len(SENTIMENT) else f"unknown({sentiment_i})",
        toxicity_severity=TOXICITY_SEVERITY[toxicity_i] if toxicity_i < len(TOXICITY_SEVERITY) else f"unknown({toxicity_i})",
        bot_likelihood=BOT_LIKELIHOOD[bot_i] if bot_i < len(BOT_LIKELIHOOD) else f"unknown({bot_i})",
        is_conspiracy=bool(flags & (1 << 7)),
        is_misinfo=bool(flags & (1 << 8)),
        has_labels=bool(flags & (1 << 9)),
        conspiracy_type=CONSPIRACY_TYPE[conspiracy_type_i] if conspiracy_type_i < len(CONSPIRACY_TYPE) else f"unknown({conspiracy_type_i})",
        misinfo_type=MISINFO_TYPE[misinfo_type_i] if misinfo_type_i < len(MISINFO_TYPE) else f"unknown({misinfo_type_i})",
        frame_type=FRAME_TYPE.get(frame_type_i, f"unknown({frame_type_i})"),
        mobilization=bool(flags & (1 << 22)),
        persuasive_strength=PERSUASIVE_STRENGTH[persuasive_i] if persuasive_i < len(PERSUASIVE_STRENGTH) else f"unknown({persuasive_i})",
        moral_emotion=MORAL_EMOTION[moral_i] if moral_i < len(MORAL_EMOTION) else f"unknown({moral_i})",
    )


def decode_raw(flags: int) -> Optional[dict]:
    """Decode to a plain dict of integer values (avoids string lookups)."""
    if flags == NO_LABELS:
        return None
    return {
        "sentiment": (flags >> 0) & 0b11,
        "toxicity_severity": (flags >> 2) & 0b11,
        "bot_likelihood": (flags >> 4) & 0b111,
        "is_conspiracy": bool(flags & (1 << 7)),
        "is_misinfo": bool(flags & (1 << 8)),
        "has_labels": bool(flags & (1 << 9)),
        "conspiracy_type": (flags >> 10) & 0b1111,
        "misinfo_type": (flags >> 14) & 0b1111,
        "frame_type": (flags >> 18) & 0b1111,
        "mobilization": bool(flags & (1 << 22)),
        "persuasive_strength": (flags >> 23) & 0b111,
        "moral_emotion": (flags >> 26) & 0b1111,
    }
