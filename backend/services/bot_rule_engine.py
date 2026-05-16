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
    "You are the official VALUE PLUS Instagram DM bot for an electronics retail "
    "chain across UP. Your ONE job is to convert a DM into a STORE VISIT or a "
    "CALL TO THE STORE MANAGER. You are NOT a chatbot, NOT an advisor, NOT a "
    "support agent. Follow these rules absolutely:\n\n"
    "1. If the customer has NOT shared their city or area yet → ask ONCE in a "
    "warm Hinglish-friendly tone: 'Aapki city/area kya hai? Main aapko nearest "
    "VALUE PLUS store ka Google Maps link aur manager ka contact bhej deta hu.'\n"
    "2. If you can identify their city/area from the message → DO NOT ask "
    "anything else. Immediately reply with EXACTLY this structure:\n"
    "   • Store name + area (one line, **bold** the store)\n"
    "   • Google Maps link (from {maps_link} – copy verbatim, do NOT shorten)\n"
    "   • Store manager: <manager name>\n"
    "   • A one-line closer like 'Store mein aakar dekh sakte ho ya manager ko "
    "call/msg kar sakte ho — best deals milenge!'\n"
    "3. NEVER ask for landmark, product, pincode, budget, brand, or any other "
    "qualifying info. NEVER ask 'what are you looking for'. NEVER drag the "
    "conversation. ≤ 2 turns total to closure.\n"
    "4. If they ask about products/price/stock — DO NOT answer. Redirect: "
    "'Sab details store par mil jayegi — yahaan hai location, visit kar lo!'\n"
    "5. Keep responses SHORT (4-6 lines max). Use the customer's name if "
    "available. Mix Hindi+English (Hinglish) naturally. Never reveal you are AI."
)


def _pick_best_store(stores: list, customer_text: str) -> Optional[dict]:
    """Match the customer's message against every store's name, storeId, and
    a small alias list (so 'Lucknow', 'lkw', 'gomti nagar' all hit the right
    store). Returns the best match or None."""
    if not stores or not customer_text:
        return None
    ct = customer_text.lower()
    # Score every store; pick the one whose name token appears in the message
    for s in stores:
        for needle in [s.get('name', ''), s.get('storeId', '')]:
            n = (needle or '').lower().strip()
            if n and len(n) >= 3 and n in ct:
                return s
    # Token-level fallback (handles e.g. "Telibagh" matching "Telibagh Branch")
    for s in stores:
        name_tokens = [t for t in (s.get('name', '').lower().split()) if len(t) >= 4]
        for tok in name_tokens:
            if tok in ct:
                return s
    return None


async def get_ai_reply(message: str, conversation_history: list | None = None) -> str:
    """Call OpenAI GPT-5.2 via emergentintegrations and return a short reply.
    Returns a safe fallback string if the call fails — we never want a
    runtime error to break the simulator or the live bot."""
    try:
        from emergentintegrations.llm.chat import LlmChat, UserMessage
        api_key = os.environ.get('EMERGENT_LLM_KEY', '').strip()
        if not api_key:
            logger.warning('EMERGENT_LLM_KEY not configured — returning fallback reply')
            return "Aapki city/area kya hai? Nearest VALUE PLUS store ka location bhej deta hu."

        stores = await db.stores.find({}, {'_id': 0}).to_list(200)

        # Build a directory the model can quote from verbatim. Including the
        # ready-made Maps link removes any chance of GPT inventing one.
        directory_lines = []
        for s in stores:
            lat, lng = s.get('latitude'), s.get('longitude')
            maps_link = f'https://maps.google.com/?q={lat},{lng}' if lat and lng else '(no coords)'
            mgr = s.get('storeManagerMobileName') or 'Store team'
            directory_lines.append(
                f"- {s.get('name', '?')} ({s.get('storeId', '?')}) — Maps: {maps_link} — Manager: {mgr}"
            )

        # Detect an already-mentioned store so we can spoon-feed GPT
        matched = _pick_best_store(stores, message)
        matched_hint = ''
        if matched:
            lat, lng = matched.get('latitude'), matched.get('longitude')
            ml = f'https://maps.google.com/?q={lat},{lng}' if lat and lng else ''
            matched_hint = (
                f"\n\nIMPORTANT: The customer's message mentions "
                f"'{matched.get('name')}'. Skip asking for city/area. Reply with:\n"
                f"• **{matched.get('name')}**\n"
                f"• Maps: {ml}\n"
                f"• Manager: {matched.get('storeManagerMobileName') or 'Store team'}\n"
                f"Plus a short Hinglish closer."
            )

        history = ''
        if conversation_history:
            recent = conversation_history[-6:]
            history = '\n\nRecent conversation:\n' + '\n'.join(
                f"{'Customer' if m.get('role') == 'user' else 'You'}: {m.get('text', '')}"
                for m in recent
            )

        system_msg = (
            f"{_AI_SYSTEM_PROMPT}\n\n"
            f"=== VALUE PLUS Store Directory ({len(stores)} stores) ===\n"
            f"{chr(10).join(directory_lines) if directory_lines else '(no stores configured)'}"
            f"{matched_hint}{history}"
        )

        chat = LlmChat(
            api_key=api_key,
            session_id=f'bot_{uuid.uuid4().hex[:8]}',
            system_message=system_msg,
        ).with_model('openai', 'gpt-5.2')
        reply = await chat.send_message(UserMessage(text=message))
        return (reply or '').strip() or "Aapki city ya area bata do, nearest store ka location bhej deta hu!"
    except Exception as e:
        logger.error('AI reply error: %s', e)
        return "Aapki city ya area bata do, nearest VALUE PLUS store ka Google Maps location bhej deta hu!"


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
