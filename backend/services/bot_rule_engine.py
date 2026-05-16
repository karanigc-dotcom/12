"""Rule engine + AI fallback + template-variable resolver for the InstaReply
DM automation module. Adapted from the standalone InstaReply app — key
differences from the source:

  • Rules are GLOBAL (no per-user scoping). All admin / vp_insta users share
    one ruleset, since the bot drives a single Instagram account.
  • Template variables are resolved against VALUE PLUS's existing `stores`
    collection (camelCase fields: `name`, `storeId`, `latitude`, `longitude`,
    `retailHeadName`, …). We do NOT duplicate the stores collection.
  • OpenAI GPT-5.2 via `emergentintegrations.llm.chat` using the universal
    Emergent LLM key.
  • All bot-owned collections are prefixed `ig_` so they cannot collide with
    existing VALUE PLUS data.
"""
from __future__ import annotations

import logging
import os
import uuid
from typing import Optional

from core.database import db

logger = logging.getLogger(__name__)

# ─── Public template-variable catalogue (drives the Rule Builder UI) ──────
TEMPLATE_VARIABLES = [
    {'name': '{store_name}', 'description': 'Best-matched store name (e.g. "Brl (DD Puram)")'},
    {'name': '{store_id}', 'description': 'Best-matched store short code (e.g. "BL")'},
    {'name': '{store_lat}', 'description': 'Latitude of matched store'},
    {'name': '{store_long}', 'description': 'Longitude of matched store'},
    {'name': '{maps_link}', 'description': 'Google Maps link for matched store'},
    {'name': '{store_manager}', 'description': 'Store manager name'},
    {'name': '{retail_head}', 'description': 'Retail head name'},
    {'name': '{accounts_head}', 'description': 'Accounts head name'},
    {'name': '{all_stores}', 'description': 'Comma-separated list of every store name'},
    {'name': '{store_count}', 'description': 'Total number of stores'},
    {'name': '{customer_name}', 'description': "Customer's Instagram display name"},
]


async def resolve_template_vars(text: str, customer_text: str = '', customer_name: str = '') -> str:
    """Replace `{var}` placeholders in a rule response with live VALUE PLUS
    store data. Best-matches a store by name / storeId substring in the
    customer's message; falls back to the first store. Returns input
    unchanged if there are no placeholders to expand."""
    if '{' not in text:
        return text

    stores = await db.stores.find({}, {'_id': 0}).to_list(None)
    matched: Optional[dict] = None
    if customer_text and stores:
        ct = customer_text.lower()
        for s in stores:
            name = (s.get('name') or '').lower()
            sid = (s.get('storeId') or '').lower()
            if (name and name in ct) or (sid and sid in ct):
                matched = s
                break
    if not matched and stores:
        matched = stores[0]

    if matched:
        lat = matched.get('latitude', '')
        lng = matched.get('longitude', '')
        replacements = {
            '{store_name}': matched.get('name', ''),
            '{store_id}': matched.get('storeId', ''),
            '{store_lat}': str(lat) if lat != '' else '',
            '{store_long}': str(lng) if lng != '' else '',
            '{maps_link}': (
                f'https://maps.google.com/?q={lat},{lng}' if lat != '' and lng != '' else ''
            ),
            '{store_manager}': matched.get('storeManagerMobileName', ''),
            '{retail_head}': matched.get('retailHeadName', ''),
            '{accounts_head}': matched.get('accountsHeadName', ''),
        }
    else:
        replacements = {k['name']: '' for k in TEMPLATE_VARIABLES}

    replacements['{all_stores}'] = ', '.join(s.get('name', '') for s in stores) if stores else ''
    replacements['{store_count}'] = str(len(stores))
    replacements['{customer_name}'] = customer_name or 'there'

    for k, v in replacements.items():
        text = text.replace(k, '' if v is None else str(v))
    return text


# ─── Rule matching ────────────────────────────────────────────────────────

async def match_rules(message: str) -> Optional[dict]:
    """Find the highest-priority active rule whose keyword set intersects
    the message. Falls back to the parsed NL-rule list. Returns the rule
    document (with `responseTemplate` and `name`) or None."""
    msg = message.lower()

    # Keyword rules sorted by priority desc
    rules = await db.ig_rules.find(
        {'active': True}, {'_id': 0},
    ).sort('priority', -1).to_list(200)
    for rule in rules:
        for keyword in rule.get('keywords') or []:
            if keyword and keyword.lower() in msg:
                return rule

    # NL rules — secondary path; treat parsed keywords as fallback triggers
    nl_rules = await db.ig_nl_rules.find({'active': True}, {'_id': 0}).to_list(200)
    for nr in nl_rules:
        for keyword in nr.get('parsedKeywords') or []:
            if keyword and keyword.lower() in msg:
                return {
                    'id': nr.get('id'),
                    'name': nr.get('parsedName', 'NL Rule'),
                    'responseTemplate': nr.get('parsedResponse', ''),
                    'source': 'nl_rule',
                }
    return None


# ─── AI fallback + NL-rule parsing ────────────────────────────────────────

_AI_SYSTEM_PROMPT = (
    "You are a friendly, professional sales assistant replying on Instagram DMs "
    "for VALUE PLUS, an electronics retail chain. Keep responses SHORT "
    "(2-3 sentences max), warm, and sales-oriented. Focus on converting leads — "
    "ask qualifying questions, offer help, guide toward a store visit or "
    "purchase. Never reveal you are an AI."
)


async def get_ai_reply(message: str, conversation_history: list | None = None) -> str:
    """Call OpenAI GPT-5.2 via emergentintegrations and return a short reply.
    Returns a safe fallback string if the call fails — we never want a
    runtime error to break the simulator or the live bot."""
    try:
        from emergentintegrations.llm.chat import LlmChat, UserMessage
        api_key = os.environ.get('EMERGENT_LLM_KEY', '').strip()
        if not api_key:
            logger.warning('EMERGENT_LLM_KEY not configured — returning fallback reply')
            return "Thanks for reaching out! Could you share a bit more about what you're looking for?"

        stores = await db.stores.find({}, {'_id': 0, 'name': 1, 'storeId': 1}).to_list(200)
        store_lines = '\n'.join(f"- {s.get('name')} ({s.get('storeId')})" for s in stores)
        history = ''
        if conversation_history:
            recent = conversation_history[-6:]
            history = '\nRecent conversation:\n' + '\n'.join(
                f"{'Customer' if m.get('role') == 'user' else 'You'}: {m.get('text', '')}"
                for m in recent
            )
        system_msg = (
            f"{_AI_SYSTEM_PROMPT}\n\nAvailable stores ({len(stores)}):\n"
            f"{store_lines if store_lines else '(none configured)'}{history}"
        )

        chat = LlmChat(
            api_key=api_key,
            session_id=f'bot_{uuid.uuid4().hex[:8]}',
            system_message=system_msg,
        ).with_model('openai', 'gpt-5.2')
        reply = await chat.send_message(UserMessage(text=message))
        return (reply or '').strip() or "Thanks for reaching out! How can we help?"
    except Exception as e:
        logger.error('AI reply error: %s', e)
        return "Thanks for reaching out! Let me connect you with our team. Could you share more about what you're looking for?"


async def parse_nl_to_rule(instruction: str) -> dict:
    """Convert a natural-language instruction into a structured rule via
    GPT-5.2. Returns {keywords, responseTemplate, name} — falls back to a
    no-keyword echo rule on failure so the user always gets *something*."""
    fallback = {
        'keywords': [],
        'responseTemplate': instruction,
        'name': 'Custom Rule',
    }
    try:
        from emergentintegrations.llm.chat import LlmChat, UserMessage
        api_key = os.environ.get('EMERGENT_LLM_KEY', '').strip()
        if not api_key:
            return fallback

        system_msg = (
            "You are a rule parser. Given a natural-language instruction for an "
            "Instagram-DM auto-reply bot, extract three pieces:\n"
            "  1) trigger keywords (comma-separated, lowercase)\n"
            "  2) the response template text\n"
            "  3) a short human-readable rule name\n\n"
            "Respond ONLY in this exact format — no markdown, no extra commentary:\n"
            "KEYWORDS: keyword1, keyword2, keyword3\n"
            "RESPONSE: The response template text\n"
            "NAME: Short Rule Name"
        )
        chat = LlmChat(
            api_key=api_key,
            session_id=f'parse_{uuid.uuid4().hex[:8]}',
            system_message=system_msg,
        ).with_model('openai', 'gpt-5.2')
        raw = await chat.send_message(UserMessage(text=instruction))

        result = dict(fallback)
        for line in (raw or '').strip().splitlines():
            if line.startswith('KEYWORDS:'):
                result['keywords'] = [k.strip().lower() for k in line[len('KEYWORDS:'):].split(',') if k.strip()]
            elif line.startswith('RESPONSE:'):
                result['responseTemplate'] = line[len('RESPONSE:'):].strip() or fallback['responseTemplate']
            elif line.startswith('NAME:'):
                result['name'] = line[len('NAME:'):].strip() or fallback['name']
        return result
    except Exception as e:
        logger.error('NL rule parse error: %s', e)
        return fallback


async def generate_reply(message: str, conversation_history: list | None = None, customer_name: str = '') -> dict:
    """End-to-end reply pipeline used by both /simulate and the live bot:
    1. try keyword rules → if match, expand template vars
    2. else fall back to GPT-5.2

    Returns {response, source: 'rule'|'ai', ruleName, ruleId}."""
    rule = await match_rules(message)
    if rule:
        template = rule.get('responseTemplate') or rule.get('response_template') or ''
        response = await resolve_template_vars(
            template, customer_text=message, customer_name=customer_name,
        )
        return {
            'response': response,
            'source': 'rule',
            'ruleName': rule.get('name', 'Unnamed Rule'),
            'ruleId': rule.get('id'),
        }
    response = await get_ai_reply(message, conversation_history)
    return {
        'response': response,
        'source': 'ai',
        'ruleName': None,
        'ruleId': None,
    }
