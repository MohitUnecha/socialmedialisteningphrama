from __future__ import annotations

import re
from typing import Any


CATEGORIES = {
    "affordability",
    "caregiver_support",
    "physician_guidance",
    "misinformation",
    "positive_sentiment",
    "general_complaint",
    "safety_escalation",
    "adherence_support",
    "insurance_navigation",
    "access_support",
    "emotional_support",
    "community_resources",
    # New categories
    "treatment_failure",
    "end_of_life",
    "clinical_trial_inquiry",
    "competitor_mention",
    "dark_humor",
    "side_effect_management",
    "drug_interaction_inquiry",
    "mental_health_impact",
    "patient_advocacy",
    "media_press_inquiry",
    "unknown",
}

SAFETY_PATTERNS = {
    # adverse_event: new, serious, or worsening symptoms.  Known side effects that
    # someone is asking HOW to manage are suppressed downstream via _is_management_query().
    "adverse_event": re.compile(
        r"\b(adverse event|new reaction|unexpected reaction|worsening|worsened|"
        r"hospital|hospitalised|hospitalized|\ber\b|emergency room|admitted|harm|injur|death|severe reaction|"
        r"numbness|neuropathy|liver enzymes|elevated enzymes|shortness of breath|chest pain|seizure|"
        r"anaphylaxis|allergic reaction|severe swelling|edema|"
        # expanded: "severe <symptom>" family
        r"severe (nausea|vomiting|pain|headache|dizziness|diarrhea|diarrhoea|rash|bleeding|fatigue|cramp|cramps)|"
        # expanded: individual serious symptoms / events
        r"blood clot|pulmonary embolism|stroke|heart attack|cardiac arrest|"
        r"kidney failure|renal failure|liver failure|hepatic failure|"
        r"passed out|blacked out|collapsed|fainted|loss of consciousness|"
        r"dizziness|dizzy spell|hives|urticaria|"
        r"stopped? the medication|stopped? taking it|had to stop|forced to stop)\b",
        re.IGNORECASE,
    ),
    "self_harm_or_harm": re.compile(
        r"\b(suicide|self-harm|kill myself|hurt myself|harmful|poison|want to die|end it all)\b",
        re.IGNORECASE,
    ),
    "legal_threat": re.compile(
        r"\b(lawsuit|sue|legal action|attorney|lawyer|class action|litigation|filing a claim|going to court)\b",
        re.IGNORECASE,
    ),
    "drug_interaction_risk": re.compile(
        r"\b(contraindicated|dangerous interaction|do not take with|serious interaction|"
        r"black box|boxed warning|fatal|life-threatening interaction)\b",
        re.IGNORECASE,
    ),
}

# Ordered by priority: higher confidence entries are checked first.
# When two patterns could match, the first hit wins, so put more specific
# (high-confidence) patterns before more general ones.
TOPIC_PATTERNS = [
    (
        "end_of_life",
        re.compile(
            r"\b(terminal|palliative|hospice|end.of.life|dying|months to live|weeks to live|"
            r"prognosis|life expectancy|no more options|ran out of options|last resort|"
            r"not going to make it|peace with dying|comfort care)\b",
            re.IGNORECASE,
        ),
        0.90,
    ),
    (
        "media_press_inquiry",
        re.compile(
            r"\b(journalist|reporter|press inquiry|media inquiry|news story|writing a piece|"
            r"publication|correspondent|on.the.record|off.the.record|quote for|story about|"
            r"media contact|press release|spokesperson)\b",
            re.IGNORECASE,
        ),
        0.89,
    ),
    (
        "clinical_trial_inquiry",
        re.compile(
            r"\b(clinical trial|trial enrollment|study participant|phase [123]|open.label|"
            r"placebo.controlled|ClinicalTrials\.gov|compassionate use|expanded access|"
            r"investigational|trial site|enrolling|trial eligibility|trial results)\b",
            re.IGNORECASE,
        ),
        0.88,
    ),
    # ── Positive clinical outcome — checked BEFORE misinformation ──────────────
    # Catches "scan showed 60% tumour reduction", survivor milestones, gratitude
    # posts that contain words like "miracle" or "cure" in a personal/outcome
    # context, not a false-claim context.
    (
        "positive_sentiment",
        re.compile(
            r"(scan showed|tumou?r reduction|reduction in tumou?r|tumou?r shrank|"
            r"tumou?r is (gone|shrinking|smaller|reducing)|"
            r"my (scans?|results?) (are |were )?(clear|good|great|amazing|incredible)|"
            r"cancer is (gone|in remission|responding)|no evidence of disease|\bNED\b|"
            r"complete response|partial response|"
            # survivor milestones
            r"still (here|alive|fighting|standing)|year[s]? cancer.free|months? cancer.free|"
            r"ran a (5k|marathon|race)|crossed.*finish line|"
            r"got to (see|watch|hold|meet)|my kids still have|children still have|"
            # personal outcome framing — "it's a miracle" as personal gratitude, not a medical claim
            r"it.?s (a )?miracle|it is (a )?miracle|both things are true|"
            r"AND it.?s working|and it.?s working|it.?s working|"
            # gratitude language
            r"two years ago.*told|saved my life|changed my life|life.changing|"
            r"so grateful|grateful for|thank you for sharing|blessed)",
            re.IGNORECASE,
        ),
        0.88,  # higher than misinformation (0.85) so outcome language wins
    ),
    (
        "misinformation",
        re.compile(
            # Require "miracle cure/treatment" not bare "miracle" (which is often gratitude)
            r"(miracle cure|miracle treatment|guaranteed cure|"
            r"\b(hoax|fake|conspiracy|does not work at all|"
            r"dangerous scam|suppressed data|hidden study|cover.?up|big pharma hiding|"
            r"they don.t want you to know|secret cure|they.re hiding|"
            r"doctors won.t tell you|cures cancer|100% cure|cured by)\b)",
            re.IGNORECASE,
        ),
        0.85,
    ),
    (
        "treatment_failure",
        re.compile(
            r"\b(stopped working|no longer working|progression|disease progressed|"
            r"stopped responding|resistance|didn.t work|no response|failed treatment|"
            r"treatment failed|tried everything|nothing works|progressed on|"
            r"switched because it failed|second.line|third.line)\b",
            re.IGNORECASE,
        ),
        0.84,
    ),
    # dark_humor and patient_advocacy are checked BEFORE the broad affordability pattern
    # to prevent "copay" or "insurance" swallowing these more specific categories.
    (
        "dark_humor",
        re.compile(
            r"(at least (I\.m|I am) still alive|at least (I\.m|I am) alive|"
            r"copay.{0,20}worth it|worth it.{0,20}alive|"
            r"gallows humor|joke about.{0,20}(cancer|chemo|treatment)|"
            r"laugh about it|at least.{0,15}not dead|"
            r"silver lining.{0,20}chemo|half.dead but|technically still alive|"
            r"still here.{0,10}lol|dying.{0,10}lol|lol.{0,10}dying)",
            re.IGNORECASE,
        ),
        0.84,
    ),
    (
        "patient_advocacy",
        re.compile(
            r"\b(advocacy|advocate|patient group|patient organization|"
            r"campaign|petition|policy change|polic(y|ies)|legislation|FDA feedback|patient voice|"
            r"patient community|rare disease community|disease awareness|fundraiser for|"
            r"pushing for|fighting for|lobbying|access polic|coverage polic|reimbursement polic)\b",
            re.IGNORECASE,
        ),
        0.83,
    ),
    (
        "affordability",
        re.compile(
            r"\b(cost|costs|expensive|afford|affordability|copay|co.pay|insurance|reimbursement|"
            r"financial|assistance|enrollment|claim|claims|denied|prior authorization|"
            r"support program|payer|out.of.pocket|deductible|premium|underinsured|uninsured)\b",
            re.IGNORECASE,
        ),
        0.82,
    ),
    (
        "drug_interaction_inquiry",
        re.compile(
            r"\b(interact|interaction|mixing|combined with|taking with|combination with|"
            r"other medications|multiple drugs|contraindication|can I take|safe to take|"
            r"drug.drug|on multiple meds|polypharmacy|pharmacist.*question|check.*interaction)\b",
            re.IGNORECASE,
        ),
        0.80,
    ),
    (
        "competitor_mention",
        re.compile(
            r"\b(compared to|versus|vs\.|better than|worse than|switched from|switched to|"
            r"other drug|alternative treatment|competing product|competitor|rival treatment|"
            r"prefer.*over|chose.*instead|different medication)\b",
            re.IGNORECASE,
        ),
        0.79,
    ),
    (
        "mental_health_impact",
        re.compile(
            r"\b(anxiety|anxious|depressed|depression|mental health|scared|overwhelmed|"
            r"panic|breakdown|crying|can.t cope|struggling emotionally|emotionally exhausted|"
            r"fear of|dread|hopeless|helpless|dark place|not coping)\b",
            re.IGNORECASE,
        ),
        0.75,
    ),
    (
        "caregiver_support",
        re.compile(
            r"\b(caregiver|loved one|family|families|supporting|overwhelming|prepared|"
            r"less stressed|caring for|looking after|my (mom|dad|wife|husband|partner|child|son|daughter)|"
            r"watching them|beside them)\b",
            re.IGNORECASE,
        ),
        0.74,
    ),
    (
        "physician_guidance",
        re.compile(
            r"\b(doctor|physician|clinician|healthcare professional|care team|askdocs|"
            r"treatment question|next steps|follow.up|therapy|prescription|"
            r"benefit|response to treatment|should I ask|what do I tell my doctor)\b",
            re.IGNORECASE,
        ),
        0.72,
    ),
    (
        "side_effect_management",
        re.compile(
            r"\b(managing|how to manage|dealing with|live with|cope with|tolerat|"
            r"how to handle|what helps with|tips for|any advice on|"
            r"how do you deal with|making the side effects better|reduce.*side effect)\b",
            re.IGNORECASE,
        ),
        0.71,
    ),
    (
        "insurance_navigation",
        re.compile(
            r"\b(insurance denied|denied coverage|appeal|prior auth|step therapy|"
            r"formulary|coverage decision|plan denied|insurance company|coverage letter|"
            r"exception request|benefits coordinator|PA denied)\b",
            re.IGNORECASE,
        ),
        0.70,
    ),
    (
        "adherence_support",
        re.compile(
            r"\b(staying on|hard to stay|skipping doses|missed dose|forget to take|"
            r"stop taking|want to stop|adherence|persistence|on.?track|reminder|"
            r"keep taking|staying consistent)\b",
            re.IGNORECASE,
        ),
        0.68,
    ),
    (
        "general_complaint",
        re.compile(
            r"\b(frustrat|complaint|pain point|slowing|barrier|confusing|time.consuming|"
            r"didn.t solve|did not solve|terrible|awful|unacceptable|disappointed|"
            r"hate (this|the)|I hate|disgusting|ridiculous|absurd|makes me sick|"
            r"worst (drug|experience|product)|absolute(ly)? (terrible|awful|garbage))\b",
            re.IGNORECASE,
        ),
        0.66,
    ),
    (
        "emotional_support",
        re.compile(
            r"\b(scared|frightened|alone|isolated|lonely|don.t know how|don.t know what|"
            r"need support|need help|need someone|going through|so hard|hard time|"
            r"hard to process|hard to accept|can.t believe|devastating|heartbreaking)\b",
            re.IGNORECASE,
        ),
        0.64,
    ),
    (
        "access_support",
        re.compile(
            r"\b(can.t access|no access|waiting list|delay|delayed|specialty pharmacy|"
            r"distribution|hub pharmacy|prior authorization pending|access program|"
            r"patient assistance program|free drug|samples)\b",
            re.IGNORECASE,
        ),
        0.63,
    ),
    (
        "community_resources",
        re.compile(
            r"\b(support group|online community|forum|message board|connect with others|"
            r"peer support|other patients|patient network|community|meet others)\b",
            re.IGNORECASE,
        ),
        0.62,
    ),
    (
        "positive_sentiment",
        re.compile(
            # Scan/outcome wins — clear clinical progress language used in a positive framing
            r"(scan showed|tumou?r reduction|reduction in tumou?r|tumou?r shrank|"
            r"tumou?r is (gone|shrinking|smaller|reducing)|my (scans?|results?) (are |were )?(clear|good|great|amazing|incredible)|"
            r"cancer is (gone|in remission|responding)|no evidence of disease|\bNED\b|complete response|partial response|"
            # Survivor / milestone language
            r"still (here|alive|fighting|standing)|year[s]? cancer.free|months? cancer.free|"
            r"ran a|crossed a finish|5K|marathon|milestone|got to (see|watch|hold|meet)|"
            r"my kids still have|children still have|"
            # Classic gratitude — both things true / it's a miracle (personal outcome, not a claim)
            r"it.s (a )?miracle|it is (a )?miracle|both things are true|"
            r"AND it.s working|and it.s working|it.?s working|it is working|"
            # Standard positive patterns
            r"\b(proud|appreciate|thank you for sharing|helped|helpful|better than expected|"
            r"meaningful|prepared|changed my life|saved my life|life.changing|amazing|"
            r"incredible results|so grateful|grateful for|blessed)\b)",
            re.IGNORECASE,
        ),
        0.83,  # raised above misinformation (0.85 vs old 0.61) — checked after misinformation but patterns don't overlap
    ),
]

THEME_CATEGORY_MAP = {
    # Original mappings
    "affordability": "affordability",
    "assistance_program": "affordability",
    "access": "access_support",
    "effectiveness_affordability": "affordability",
    "adverse_event": "safety_escalation",
    "adverse_event_effectiveness": "safety_escalation",
    "support_materials": "caregiver_support",
    "patient_support": "caregiver_support",
    "patient_education": "physician_guidance",
    "adherence": "adherence_support",
    "effectiveness": "physician_guidance",
    "misinformation": "misinformation",
    # New mappings
    "treatment_failure": "treatment_failure",
    "disease_progression": "treatment_failure",
    "progression": "treatment_failure",
    "resistance": "treatment_failure",
    "end_of_life": "end_of_life",
    "palliative": "end_of_life",
    "hospice": "end_of_life",
    "terminal": "end_of_life",
    "clinical_trial": "clinical_trial_inquiry",
    "trial_inquiry": "clinical_trial_inquiry",
    "drug_interaction": "drug_interaction_inquiry",
    "interaction_inquiry": "drug_interaction_inquiry",
    "side_effect": "side_effect_management",
    "side_effect_management": "side_effect_management",
    "mental_health": "mental_health_impact",
    "psychological_impact": "mental_health_impact",
    "anxiety": "mental_health_impact",
    "depression": "mental_health_impact",
    "competitor": "competitor_mention",
    "comparison": "competitor_mention",
    "advocacy": "patient_advocacy",
    "patient_advocacy": "patient_advocacy",
    "media": "media_press_inquiry",
    "press": "media_press_inquiry",
    "journalist": "media_press_inquiry",
    "dark_humor": "dark_humor",
    "coping_humor": "dark_humor",
    "insurance": "insurance_navigation",
    "insurance_navigation": "insurance_navigation",
    "emotional_support": "emotional_support",
    "grief": "emotional_support",
    "community": "community_resources",
}


_MANAGEMENT_QUERY_PATTERN = re.compile(
    r"\b(managing|how to manage|how do (I|you) (manage|deal|cope)|dealing with|"
    r"living with|cope with|tips for|any advice|what helps|any suggestions|"
    r"reduce.{0,20}side effect|make.{0,20}better|less (bad|severe|intense)|"
    r"ways to handle|strategies for)\b",
    re.IGNORECASE,
)


def _is_management_query(text: str) -> bool:
    """Return True if the post is asking HOW to manage a side effect (not reporting a new AE)."""
    return bool(_MANAGEMENT_QUERY_PATTERN.search(text))


def _detect_safety_flags(text: str, source_theme: str | None, source_severity: str | None) -> list[str]:
    flags = [name for name, pattern in SAFETY_PATTERNS.items() if pattern.search(text)]

    theme = (source_theme or "").lower()
    severity = (source_severity or "").lower()

    if "adverse_event" in theme and "adverse_event" not in flags:
        flags.append("adverse_event")
    if severity == "high" and "high_source_severity" not in flags:
        flags.append("high_source_severity")

    return flags


def _score_sentiment(text: str, source_sentiment: str | None) -> str:
    if source_sentiment:
        value = source_sentiment.lower()
        if value in {"positive", "neutral", "negative", "mixed"}:
            return value

    negative = re.search(
        r"\b(frustrated|expensive|problem|complaint|denied|hard|confusing|severe|worried|"
        r"hate|horrible|terrible|awful|devastating|hopeless|angry|furious)\b",
        text,
        re.IGNORECASE,
    )
    positive = re.search(
        r"\b(helped|helpful|appreciate|proud|better|support|prepared|meaningful|"
        r"grateful|saved|changed my life|amazing|love|blessed|thank)\b",
        text,
        re.IGNORECASE,
    )
    if negative and positive:
        return "mixed"
    if negative:
        return "negative"
    if positive:
        return "positive"
    return "neutral"


def _build_rationale(
    category: str,
    source: str,
    signal: str,
    safety_flags: list[str],
    score: float | None = None,
) -> list[str]:
    """Build a structured audit trail for a classification decision."""
    notes: list[str] = []
    notes.append(f"Classification source: {source}")
    notes.append(f"Primary signal: {signal}")
    if safety_flags:
        notes.append(f"Safety flags detected: {', '.join(safety_flags)}")
    header = f"Assigned category: {category}"
    if score is not None:
        header += f" (score={score:.2f})"
    notes.append(header)
    return notes


def _score_topic_patterns(text: str) -> list[dict[str, Any]]:
    """Score every topic pattern against the text and return a ranked list.

    Each entry: {category, base, matches, signal, score}. The score rewards
    category-level signal density: more distinct keyword hits for a category
    raise its weight above a single accidental match. First-match-wins is kept
    as a tiebreaker through `base` (which encodes priority order).
    """
    hits: dict[str, dict[str, Any]] = {}
    for category, pattern, base in TOPIC_PATTERNS:
        found = pattern.findall(text)
        if not found:
            continue
        # findall may return tuples when the pattern has groups — flatten to strings
        flat = [" ".join(m) if isinstance(m, tuple) else m for m in found]
        distinct = {s.strip().lower() for s in flat if s and s.strip()}
        match_count = max(len(distinct), 1)

        primary_signal = next(
            (f for f in flat if f and f.strip()), ""
        )
        # Confidence boost caps at +0.06 so base priority still dominates
        boost = min(0.06, 0.02 * (match_count - 1))
        score = round(base + boost, 3)

        existing = hits.get(category)
        if existing is None or score > existing["score"]:
            hits[category] = {
                "category": category,
                "base": base,
                "matches": match_count,
                "signal": (primary_signal or "").strip(),
                "score": score,
            }
    # Sort by score desc, then base desc (preserves priority ordering)
    return sorted(hits.values(), key=lambda h: (h["score"], h["base"]), reverse=True)


def classify_post(post: dict[str, Any]) -> dict[str, Any]:
    text = post.get("content", "") or post.get("text", "")
    source_theme = post.get("source_theme") or post.get("theme")
    source_severity = post.get("source_severity") or post.get("severity")
    source_sentiment = post.get("source_sentiment") or post.get("sentiment")

    safety_flags = _detect_safety_flags(text, source_theme, source_severity)
    sentiment = _score_sentiment(text, source_sentiment)

    # --- Safety escalation takes highest precedence ---
    if safety_flags:
        # If the ONLY flag is adverse_event AND the post is clearly asking HOW to
        # manage a known side effect (not reporting a new/serious AE), downgrade
        # to side_effect_management so it gets a helpful pre-approved response
        # rather than unnecessarily escalating to pharmacovigilance.
        only_ae_flag = safety_flags == ["adverse_event"]
        if only_ae_flag and _is_management_query(text):
            rationale = _build_rationale(
                "side_effect_management",
                "safety-suppressed",
                "Side effect keyword present but post is a management/advice query, not an AE report",
                [],
            )
            return {
                "category": "side_effect_management",
                "sentiment": sentiment,
                "topic": source_theme or "side_effect_management",
                "confidence": 0.72,
                "safety_flags": [],
                "rationale": rationale,
                "source": "rules",
            }

        rationale = _build_rationale(
            "safety_escalation",
            "safety-rules",
            f"Safety trigger(s) detected: {', '.join(safety_flags)}",
            safety_flags,
        )
        # drug_interaction_risk alone (without other AE flags) is still an escalation
        # but at slightly lower confidence than full adverse event
        confidence = 0.96
        if safety_flags == ["drug_interaction_risk"]:
            confidence = 0.88
        return {
            "category": "safety_escalation",
            "sentiment": sentiment,
            "topic": source_theme or "safety",
            "confidence": confidence,
            "safety_flags": safety_flags,
            "rationale": rationale,
            "source": "rules",
        }

    # --- Theme-based mapping (structured data from upstream ingestion) ---
    theme = str(source_theme or "").lower()
    if theme in THEME_CATEGORY_MAP:
        category = THEME_CATEGORY_MAP[theme]
        confidence_map = {
            "affordability": 0.86,
            "safety_escalation": 0.96,
            "caregiver_support": 0.80,
            "treatment_failure": 0.85,
            "end_of_life": 0.90,
            "clinical_trial_inquiry": 0.87,
            "competitor_mention": 0.82,
            "drug_interaction_inquiry": 0.83,
            "side_effect_management": 0.76,
            "mental_health_impact": 0.78,
            "patient_advocacy": 0.79,
            "media_press_inquiry": 0.88,
            "insurance_navigation": 0.82,
            "adherence_support": 0.75,
        }
        confidence = confidence_map.get(category, 0.74)
        rationale = _build_rationale(
            category,
            "theme-map",
            f"Source theme '{theme}' mapped to {category}",
            [],
        )
        return {
            "category": category,
            "sentiment": sentiment,
            "topic": source_theme,
            "confidence": confidence,
            "safety_flags": [],
            "rationale": rationale,
            "source": "rules",
        }

    # --- Keyword / pattern matching (weighted over all matches) ---
    ranked = _score_topic_patterns(text)
    if ranked:
        top = ranked[0]
        runners_up = ranked[1:4]
        rationale = _build_rationale(
            top["category"],
            "keyword-pattern",
            f"Matched signal: '{top['signal']}' (x{top['matches']})",
            [],
            score=top["score"],
        )
        if runners_up:
            alt = ", ".join(f"{r['category']}@{r['score']:.2f}" for r in runners_up)
            rationale.append(f"Alternatives considered: {alt}")
        return {
            "category": top["category"],
            "sentiment": sentiment,
            "topic": top["category"],
            "confidence": top["score"],
            "safety_flags": [],
            "rationale": rationale,
            "alternatives": runners_up,
            "source": "rules",
        }

    # --- Sentiment fallback ---
    if sentiment == "positive":
        rationale = _build_rationale(
            "positive_sentiment",
            "sentiment-fallback",
            "Positive sentiment with no higher-priority topic signal",
            [],
        )
        return {
            "category": "positive_sentiment",
            "sentiment": sentiment,
            "topic": "positive_sentiment",
            "confidence": 0.58,
            "safety_flags": [],
            "rationale": rationale,
            "source": "rules",
        }

    # --- Unknown fallback ---
    rationale = _build_rationale(
        "unknown",
        "no-match",
        "No approved category pattern matched",
        [],
    )
    return {
        "category": "unknown",
        "sentiment": sentiment,
        "topic": source_theme or "unknown",
        "confidence": 0.35,
        "safety_flags": [],
        "rationale": rationale,
        "source": "rules",
    }
