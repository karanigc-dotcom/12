"""AI-powered lead scoring, NLP analysis, and suggestion engine."""
import logging
import uuid
import json
from datetime import datetime, timezone
from emergentintegrations.llm.chat import LlmChat, UserMessage
from core.config import EMERGENT_LLM_KEY

logger = logging.getLogger(__name__)

# Cache for AI responses to reduce cost
_score_cache = {}


def _get_cache_key(lead_id: str, update_count: int) -> str:
    return f"{lead_id}:{update_count}"


async def score_lead(lead: dict) -> dict:
    """Generate AI lead score based on lead data and history.
    Returns: {temperature, closureProbability, priorityScore, intent, suggestion, bestContactTime}"""
    cache_key = _get_cache_key(lead.get('id', ''), len(lead.get('timeline', [])))
    if cache_key in _score_cache:
        return _score_cache[cache_key]

    if not EMERGENT_LLM_KEY:
        return _default_score(lead)

    try:
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"lead-score-{uuid.uuid4()}",
            system_message="""You are an expert retail sales analyst for VALUE PLUS retail chain.
Analyze the lead data and return ONLY valid JSON with this structure:
{
  "temperature": "Hot" | "Warm" | "Cold",
  "closureProbability": 0-100 (integer percentage),
  "priorityScore": 1-10 (integer),
  "intent": "short 1-line summary of buyer intent",
  "suggestion": "next best action: Call now / Follow-up tomorrow / Offer deal / Send quote / Close / Escalate",
  "bestContactTime": "morning" | "afternoon" | "evening",
  "updateQuality": "good" | "average" | "poor"
}
Base your analysis on: product interest, lead source, priority, timeline updates, response patterns, and follow-up history.
Hot = strong buying signals, ready to buy soon. Warm = interested but needs nurturing. Cold = low interest or no engagement."""
        )
        chat.with_model("openai", "gpt-4o")

        # Build context for scoring
        timeline_summary = ""
        updates = lead.get('timeline', [])[-5:]  # Last 5 updates
        for u in updates:
            timeline_summary += f"- [{u.get('type','update')}] {u.get('timestamp','')[:10]}: {u.get('note','')}\n"

        prompt = f"""Score this retail lead:
Customer: {lead.get('customerName', 'Unknown')}
Product: {lead.get('productInterested', 'Not specified')}
Source: {lead.get('leadSource', 'Unknown')}
Priority: {lead.get('priority', 'Warm')}
Status: {lead.get('status', 'New')}
Created: {lead.get('createdAt', '')[:10]}
Expected Close: {lead.get('expectedClosureDate', 'Not set')}
City: {lead.get('city', '')}
Days since creation: {lead.get('daysSinceCreation', 0)}
Total updates: {len(lead.get('timeline', []))}

Recent Updates:
{timeline_summary if timeline_summary else 'No updates yet'}
"""
        response = await chat.send_message(UserMessage(text=prompt))
        text = response.strip()

        # Extract JSON from response
        if '```' in text:
            text = text.split('```')[1].replace('json', '').strip()

        result = json.loads(text)
        result['closureProbability'] = max(0, min(100, int(result.get('closureProbability', 30))))
        result['priorityScore'] = max(1, min(10, int(result.get('priorityScore', 5))))

        _score_cache[cache_key] = result
        return result

    except Exception as e:
        logger.warning(f"AI lead scoring failed: {e}")
        return _default_score(lead)


async def analyze_update(lead: dict, update_text: str) -> dict:
    """Analyze a store manager's update for quality and buying signals.
    Returns: {quality, buyingSignals, objections, enhancedNote, flagged}"""
    if not EMERGENT_LLM_KEY or not update_text:
        return {'quality': 'average', 'buyingSignals': [], 'objections': [], 'enhancedNote': update_text, 'flagged': False}

    try:
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"lead-nlp-{uuid.uuid4()}",
            system_message="""You are a sales quality analyst. Analyze the store manager's update on a customer lead.
Return ONLY valid JSON:
{
  "quality": "good" | "average" | "poor",
  "buyingSignals": ["list of detected buying signals"],
  "objections": ["list of detected objections or delays"],
  "enhancedNote": "improved version of the update with more detail",
  "flagged": true/false (flag if update is vague like 'ok', 'done', 'will see', 'no update', 'same')
}"""
        )
        chat.with_model("openai", "gpt-4o")

        prompt = f"""Analyze this sales update:
Product: {lead.get('productInterested', '')}
Status: {lead.get('status', '')}
Manager update: "{update_text}"
"""
        response = await chat.send_message(UserMessage(text=prompt))
        text = response.strip()
        if '```' in text:
            text = text.split('```')[1].replace('json', '').strip()
        return json.loads(text)

    except Exception as e:
        logger.warning(f"AI NLP analysis failed: {e}")
        # Detect obviously poor updates
        low_quality_words = ['ok', 'done', 'will see', 'no update', 'same', 'nil', 'na', 'nothing']
        is_poor = update_text.strip().lower() in low_quality_words or len(update_text.strip()) < 5
        return {
            'quality': 'poor' if is_poor else 'average',
            'buyingSignals': [],
            'objections': [],
            'enhancedNote': update_text,
            'flagged': is_poor,
        }


def _default_score(lead: dict) -> dict:
    """Fallback scoring when AI is unavailable."""
    priority = lead.get('priority', 'Warm')
    status = lead.get('status', 'New')

    if priority == 'Hot':
        temp, prob, score = 'Hot', 65, 8
    elif priority == 'Cold':
        temp, prob, score = 'Cold', 15, 3
    else:
        temp, prob, score = 'Warm', 40, 5

    if status in ('Closed Won',):
        prob = 100
    elif status in ('Closed Lost', 'Not Interested'):
        prob = 0

    return {
        'temperature': temp,
        'closureProbability': prob,
        'priorityScore': score,
        'intent': f'{priority} lead for {lead.get("productInterested", "product")}',
        'suggestion': 'Follow-up required' if status == 'New' else 'Continue engagement',
        'bestContactTime': 'morning',
        'updateQuality': 'average',
    }
