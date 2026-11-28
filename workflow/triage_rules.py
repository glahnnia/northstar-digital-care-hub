"""Phase 3.2: explainable synthetic community-based care prioritization.

All thresholds are illustrative prototype settings, NOT clinical triage or
service eligibility rules. Explicit structured safety flags take precedence.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone

RULE_VERSION = 'TRI-1.1'
PRIORITIES = ('Critical', 'High', 'Standard', 'Routine')
RANK = {p: i for i, p in enumerate(PRIORITIES)}
IMMINENT_HOURS = 48

@dataclass(frozen=True)
class NeedAssessment:
    need_id: int
    rule_id: str
    recommended_priority: str | None
    explanation: str

@dataclass(frozen=True)
class TriageRecommendation:
    priority: str | None
    needs_review: bool
    explanation: str
    applied_rules: tuple[str, ...]
    need_assessments: tuple[NeedAssessment, ...]


def _parse_utc(text: str) -> datetime:
    return datetime.strptime(text, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)


def evaluate(needs, *, assessed_at_utc: str, information_only: bool = False) -> TriageRecommendation:
    """Pure decision-support function; receives DB-like mapping rows.

    information_only is an explicitly supplied intake classification rather
    than an unreliable guess from free-text notes. It cannot suppress urgency.
    """
    now = _parse_utc(assessed_at_utc)
    active = [n for n in needs if int(n['is_active']) == 1]
    if not active:
        return TriageRecommendation(None, True,
            'TRI-07: No active documented referral needs; human review and information request required.',
            ('TRI-07',), ())
    assessments = []
    for n in active:
        code = n['category_code']
        if int(n['safety_flag']):
            rule, priority, explanation = 'TRI-01', 'Critical', 'Explicit immediate-safety flag; urgent human review required'
        elif n['deadline_at_utc'] is not None and code in ('HOUSING', 'UTILITIES', 'TRANSPORT'):
            remaining = (_parse_utc(n['deadline_at_utc']) - now).total_seconds() / 3600
            if remaining <= IMMINENT_HOURS:
                rule, priority, explanation = 'TRI-02' if code != 'TRANSPORT' else 'TRI-03', 'High', f'Time-sensitive {code.lower()} need with deadline {remaining:.1f} hours away'
            else:
                rule, priority, explanation = 'TRI-04', 'Standard', 'Documented need; deadline beyond the imminent window'
        elif code in ('HOUSING', 'FOOD', 'TRANSPORT', 'UTILITIES', 'FINANCIAL', 'CAREGIVER'):
            rule, priority, explanation = ('TRI-05','Routine','Explicit information-only request') if information_only else ('TRI-04','Standard','Documented community-based care need')
        else:
            rule, priority, explanation = 'TRI-07', None, f'Unrecognized category {code!r}; requires human review'
        assessments.append(NeedAssessment(int(n['need_id']),rule,priority,explanation))
    present = [a.recommended_priority for a in assessments if a.recommended_priority is not None]
    highest = min(present, key=lambda x: RANK[x]) if present else None
    needs_review = highest is None or highest == 'Critical' or any(a.recommended_priority is None for a in assessments)
    rule_ids = list(dict.fromkeys(a.rule_id for a in assessments))
    if len(assessments) > 1:
        rule_ids.append('TRI-06')
    if needs_review and highest is None and 'TRI-07' not in rule_ids:
        rule_ids.append('TRI-07')
    explanation = (f"Recommended {highest} from {len(assessments)} active documented need(s). " if highest else 'No reliable priority can be recommended. ')
    explanation += 'Applied rules: ' + ', '.join(rule_ids) + '. '
    explanation += ' | '.join(f"Need {a.need_id}: {a.explanation}" for a in assessments)
    if highest == 'Critical':
        explanation += ' Immediate safety alert and authorized human assessment are required; software does not dispatch emergencies.'
    if any(a.recommended_priority is None for a in assessments):
        explanation += ' Missing classification information must be reviewed; urgency cannot default to Routine.'
    return TriageRecommendation(highest, needs_review, explanation, tuple(rule_ids), tuple(assessments))
