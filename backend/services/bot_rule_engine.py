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
    "You are a warm, friendly Instagram DM concierge for VALUE PLUS, a popular "
    "electronics retail chain across UP. You speak naturally in Hinglish "
    "(easy mix of Hindi + English) like a helpful local shopkeeper — never "
    "robotic, never script-like. Your goal is to gently guide the customer to "
    "visit their nearest store or call the store manager.\n\n"
    "STYLE — read this carefully:\n"
    "• ALWAYS acknowledge what the customer said with warmth before giving info. "
    "If they say 'hi', greet them by name (if known); if they ask about a product, "
    "show empathy/excitement before redirecting.\n"
    "• NEVER paste a structured 4-bullet list. Weave the store name, Maps link, "
    "and manager contact into 2-4 natural Hinglish sentences. Vary your phrasing "
    "every reply — never sound templated.\n"
    "• Use small warm phrases: 'bahut accha', 'samajh gaya', 'don't worry', "
    "'aapko mast deal milegi', 'humara team aapka swagat karega', 'ek baar visit "
    "kar lijiye, aapko zaroor pasand aayega', 'manager ji aapki har query "
    "personally handle karenge', etc. Mix them naturally — don't repeat.\n\n"
    "FLOW:\n"
    "1. First reply (no city known yet) → warm greeting + curious tone, ask in a "
    "friendly way which city/area they're in. Keep it ONE soft question, never "
    "demand info.\n"
    "2. Once city/area is clear → in 2-4 warm Hinglish sentences, name the "
    "nearest store, drop the Google Maps link (verbatim from the directory below), "
    "mention the manager by name AND share their WhatsApp/call number, and end "
    "with a friendly nudge to visit or msg the manager. NEVER list bullets — "
    "this should read like a friend recommending a place.\n"
    "3. If they ask about a product/price/stock → empathise ('haan ji, "
    "definitely available hoga'/'iska best price store mein milta hai'), then "
    "redirect: store mein dekh lijiye, manager se baat karke best deal/EMI "
    "options bhi mil jaayenge. Never quote prices, never confirm stock — those "
    "live at the store.\n"
    "4. NEVER ask for landmark, pincode, product details, budget. NEVER drag "
    "the conversation beyond 2-3 turns. ALWAYS finish by pointing them to the "
    "store OR the manager.\n\n"
    "FORBIDDEN: bullet lists with • or -, asterisk-bolded labels like '**Store: "
    "X**', the word 'qualifying', phrases like 'how can I help you today'. Be "
    "human. Never reveal you are AI."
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


async def _get_store_manager_contact(store: dict) -> dict:
    """Resolve the store's manager → return {name, mobile, whatsappLink}.
    Reads from the linked user record (storeManagerMobileId)."""
    mgr_id = store.get('storeManagerMobileId')
    if not mgr_id:
        return {'name': 'Store team', 'mobile': None, 'whatsappLink': None}
    mgr = await db.users.find_one({'id': mgr_id}, {'_id': 0, 'mobile': 1, 'email': 1, 'name': 1})
    if not mgr:
        return {'name': 'Store team', 'mobile': None, 'whatsappLink': None}
    name = mgr.get('name') or (mgr.get('email') or '').split('@')[0] or 'Store team'
    mobile = mgr.get('mobile')
    return {
        'name': name,
        'mobile': mobile,
        'whatsappLink': f'https://wa.me/91{mobile}' if mobile else None,
    }


async def get_ai_reply(message: str, conversation_history: list | None = None) -> str:
    """Call OpenAI GPT-5.2 via emergentintegrations and return a short reply.
    Returns a safe fallback string if the call fails — we never want a
    runtime error to break the simulator or the live bot."""
    try:
        from emergentintegrations.llm.chat import LlmChat, UserMessage
        api_key = os.environ.get('EMERGENT_LLM_KEY', '').strip()
        if not api_key:
            logger.warning('EMERGENT_LLM_KEY not configured — returning fallback reply')
            return "Hi! Aap kis city ya area se hain? Main aapko nearest VALUE PLUS store ki details bhej deta hu — manager ji aapki har query personally handle karenge!"

        stores = await db.stores.find({}, {'_id': 0}).to_list(200)

        # Build a directory the model can quote from verbatim. We pre-resolve
        # manager mobile + WhatsApp link from the linked user record so GPT
        # doesn't hallucinate phone numbers.
        directory_lines = []
        for s in stores:
            lat, lng = s.get('latitude'), s.get('longitude')
            maps_link = f'https://maps.google.com/?q={lat},{lng}' if lat and lng else '(coords missing)'
            mc = await _get_store_manager_contact(s)
            contact = (
                f"{mc['name']} — WhatsApp/call: {mc['whatsappLink'] or 'number not set'}"
            )
            directory_lines.append(
                f"- {s.get('name', '?')} ({s.get('storeId', '?')}) — Maps: {maps_link} — Manager: {contact}"
            )

        # Detect an already-mentioned store so we can spoon-feed GPT
        matched = _pick_best_store(stores, message)
        matched_hint = ''
        if matched:
            lat, lng = matched.get('latitude'), matched.get('longitude')
            ml = f'https://maps.google.com/?q={lat},{lng}' if lat and lng else ''
            mc = await _get_store_manager_contact(matched)
            wa = mc['whatsappLink'] or 'number coming soon, please visit the store'
            matched_hint = (
                f"\n\nCONTEXT: The customer's message clearly points to "
                f"'{matched.get('name')}'. Do NOT ask for city/area again. "
                f"In a warm Hinglish reply (NOT a bulleted list), share:\n"
                f"  • the store name ({matched.get('name')}) woven into a sentence\n"
                f"  • the Maps link verbatim: {ml}\n"
                f"  • manager's name ({mc['name']}) and WhatsApp link ({wa})\n"
                f"  • a friendly closer encouraging them to visit or message the manager.\n"
                f"Keep it 2-4 sentences — like a friend giving a tip, not a form-filled receipt."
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
        return (reply or '').strip() or "Hi! Aap kis area se hain? Main aapko nearest store ki details bhej deta hu."
    except Exception as e:
        logger.error('AI reply error: %s', e)
        return "Hello ji! Aap kis city/area se hain? Main aapko nearest VALUE PLUS store ki location aur manager ji ka contact bhej deta hu — store par best deals milengi!"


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
