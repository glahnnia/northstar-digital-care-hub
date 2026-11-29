"""Conservative, rule-based outreach note screening for the demo workflow.

Only explicit, narrow contact assertions are classified. The screening is NOT
clinical NLP. Mixed contact evidence requires a documented human review reason.
"""
from __future__ import annotations

import re


def _options(items):
    return {
        f"{r['referral_code']} · ID {r['referral_id']} · {r['current_status']} · {r['current_priority'] or 'Unconfirmed'}": r
        for r in items
    }


_POSITIVE_CONTACT = (
    r'\b(?:successfully\s+)?(?:contacted|reached|spoke\s+(?:with|to)|talked\s+(?:with|to))\s+(?:the\s+)?client\b',
    r'\bclient\s+(?:was\s+)?(?:successfully\s+)?(?:contacted|reached)\b',
    r'\bclient\s+(?:answered|picked\s+up)(?:\s+the\s+phone)?\b',
    r'\b(?:successful\s+(?:client\s+)?contact|successful\s+(?:client\s+)?conversation)\s+(?:was\s+)?(?:completed|made|established|occurred)\b',
    r'\b(?:conversation|discussion)\s+with\s+(?:the\s+)?client\s+(?:took\s+place|occurred)\b',
    r'\b(?:we|i)\s+(?:spoke|talked)(?:\s+(?:with|to)\s+(?:the\s+)?client)?\b',
)

_NEGATIVE_CONTACT = (
    r'\b(?:client|patient)\s+(?:did\s+not|didn.t|never|could\s+not|couldn.t)\s+(?:answer|pick\s+up|respond)\b',
    r'\b(?:client|patient)\s+(?:was\s+)?(?:unavailable|not\s+reached|unreachable)\b',
    r'\bno\s+(?:successful\s+)?(?:client\s+)?contact\s+(?:was\s+)?(?:made|occurred|established)\b',
    r'\bno\s+conversation\s+(?:with\s+(?:the\s+)?client)?\b',
    r'\bno\s+answer\b',
    # "no response from landlord" describes another party and is not client noncontact.
    r'\bno\s+response\s+(?:from\s+(?:the\s+)?(?:client|patient)|to\s+(?:our\s+|the\s+)?(?:call|outreach))\b',
    r'\b(?:unable|failed|could\s+not|did\s+not)\s+to?\s*(?:reach|contact|speak\s+with)\s+(?:the\s+)?client\b',
    r'\b(?:left|sent)\s+(?:a\s+)?voicemail\b',
    r'\b(?:voicemail\s+left|call\s+(?:was\s+)?unanswered|call\s+went\s+to\s+voicemail)\b',
)

_NEGATION_PREFIX = re.compile(r'(?:\b(?:not|never|no|without|didn.t|couldn.t|wasn.t|weren.t)\b\s*){1,3}$', re.I)


def _contains_positive(text):
    for pattern in _POSITIVE_CONTACT:
        for match in re.finditer(pattern, text, flags=re.I):
            prefix = text[max(0, match.start() - 45):match.start()]
            if _NEGATION_PREFIX.search(prefix):
                continue
            if re.search(r'\b(?:if|whether)\s*$', prefix, re.I):
                continue
            return True
    return False


def classify_contact_notes(result, notes):
    """Return 'ok', 'review', or 'block' for a documented outreach outcome.

    - Explicit evidence opposite to the structured result => block.
    - Mixed positive/negative evidence => review (could be multiple attempts).
    - No decisive mismatch => ok. This is intentionally NOT exhaustive NLP.
    """
    text = ' '.join(str(notes or '').casefold().split())
    positive = _contains_positive(text)
    negative = any(re.search(p, text, flags=re.I) for p in _NEGATIVE_CONTACT)
    if result in ('No Answer', 'Voicemail', 'Undeliverable'):
        if positive and negative:
            return 'review'
        return 'block' if positive else 'ok'
    if result == 'Reached':
        if positive and negative:
            return 'review'
        return 'block' if negative else 'ok'
    return 'ok'


def note_conflict(result, notes):
    """Backward-compatible explicit-conflict check for existing UI/test callers."""
    return classify_contact_notes(result, notes) == 'block'
