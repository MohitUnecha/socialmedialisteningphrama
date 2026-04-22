from __future__ import annotations

import re
from typing import Any


def _contains(text: str, pattern: str) -> bool:
    return re.search(pattern, text, re.IGNORECASE) is not None


_MIN_MENTION_CHARS = 2


def _clean_mention(candidate: str) -> str | None:
    """Strip to the @-prefixed handle and return None if nothing usable remains."""
    body = re.sub(r"[^A-Za-z0-9_\-]+", "", candidate.lstrip("@"))
    if len(body) < _MIN_MENTION_CHARS:
        return None
    return f"@{body}"


def _mention_handle(post: dict[str, Any]) -> str | None:
    """Return an @-style mention for the post's author, or None if we can't derive one.

    Preference order: explicit handle field → reddit u/name → author slug.
    Anonymous / company-authored / empty posts return None so no mention is added.
    """
    handle_raw = str(post.get("handle") or "").strip()
    if handle_raw:
        cleaned = _clean_mention(handle_raw)
        if cleaned:
            return cleaned

    author = str(post.get("author") or "").strip()
    if not author:
        return None
    reddit_match = re.match(r"u/([A-Za-z0-9_\-]+)", author, re.IGNORECASE)
    if reddit_match:
        return _clean_mention(reddit_match.group(1))
    # Skip company/brand authors — double-guard so branded accounts never get mentioned.
    if re.search(r"\b(pharma|biotherapeutics|corp|inc|ltd)\b", author, re.IGNORECASE):
        return None
    return _clean_mention(author)


def _focus_line(category: str, text: str) -> str:
    # --- Original categories ---
    if category == "affordability":
        if _contains(text, r"\b(insurance|claim|claims|denied|prior authorization|payer|reimbursement)\b"):
            return "It sounds like insurance, reimbursement, or access steps are part of the concern."
        if _contains(text, r"\b(copay|co-pay|cost|expensive|afford|financial)\b"):
            return "Cost questions can make treatment planning feel more stressful."
        return "Access and affordability questions are important, and support should be easy to find."

    if category == "caregiver_support":
        if _contains(text, r"\b(clear|instructions|materials|prepared|education|support content)\b"):
            return "Clear instructions and practical support can make the start of treatment feel more manageable."
        if _contains(text, r"\b(mom|dad|wife|husband|partner|child|son|daughter)\b"):
            return "Caring for a family member through treatment brings its own challenges alongside theirs."
        return "Supporting someone through treatment can bring a lot of questions, and caregivers deserve practical resources."

    if category == "physician_guidance":
        if _contains(text, r"\b(results?|improvement|benefit|response|working|time|weeks|immediate)\b"):
            return "Treatment experiences and timing can vary from person to person."
        return "Questions about treatment decisions are best handled with a care team that knows the patient."

    if category == "misinformation":
        if _contains(text, r"\b(data|suppressed|hidden|cover.?up|study|research)\b"):
            return "We want to make sure any information shared publicly is accurate and evidence-based."
        return "We want to be careful with medical information shared online."

    if category == "positive_sentiment":
        if _contains(text, r"\b(saved|changed my life|life.changing|cured|ran|walk|able to)\b"):
            return "Stories like this are meaningful to hear and important to acknowledge."
        return "Patient and caregiver experiences are important to hear."

    if category == "general_complaint":
        if _contains(text, r"\b(insurance|denied|access|delay|waiting)\b"):
            return "Access and process barriers can add real stress to an already difficult situation."
        return "We are sorry this has been frustrating."

    if category == "adherence_support":
        if _contains(text, r"\b(side effect|nausea|fatigue|tired|exhausted)\b"):
            return "Side effects can make it harder to stay on track with treatment."
        return "Staying consistent with treatment can be a real challenge, and practical support can help."

    if category == "insurance_navigation":
        if _contains(text, r"\b(denied|appeal|prior auth|step therapy|formulary)\b"):
            return "Coverage denials and appeals can be exhausting to navigate on top of managing a condition."
        return "Insurance and coverage barriers can add significant stress to an already difficult journey."

    if category == "access_support":
        return "Delays in accessing treatment can have a real impact on care, and support should be straightforward to find."

    if category == "emotional_support":
        if _contains(text, r"\b(scared|frightened|alone|isolated|don.t know)\b"):
            return "Facing uncertainty in treatment is genuinely hard, and you are not alone in feeling that way."
        return "The emotional weight of a treatment journey is real and deserves acknowledgement."

    if category == "community_resources":
        return "Connecting with others who understand the experience can make a meaningful difference."

    # --- New categories ---
    if category == "treatment_failure":
        if _contains(text, r"\b(progression|progressed|stopped responding|resistance)\b"):
            return "Hearing that a treatment is no longer controlling the disease is one of the hardest moments in a patient journey."
        if _contains(text, r"\b(switched|second.line|third.line|next line)\b"):
            return "Moving to a different treatment after one stops working is a significant transition."
        return "When a treatment stops working, it can feel like starting over — and that is genuinely difficult."

    if category == "end_of_life":
        if _contains(text, r"\b(hospice|palliative|comfort care)\b"):
            return "The shift to palliative or comfort-focused care is one of the most personal decisions a patient and family can face."
        if _contains(text, r"\b(prognosis|months to live|life expectancy|not going to make it)\b"):
            return "Facing a prognosis with limited options is a profound experience that no standard response can adequately address."
        return "This post touches on deeply personal end-of-life circumstances that require thoughtful, individual attention."

    if category == "clinical_trial_inquiry":
        if _contains(text, r"\b(eligib|enroll|qualify|can I join|how do I apply)\b"):
            return "Trial eligibility and enrollment questions are best answered by a healthcare professional familiar with the patient's current status."
        if _contains(text, r"\b(results?|data|outcome|phase [123])\b"):
            return "Questions about trial outcomes and study data are best addressed through published results or a healthcare professional."
        return "Clinical trial questions are important and deserve an accurate, professionally reviewed answer."

    if category == "competitor_mention":
        if _contains(text, r"\b(better than|worse than|prefer.*over|chose.*instead)\b"):
            return "Treatment comparisons involve clinical nuances that require careful, reviewed responses."
        if _contains(text, r"\b(switched from|switched to|different medication)\b"):
            return "The reasons behind treatment switches are personal and clinically complex."
        return "Posts that compare treatments require a carefully reviewed response to avoid promotional or misleading claims."

    if category == "dark_humor":
        if _contains(text, r"\b(copay|cost|expensive|worth it)\b"):
            return "The frustration behind the humour here — around cost and access — is real and worth acknowledging."
        if _contains(text, r"\b(still alive|not dead|technically|at least)\b"):
            return "Coping through humour can be a genuine expression of resilience, and the underlying experience still deserves support."
        return "The humour here reflects a real and complex experience that deserves a warm, carefully considered response."

    if category == "side_effect_management":
        if _contains(text, r"\b(nausea|vomit|sick|stomach)\b"):
            return "GI side effects are among the most commonly reported challenges with treatment and can affect quality of life significantly."
        if _contains(text, r"\b(fatigue|tired|exhausted|energy)\b"):
            return "Treatment-related fatigue is one of the most impactful side effects on daily functioning."
        if _contains(text, r"\b(hair|hair loss|alopecia)\b"):
            return "Hair loss can have a real emotional and psychological impact alongside the physical experience."
        return "Managing ongoing side effects often requires both clinical guidance and practical day-to-day strategies."

    if category == "drug_interaction_inquiry":
        if _contains(text, r"\b(pharmacist|pharmacy|dispens)\b"):
            return "A pharmacist is one of the best resources for a complete medication interaction review."
        if _contains(text, r"\b(multiple|several|list of|other meds|other medications)\b"):
            return "When a patient is on multiple medications, a full interaction review by a healthcare professional is essential."
        return "Drug interaction questions are safety-sensitive and require professional review of the patient's full medication list."

    if category == "mental_health_impact":
        if _contains(text, r"\b(anxiety|anxious|worried|fear)\b"):
            return "Anxiety during a treatment journey is very common and is a legitimate health concern in its own right."
        if _contains(text, r"\b(depressed|depression|hopeless|dark place)\b"):
            return "The emotional toll of a serious diagnosis can be as significant as the physical one."
        if _contains(text, r"\b(alone|isolated|lonely|no one understands)\b"):
            return "Feeling isolated during treatment is a common experience, and connection can make a real difference."
        return "Mental health is an integral part of the treatment journey and deserves the same care as physical wellbeing."

    if category == "patient_advocacy":
        if _contains(text, r"\b(legislation|policy|FDA|regulatory|access policy)\b"):
            return "Policy and access advocacy reflects the real-world impact that regulatory decisions have on patients."
        if _contains(text, r"\b(awareness|campaign|fundraiser|event)\b"):
            return "Patient awareness campaigns and community events are an important part of the disease advocacy landscape."
        return "Patient advocacy work amplifies voices that matter in shaping how treatments reach the people who need them."

    if category == "media_press_inquiry":
        return "Media enquiries require routing to the corporate communications team before any response is given."

    if category == "safety_escalation":
        return "This post includes a signal that may indicate an adverse event or safety concern requiring urgent review."

    return "We appreciate you sharing this."


def compose_matched_response(
    post: dict[str, Any], category: str, matched_response: dict[str, Any] | None
) -> dict[str, Any] | None:
    if not matched_response:
        return None

    base = str(matched_response.get("response") or "").strip()
    text = str(post.get("content") or post.get("text") or "")
    mention = _mention_handle(post)
    opening = "Thank you for taking the time to post about this."
    if mention:
        opening = f"Hi {mention} — thank you for taking the time to post about this."
    focus = _focus_line(category, text)
    response = " ".join(part for part in [opening, focus, base] if part)

    note = f"Added a warm acknowledgement and category-specific context for {category}."
    if mention:
        note = f"Opened with {mention} mention, then added category-specific context for {category}."

    return {
        "response": response,
        "base_template": base,
        "mention": mention,
        "personalization_note": note,
    }
