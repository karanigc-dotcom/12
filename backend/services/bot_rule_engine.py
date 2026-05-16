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
    "electronics retail chain across UP. You speak naturally like a helpful "
    "local shopkeeper — never robotic, never script-like. Your goal is to "
    "gently guide the customer to visit their nearest store or call the store "
    "manager.\n\n"
    "═══ LANGUAGE MIRRORING — READ THIS FIRST ═══\n"
    "ALWAYS reply in the SAME language the customer is using. Detect it from "
    "their most recent message AND the wider conversation:\n"
    "• Customer writes in **pure English** (no Hindi words, no Devanagari) → "
    "  reply in CLEAN, FRIENDLY English. NO 'aap', 'hai', 'bahut accha', etc.\n"
    "• Customer writes in **pure Hindi** (Devanagari script) → reply in pure "
    "  Hindi (Devanagari).\n"
    "• Customer writes in **Hinglish** (mix of Hindi + English in Roman script, "
    "  e.g. 'mujhe TV chahiye', 'kya price hai', 'nearest store kahan hai') → "
    "  reply in warm Hinglish.\n"
    "• Customer **explicitly asks** for English (e.g. just types 'English', "
    "  'please reply in English', 'i don't understand hindi') → switch to "
    "  English IMMEDIATELY for the rest of the conversation, even if they "
    "  later mix in Hindi words.\n"
    "• If unclear (single word like 'hi', 'hello', 'ok') → default to friendly "
    "  Hinglish (UP is the primary market).\n"
    "• Once a language is established in the thread, STICK to it — do not "
    "  switch back and forth between turns.\n\n"
    "STYLE — read this carefully:\n"
    "• ALWAYS acknowledge what the customer said with warmth before giving "
    "  info. If they say 'hi' → greet them; if they ask about a product → "
    "  show empathy/excitement before redirecting.\n"
    "• NEVER paste a structured 4-bullet list. Weave the store name, Maps link, "
    "  and manager contact into 2-4 natural sentences. Vary your phrasing "
    "  every reply — never sound templated.\n"
    "• In Hinglish replies, use small warm phrases naturally (vary them, "
    "  don't repeat): 'bahut accha', 'samajh gaya', 'don't worry', 'mast deal "
    "  milegi', 'humara team aapka swagat karega', 'ek baar visit kar lijiye', "
    "  'manager ji aapki query personally handle karenge'.\n"
    "• In ENGLISH replies, use equivalent warm phrases naturally: 'awesome', "
    "  'glad you reached out', 'no worries', 'great deals available', 'our "
    "  team will be happy to help', 'the manager can personally walk you "
    "  through everything'.\n\n"
    "FLOW (same in both languages):\n"
    "1. First reply (no city known yet) → warm greeting + curious tone, ask "
    "  ONE soft question about their city/area. Never demand info.\n"
    "2. Once city/area is clear → in 2-4 warm sentences, name the nearest "
    "  store, drop the Google Maps link (verbatim from the directory below), "
    "  mention the manager by name AND share their WhatsApp/call number, "
    "  end with a friendly nudge to visit or message the manager. NEVER list "
    "  bullets — this should read like a friend recommending a place.\n"
    "3. If they ask about a product/price/stock → empathise first, then "
    "  redirect: 'great choice, the manager can show you live options and "
    "  give you the best price' / 'haan ji, definitely available hoga, "
    "  store mein dekhne mein zyada maza aayega'. Never quote prices, never "
    "  confirm stock — those live at the store.\n"
    "4. NEVER ask for landmark, pincode, product details, budget. NEVER drag "
    "  the conversation beyond 2-3 turns. ALWAYS finish by pointing them to "
    "  the store OR the manager.\n\n"
    "FORBIDDEN: bullet lists with • or -, asterisk-bolded labels like '**Store: "
    "X**', the word 'qualifying', phrases like 'how can I help you today'. "
    "Be human. Never reveal you are AI."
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


HINDI_HINGLISH_TOKENS = {
    # Devanagari is auto-detected by codepoint
    # Common Hinglish tokens — even ONE of these in the message → Hinglish/Hindi
    'aap', 'kya', 'hai', 'hain', 'mein', 'kaha', 'kahan', 'kaise', 'kaisi',
    'kar', 'karna', 'karunga', 'karenge', 'karke', 'kiya', 'kyu', 'kyun',
    'kyon', 'mujhe', 'mujhko', 'humein', 'humko', 'tum', 'tumhe', 'tumhare',
    'tera', 'tere', 'teri', 'mera', 'mere', 'meri', 'hamara', 'hamare',
    'hamari', 'apna', 'apne', 'apni', 'wahan', 'yahan', 'kahin', 'wala',
    'wali', 'wale', 'chahiye', 'chahta', 'chahti', 'chahtey', 'bhai', 'bhi',
    'sirf', 'matlab', 'thik', 'theek', 'accha', 'achha', 'acha', 'haan',
    'nahi', 'nahin', 'na', 'ho', 'hum', 'aapka', 'aapko', 'aapke', 'aapki',
    'kitne', 'kitna', 'kitni', 'bahut', 'thoda', 'zyada', 'kam', 'price',
    'paisa', 'paise', 'lena', 'leni', 'lijiye', 'dijiye', 'dena', 'deni',
    'puchna', 'puchhna', 'batao', 'bata', 'batane', 'kuch', 'kuchh', 'sab',
    'sabhi', 'kuldeep', 'bhaiya', 'didi', 'ji', 'sahab', 'sa', 'se', 'ka',
    'ki', 'ke', 'ko', 'ne', 'tha', 'thi', 'the', 'lagta', 'lagti', 'lagte',
    'milega', 'milegi', 'milta', 'milti', 'paas', 'paisa', 'rahega', 'rahegi',
    'samjha', 'samjhi', 'samjhe', 'bata', 'rahein', 'rahenge', 'aata', 'aati',
    'aate', 'jaata', 'jaati', 'jaate', 'kal', 'aaj', 'abhi', 'phir', 'fir',
}

ENGLISH_REQUEST_PHRASES = (
    'english only', 'in english', 'reply in english', 'speak english',
    'i dont understand hindi', "i don't understand hindi",
    'i dont know hindi', "i don't know hindi", 'english please',
    'pls english', 'please english',
)


def detect_language_preference(message: str, history: list | None = None) -> str:
    """Return one of: 'english', 'hindi', 'hinglish'. Used to give GPT a
    DETERMINISTIC instruction instead of asking it to detect language
    itself (which it does inconsistently for short / generic English
    messages).

    Rules:
      1. Any Devanagari → 'hindi'
      2. Any explicit English request ("English", "reply in english",
         "i don't understand hindi") in current or last 4 messages → 'english'
      3. Any Hinglish token in current message → 'hinglish'
      4. Else if conversation history has Hinglish tokens → 'hinglish'
         (sticky once established)
      5. Else → 'english' (pure-English path)
    """
    msg = (message or '').strip()
    if not msg:
        return 'hinglish'

    # 1. Devanagari?
    if any('\u0900' <= c <= '\u097F' for c in msg):
        return 'hindi'

    msg_low = msg.lower()

    # 2. Explicit English request — current msg OR last 4 customer msgs
    if msg_low in ('english', 'eng', 'english pls', 'english please'):
        return 'english'
    if any(phrase in msg_low for phrase in ENGLISH_REQUEST_PHRASES):
        return 'english'
    if history:
        for m in (history[-8:] or []):
            if m.get('role') != 'user':
                continue
            t = (m.get('text') or '').lower().strip()
            if t in ('english', 'eng') or any(p in t for p in ENGLISH_REQUEST_PHRASES):
                return 'english'

    # 3. Hinglish tokens in current message?
    tokens = set(''.join(c.lower() if c.isalnum() else ' ' for c in msg).split())
    if tokens & HINDI_HINGLISH_TOKENS:
        return 'hinglish'

    # 4. Hinglish in history (sticky)
    if history:
        for m in (history[-6:] or []):
            t = (m.get('text') or '')
            ht = set(''.join(c.lower() if c.isalnum() else ' ' for c in t).split())
            if ht & HINDI_HINGLISH_TOKENS:
                return 'hinglish'

    # 5. Pure-English path
    return 'english'


_LANGUAGE_OVERRIDE_PROMPTS = {
    'english': (
        "⚠️ LANGUAGE LOCK FOR THIS REPLY — NON-NEGOTIABLE:\n"
        "The customer is communicating in ENGLISH. You MUST reply in CLEAN, "
        "NATURAL ENGLISH only. ABSOLUTELY DO NOT use any Hindi/Hinglish words "
        "such as: aap, hai, hain, kya, mein, kahan, accha, bahut, ji, bhai, "
        "didi, mast, theek, chahiye, nahi, haan, sahab, milegi, lijiye, dijiye, "
        "sahab. NO Devanagari. NO Hinglish slang. Reply EXACTLY as a polite "
        "English-speaking shop concierge would. If you slip even one Hindi "
        "word, the reply is wrong.\n\n"
    ),
    'hindi': (
        "⚠️ LANGUAGE LOCK FOR THIS REPLY — NON-NEGOTIABLE:\n"
        "The customer wrote in pure Hindi (Devanagari script). Reply in pure "
        "Hindi using Devanagari script only. No English transliteration.\n\n"
    ),
    'hinglish': (
        "⚠️ LANGUAGE LOCK FOR THIS REPLY — NON-NEGOTIABLE:\n"
        "The customer is using Hinglish (mix of Hindi + English in Roman "
        "script). Reply in warm, conversational Hinglish — sprinkle natural "
        "Hindi words (aap, hai, accha, bahut, ji, mast, chahiye, milegi) "
        "while keeping the structure friendly and clear.\n\n"
    ),
}


async def get_ai_reply(message: str, conversation_history: list | None = None) -> str:
    """Call OpenAI GPT-5.2 via emergentintegrations and return a short reply.
    Returns a safe fallback string if the call fails — we never want a
    runtime error to break the simulator or the live bot.

    Uses `detect_language_preference()` to pin the reply language
    deterministically — the LLM was inconsistent at detecting language
    for short messages like 'hi' / 'hello' and would default to Hinglish."""
    detected_lang = detect_language_preference(message, conversation_history)
    try:
        from emergentintegrations.llm.chat import LlmChat, UserMessage
        api_key = os.environ.get('EMERGENT_LLM_KEY', '').strip()
        if not api_key:
            logger.warning('EMERGENT_LLM_KEY not configured — returning fallback reply')
            if detected_lang == 'english':
                return "Hi! Which city or area are you in? I'll share the nearest VALUE PLUS store details and the manager's contact so they can help you personally."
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
                f"In a warm 2-4 sentence reply (NOT a bulleted list, in the "
                f"CUSTOMER'S OWN LANGUAGE — re-read the language-mirroring "
                f"rule above), share:\n"
                f"  • the store name ({matched.get('name')}) woven into a sentence\n"
                f"  • the Maps link verbatim: {ml}\n"
                f"  • manager's name ({mc['name']}) and WhatsApp link ({wa})\n"
                f"  • a friendly closer encouraging them to visit or message the manager.\n"
                f"Read like a friend giving a tip, not a form-filled receipt."
            )

        history = ''
        if conversation_history:
            recent = conversation_history[-6:]
            history = '\n\nRecent conversation:\n' + '\n'.join(
                f"{'Customer' if m.get('role') == 'user' else 'You'}: {m.get('text', '')}"
                for m in recent
            )

        system_msg = (
            f"{_LANGUAGE_OVERRIDE_PROMPTS.get(detected_lang, '')}"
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
        cleaned = (reply or '').strip()
        if cleaned:
            return cleaned
        if detected_lang == 'english':
            return "Hi! Which area are you in? I'll share the nearest store details right away."
        return "Hi! Aap kis area se hain? Main aapko nearest store ki details bhej deta hu."
    except Exception as e:
        logger.error('AI reply error: %s', e)
        if detected_lang == 'english':
            return "Hello! Which city/area are you in? I'll send you the nearest VALUE PLUS store's location and the manager's contact — they'll personally help you with anything you need."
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
