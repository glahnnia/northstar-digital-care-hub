"""Pure helpers for outreach validation and readable referral labels.

This is a conservative, rule-based screening aid. It is not clinical NLP.
"""
import re


def _options(items):
    return {
        f"{r['referral_code']} · ID {r['referral_id']} · {r['current_status']} · {r['current_priority'] or 'Unconfirmed'}": r
        for r in items
    }


# Explicit positive and negative evidence is screened independently.
# Avoid matching bare terms like 'answer' or 'contact', which are ambiguous.
_POSITIVE_CONTACT = (
    r'\b(?:successfully\s+)?(?:contacted|reached|spoke\s+(?:with|to))\s+(?:the\s+)?client\b',
    r'\bclient\s+(?:was\s+)?(?:successfully\s+)?(?:contacted|reached)\b',
    r'\bclient\s+(?:answered|picked\s+up)(?:\s+the\s+phone)?\b',
    r'\b(?:successful\s+(?:client\s+)?contact|successful\s+(?:client\s+)?conversation)\s+(?:was\s+)?(?:completed|made|established|occurred)\b',
    r'\b(?:conversation|discussion)\s+with\s+(?:the\s+)?client\s+(?:took\s+place|occurred)\b',
)
_NEGATIVE_CONTACT = (
    r'\b(?:client|patient)\s+(?:did\s+not|didn.t|never|could\s+not|couldn.t)\s+(?:answer|pick\s+up|respond)\b',
    r'\b(?:client|patient)\s+(?:was\s+)?(?:unavailable|not\s+reached|unreachable)\b',
    r'\b(?:no\s+answer|no\s+response|no\s+successful\s+contact|no\s+conversation)\b',
    r'\b(?:unable|failed|could\s+not|did\s+not)\s+to?\s*(?:reach|contact|speak\s+with)\s+(?:the\s+)?client\b',
    r'\b(?:left|sent)\s+(?:a\s+)?voicemail\b',
    r'\b(?:voicemail\s+left|call\s+(?:was\s+)?unanswered)\b',
)
_NEGATION_PREFIX = re.compile(
    r'(?:\b(?:not|never|no|without|didn.t|couldn.t|wasn.t|weren.t)\b\s*){1,3}$', re.I
)


def _contains_affirmative_positive(text):
    for pattern in _POSITIVE_CONTACT:
        for match in re.finditer(pattern, text, flags=re.I):
            # Don't mistake e.g. "did not successfully contact client" for success.
            prefix = text[max(0, match.start()-45):match.start()]
            if _NEGATION_PREFIX.search(prefix):
                continue
            # "if client answered" is not a report that contact occurred.
            if re.search(r'\b(?:if|whether)\s*$', prefix, re.I):
                continue
            return True
    return False


def note_conflict(result, notes):
    """Flag explicit, likely contradictions; do not infer facts from arbitrary prose.

    A flagged narrative cannot be submitted through the sandbox UI even if its
    review-acknowledgment checkbox is checked. This is advisory text screening,
    not a substitute for human documentation review.
    """
    text = ' '.join(str(notes or '').casefold().split())
    positive = _contains_affirmative_positive(text)
    negative = any(re.search(pattern, text) for pattern in _NEGATIVE_CONTACT)
    if result in ('No Answer', 'Voicemail', 'Undeliverable'):
        return positive
    if result == 'Reached':
        return negative
    return False
