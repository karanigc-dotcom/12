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
import re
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
    {'name': '{maps_link}', 'description': 'Verified Google Maps share-link for matched store (uploaded via Bulk Update Maps Links). Empty string if not yet uploaded.'},
    {'name': '{store_manager}', 'description': 'Store manager name'},
    {'name': '{store_manager_mobile}', 'description': "Store manager's raw 10-digit mobile (e.g. 9876543210). Use this if you want to format the number yourself."},
    {'name': '{store_manager_call}', 'description': "Store manager's mobile pretty-formatted for dialing (e.g. '98765 43210'). Use this for 'Call: {store_manager_call}' in templates."},
    {'name': '{store_manager_whatsapp}', 'description': "Direct WhatsApp link to the store manager (e.g. https://wa.me/919876543210). Empty if mobile not on file."},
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
        # Maps link for customer-facing replies MUST come from the verified
        # `mapsLink` field — never auto-built from coords (those are stored
        # primarily for geofencing employee logins and are often placeholders).
        maps_link = (matched.get('mapsLink') or '').strip()
        # Resolve manager contact through the same fallback chain the AI path
        # uses, so keyword rule templates can include `{store_manager_mobile}`
        # / `{store_manager_call}` / `{store_manager_whatsapp}` and get the
        # same answer.
        mgr_contact = await _get_store_manager_contact(matched)
        mobile_raw = mgr_contact.get('mobile') or ''
        # Pretty-formatted dial string e.g. "98765 43210"
        mobile_call = f'{mobile_raw[:5]} {mobile_raw[5:]}' if len(mobile_raw) == 10 else mobile_raw
        replacements = {
            '{store_name}': matched.get('name', ''),
            '{store_id}': matched.get('storeId', ''),
            '{store_lat}': str(lat) if lat != '' else '',
            '{store_long}': str(lng) if lng != '' else '',
            '{maps_link}': maps_link,
            '{store_manager}': mgr_contact['name'] if mgr_contact['name'] != 'Store team' else matched.get('storeManagerMobileName', ''),
            '{store_manager_mobile}': mobile_raw,
            '{store_manager_call}': mobile_call,
            '{store_manager_whatsapp}': mgr_contact['whatsappLink'] or '',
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
    "electronics retail chain with stores across FOUR states — Uttar Pradesh, "
    "Uttarakhand, Rajasthan, and West Bengal. You speak naturally like a helpful "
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
    "  Hinglish (UP/Uttarakhand are the largest markets; other states also "
    "  speak Hinglish comfortably).\n"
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
    "2. Once city/area is clear → in 2-5 warm sentences, name **EXACTLY ONE** "
    "  store — the SINGLE most geographically relevant one (same city if "
    "  possible, otherwise the closest one in the same state, otherwise the "
    "  closest UP store). NEVER list 2+ stores in one reply. If the "
    "  customer's city isn't in our directory, mention ONE nearby store and "
    "  add a single line like 'Ghaziabad ke liye humara nearest store yeh "
    "  hai' / 'For Ghaziabad, our nearest store is this one'. Drop the "
    "  Google Maps link, AND give the manager's contact as THREE DISTINCT "
    "  references — woven naturally into the prose, never as bullet points:\n"
    "    a. the Google Maps link (verbatim from the directory below)\n"
    "    b. the manager's 10-digit MOBILE NUMBER explicitly written out — "
    "       e.g. 'call Ramesh on 98765 43210' or 'aap Ramesh ji ko 98765 "
    "       43210 par seedha call kar sakte ho'. Format the digits with a "
    "       space after the 5th digit for readability.\n"
    "    c. the WhatsApp link as a separate clickable reference — e.g. "
    "       'or WhatsApp directly: https://wa.me/919876543210'.\n"
    "  End with a friendly nudge to visit or message. The customer must be "
    "  able to: (i) tap the maps link, (ii) call the number, (iii) tap the "
    "  WhatsApp link — three independent paths.\n"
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
    "Never write the WhatsApp link without ALSO writing the plain call "
    "number — they are different touchpoints (some customers prefer voice "
    "call, some prefer WhatsApp text). Be human. Never reveal you are AI."
)


_STOP_WORDS = {
    'store', 'branch', 'shop', 'showroom', 'office', 'mall', 'plaza',
    'market', 'main', 'near', 'next', 'value', 'plus', 'valueplus',
    'and', 'the', 'road', 'rd', 'street', 'st', 'sector',
}

# State aliases — if a customer says a state name, narrow the matcher to that
# state. Stores in our DB tag city/state in either `city`/`state` fields or
# baked into the store name (e.g. "Brl (DD Puram)" with state="Uttar Pradesh").
_STATE_ALIASES = {
    'up': 'uttar pradesh', 'u.p': 'uttar pradesh', 'u.p.': 'uttar pradesh',
    'uttarakhand': 'uttarakhand', 'uk': 'uttarakhand',
    'rajasthan': 'rajasthan', 'rj': 'rajasthan',
    'west bengal': 'west bengal', 'wb': 'west bengal', 'bengal': 'west bengal',
}


def _store_searchable_haystack(s: dict) -> tuple[str, set[str]]:
    """Build a single lowercase blob + a token-set for a store, covering
    every field the matcher should know about: name, storeId, city, area,
    state, address, retailHeadName."""
    parts = [
        s.get('name', ''), s.get('storeId', ''), s.get('city', ''),
        s.get('area', ''), s.get('state', ''), s.get('address', ''),
        s.get('retailHeadName', ''),
    ]
    blob = ' '.join(str(p or '') for p in parts).lower()
    tokens = {t.strip(',.():;-_/') for t in blob.split() if t}
    tokens = {t for t in tokens if t and len(t) >= 3 and t not in _STOP_WORDS}
    return blob, tokens


def _extract_city_candidates(text: str) -> list[str]:
    """Pull likely city / area / state tokens from a customer message.
    Strips stopwords and short noise tokens, lowercases, dedupes."""
    if not text:
        return []
    raw = re.findall(r"[A-Za-z][A-Za-z]+", text.lower())
    out: list[str] = []
    seen: set[str] = set()
    for tok in raw:
        if len(tok) < 3:
            continue
        if tok in _STOP_WORDS:
            continue
        if tok in seen:
            continue
        seen.add(tok)
        out.append(tok)
    return out


def _pick_best_store(
    stores: list,
    customer_text: str,
    conversation_history: list | None = None,
) -> Optional[dict]:
    """Match the customer's message against every store's name, storeId,
    city, area, state, address, and head name. Falls back to fuzzy token
    matching (rapidfuzz) so "Agra" reaches a store with `city='Agra'`
    even when the store name doesn't contain the word "Agra".

    If `customer_text` carries no city hint (e.g. follow-ups like "ok"),
    scans the full `conversation_history` for the last customer message
    that did mention a city, so context is preserved across turns.

    Returns the best-scoring store or None when no match clears the
    confidence floor.
    """
    if not stores:
        return None

    # ── Build the candidate text: current message + (if needed) earlier
    #    customer messages so we never lose a previously-stated city. ──
    candidate_texts: list[str] = []
    if customer_text:
        candidate_texts.append(customer_text)
    if conversation_history:
        # Scan ALL prior customer messages, newest first (caller's history
        # is in chronological order — reverse here).
        for m in reversed(conversation_history):
            if m.get('role') != 'user':
                continue
            t = (m.get('text') or '').strip()
            if not t or t == customer_text:
                continue
            candidate_texts.append(t)

    if not candidate_texts:
        return None

    # ── Pass 1: direct substring match across every field on every store
    #    (cheap, deterministic — preferred when it hits).
    for ct_raw in candidate_texts:
        ct = ct_raw.lower()
        # Direct store name / storeId substring (matches multi-word names)
        for s in stores:
            for needle in (s.get('name', ''), s.get('storeId', '')):
                n = (needle or '').lower().strip()
                if n and len(n) >= 3 and n in ct:
                    return s
        # City / area / state substring (e.g. "agra" hits city='Agra')
        for s in stores:
            for needle in (s.get('city', ''), s.get('area', '')):
                n = (needle or '').lower().strip()
                if n and len(n) >= 3 and n in ct:
                    return s
        # State / state-alias gate
        for alias, state_full in _STATE_ALIASES.items():
            if f' {alias} ' in f' {ct} ' or ct.strip() == alias:
                # Return the first store in that state (caller can refine)
                for s in stores:
                    if state_full in (s.get('state') or '').lower():
                        return s

    # ── Pass 2: token-level overlap. For every customer-text candidate,
    #    score every store by token overlap against its full haystack.
    #    A store wins when ≥ 1 non-stopword customer token appears in the
    #    store's tokens AND the store's tokens contain a city/area marker.
    best_store: Optional[dict] = None
    best_score = 0
    for ct_raw in candidate_texts:
        cust_tokens = _extract_city_candidates(ct_raw)
        if not cust_tokens:
            continue
        for s in stores:
            _, store_tokens = _store_searchable_haystack(s)
            if not store_tokens:
                continue
            overlap = cust_tokens and store_tokens & set(cust_tokens)
            if overlap:
                # Strong signal — a customer-provided word appears in the
                # store's fields. Score = number of overlapping tokens, with
                # a small bonus for matching the `city` field specifically.
                score = len(overlap) * 100
                if any(o in (s.get('city') or '').lower() for o in overlap):
                    score += 50
                if score > best_score:
                    best_score = score
                    best_store = s
    if best_store:
        return best_store

    # ── Pass 3: rapidfuzz fuzzy match per customer token against the
    #    union of city / area / name tokens for each store. Uses
    #    max(ratio, partial_ratio) ≥ 85 so prefix-only typos like
    #    "bareli"→"bareilly" and 1-letter typos like "dehrdun"→"dehradun"
    #    still hit. Length delta capped at 3 chars to avoid spurious
    #    "mumbai"→"bareilly" hits.
    try:
        from rapidfuzz import fuzz
    except ImportError:
        return None
    best_score = 0
    for ct_raw in candidate_texts:
        cust_tokens = _extract_city_candidates(ct_raw)
        if not cust_tokens:
            continue
        for s in stores:
            _, store_tokens = _store_searchable_haystack(s)
            for ctok in cust_tokens:
                if len(ctok) < 4:
                    continue
                for stok in store_tokens:
                    if len(stok) < 4:
                        continue
                    if abs(len(ctok) - len(stok)) > 3:
                        continue
                    score = max(fuzz.partial_ratio(ctok, stok), fuzz.ratio(ctok, stok))
                    if score >= 85 and score > best_score:
                        best_score = score
                        best_store = s
    return best_store if best_score >= 85 else None


async def _get_store_manager_contact(store: dict) -> dict:
    """Resolve a store manager → return {name, mobile, whatsappLink}.

    Fallback chain (used by the Instagram bot to share a WhatsApp link with
    the customer):
      1. Direct link: `store.storeManagerMobileId` → user with that exact id
         (legacy path; only works if bulk upload re-used the same user IDs).
      2. Same store + manager role + non-empty mobile — finds ANY manager at
         the store who has a phone number uploaded, regardless of which
         specific manager_* role they hold. This is the resilient path that
         covers the common case: admin uploaded mobiles in bulk against the
         users collection by email, but the store record still points to an
         older user ID via `storeManagerMobileId`.
      3. None — report "number not set".
    """
    blank = {'name': 'Store team', 'mobile': None, 'whatsappLink': None}
    mgr_id = store.get('storeManagerMobileId')
    if mgr_id:
        mgr = await db.users.find_one(
            {'id': mgr_id},
            {'_id': 0, 'mobile': 1, 'email': 1, 'name': 1},
        )
        if mgr and (mgr.get('mobile') or '').strip():
            mobile = mgr['mobile']
            name = mgr.get('name') or (mgr.get('email') or '').split('@')[0] or 'Store team'
            return {
                'name': name,
                'mobile': mobile,
                'whatsappLink': f'https://wa.me/91{mobile}',
            }
    store_id = store.get('storeId')
    if store_id:
        fallback = await db.users.find_one(
            {
                'storeId': store_id,
                'role': {'$in': ['manager', 'manager_mobile', 'manager_accounts']},
                'mobile': {'$exists': True, '$nin': [None, '']},
            },
            {'_id': 0, 'mobile': 1, 'email': 1, 'name': 1},
            sort=[('role', 1)],  # manager < manager_accounts < manager_mobile → prefer base 'manager'
        )
        if fallback:
            mobile = fallback['mobile']
            name = fallback.get('name') or (fallback.get('email') or '').split('@')[0] or 'Store team'
            return {
                'name': name,
                'mobile': mobile,
                'whatsappLink': f'https://wa.me/91{mobile}',
            }
    return blank


def _build_concierge_handoff_messages(
    matched: dict,
    mc: dict,
    detected_lang: str,
    customer_name: str = '',
) -> list[str]:
    """Deterministic 3-message handoff used when we have a matched store
    WITH a Maps link AND a manager mobile. Splits the closing reply into
    three IG bubbles so each gets its own native rendering:

      • Msg 1 — Maps URL ALONE → IG renders a Google Maps preview card
        with thumbnail + title. One tap opens the map.
      • Msg 2 — Friendly prose: confirms "📍 location upar share ki hai",
        names the store + manager, and lists the call number as
        '+91 XXXXX XXXXX' so the IG Android client auto-attaches a
        Phone-number card with a CORRECT dial intent (no `//91…` bug).
      • Msg 3 — wa.me URL ALONE → IG renders a WhatsApp link preview /
        button. One tap opens WhatsApp directly, never the dialer.

    Background on the dialer bug we're solving (Feb 23, 2026 prod
    report): when the wa.me URL sits INLINE with the phone number, IG's
    Android renderer occasionally fires a `tel://wa.me/918448292233`
    intent on tap. The dialer strips letters, leaving `//918448292233` in
    the dial field. Splitting the URL into its own message removes that
    ambiguity entirely.

    Falls back to a single-message string list `['<prose with no urls>']`
    if either `mapsLink` or `mobile` is missing — the caller can choose
    to keep using the AI path in that case.
    """
    store_name = matched.get('name') or 'our store'
    maps_link = (matched.get('mapsLink') or '').strip()
    mgr_name = mc.get('name') or 'Store team'
    mobile = (mc.get('mobile') or '').strip()
    wa_link = (mc.get('whatsappLink') or '').strip()

    if not maps_link or not mobile or not wa_link:
        return []  # caller falls back to AI

    # Format the call number as '+91 XXXXX XXXXX'. Two whitespace tokens
    # is what IG's Android client recognises as a "single contact" — runs
    # of 5+5 split keeps it readable and the leading '+91' anchors the
    # country code so the dialer never has to guess.
    if len(mobile) == 10 and mobile.isdigit():
        formatted_phone = f'+91 {mobile[:5]} {mobile[5:]}'
    else:
        formatted_phone = f'+91 {mobile}'

    # Personalised greeting fragment — uses the customer's IG handle name
    # when we have one, otherwise stays neutral.
    name_frag = ''
    if customer_name and customer_name not in ('unknown', '?'):
        clean = customer_name.lstrip('@').strip()
        if clean and len(clean) <= 22:
            name_frag = f'{clean} ji, '

    if detected_lang == 'english':
        prose = (
            f"{name_frag.capitalize() if name_frag else ''}"
            f"I've shared the 📍 location of {store_name} above. "
            f"At the store, {mgr_name} ji will personally guide you and "
            f"share the best deal + live availability. You can call "
            f"directly on {formatted_phone}, or tap the WhatsApp link "
            f"in the next message — whichever is faster for you."
        )
    elif detected_lang == 'hindi':
        # Pure Devanagari Hindi — store name, manager name and the
        # phone number stay in their original form (transliteration-safe).
        prose = (
            f"{name_frag}ऊपर 📍 {store_name} का location share कर दिया है। "
            f"Store पर {mgr_name} ji aapko personally guide karenge — "
            f"best deal aur live availability dono confirm kar denge. "
            f"Aap seedha call kar lo {formatted_phone} par, ya neeche wale "
            f"WhatsApp link par message bhej do — jo aapko comfortable lage."
        )
    else:  # 'hinglish' — default for IG India audience
        prose = (
            f"{name_frag}📍 {store_name} ka location upar share kar diya hai. "
            f"Store par {mgr_name} ji aapko personally guide karenge — best "
            f"deal aur live availability dono confirm kar denge. Aap "
            f"seedha call kar lo {formatted_phone} par, ya neeche wala "
            f"WhatsApp link tap karke message bhej do — jo aapko "
            f"comfortable lage."
        )

    # Final structure: Maps card → prose → WhatsApp card.
    #
    # Bubble 1 prepends a tiny "📍 Store location 👇" label above the URL.
    # Bare-URL messages get silently dropped by IG's spam filter for some
    # accounts (we hit this in prod on Feb 26 — the customer saw the prose
    # mentioning "location upar share kar diya hai" but no Maps card actually
    # appeared above it). Adding a 1-line label makes it a normal text-+-URL
    # message that IG reliably delivers AND still renders the URL preview as
    # a Maps card below the label.
    location_bubble = f'📍 Store location 👇\n{maps_link}'
    return [location_bubble, prose.strip(), wa_link]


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
    'ki', 'ke', 'ko', 'ne', 'tha', 'thi', 'lagta', 'lagti', 'lagte',
    # ── NOTE: 'the' was REMOVED 26 Feb 2026 — it's a high-frequency English
    # article that incorrectly Hinglish-detected pure-English customer DMs
    # like "Where is the store?". The Hindi "the" (थे) only appears in
    # Devanagari script, which is already auto-detected by codepoint above.
    'milega', 'milegi', 'milta', 'milti', 'paas', 'rahega', 'rahegi',
    'samjha', 'samjhi', 'samjhe', 'rahein', 'rahenge', 'aata', 'aati',
    'aate', 'jaata', 'jaati', 'jaate', 'kal', 'aaj', 'abhi', 'phir', 'fir',
    # ── Added 26 Feb 2026 — surfaced via the screenshot showing customer
    # typed "Main meerut hu" which had ZERO Hinglish trigger tokens before.
    # 'hu' / 'hun' (हूं romanised) and 'hoga'/'hogi' (होगा/होगी) are
    # essentially never used in English DMs. 'main' is INTENTIONALLY NOT
    # added — it's a common English adjective ("main store", "main road")
    # so adding it would create more false-positives than it fixes; 'hu'
    # is enough to catch "Main meerut hu" via the same message.
    'hu', 'hun', 'hota', 'hoti', 'hote', 'hoga', 'hogi', 'hoge',
}


# English-grammar / structure words. Used by the smart-scoring rule in
# `detect_language_preference` to differentiate "What is the price of
# iPhone 15?" (English skeleton + 1 Hinglish-leaning noun "price") from
# "kya price hai" (Hinglish skeleton). These are the high-frequency
# English function words — articles, copulas, pronouns, prepositions,
# auxiliaries, common question words.
#
# Kept narrow on purpose — we don't want every noun a customer might
# type ("phone", "store", "address") in this set, only the structural
# tokens that signal "this person is writing in English".
ENGLISH_GRAMMAR_WORDS = {
    # articles
    'a', 'an',
    # copulas + aux
    'is', 'am', 'are', 'was', 'were', 'be', 'been', 'being',
    'do', 'does', 'did', 'have', 'has', 'had',
    'can', 'could', 'will', 'would', 'should', 'may', 'might', 'must', 'shall',
    # pronouns
    'i', 'you', 'he', 'she', 'we', 'they', 'it',
    'my', 'your', 'his', 'her', 'our', 'their', 'its',
    'me', 'us', 'them', 'him',
    # prepositions
    'of', 'in', 'on', 'at', 'to', 'for', 'with', 'from', 'by', 'about',
    'into', 'over', 'under', 'between',
    # question words
    'what', 'where', 'when', 'why', 'how', 'who', 'which',
    # common English politeness / connectors
    'please', 'thanks', 'thank', 'hi', 'hello', 'hey', 'and', 'or', 'but',
    'if', 'so', 'because', 'just', 'also', 'too',
    # English-skeleton "the" — moved here on 26 Feb 2026 from the
    # Hinglish set (where it was a long-standing false-positive trigger).
    'the',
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

    # 3. Hinglish tokens in current message — smart scoring.
    #
    # Naive rule "any Hinglish token → hinglish" caused English DMs to be
    # misclassified when they happened to contain a single Hinglish-leaning
    # noun ("What is the price of iPhone 15?" — `price` is in our Hinglish
    # set because Hinglish customers say "kya price hai"). Smart rule:
    #   • 2+ Hinglish tokens                                 → hinglish (strong)
    #   • 1 Hinglish token AND <=2 English-grammar words     → hinglish
    #   • 1 Hinglish token AND >=3 English-grammar words     → english
    #     (the English skeleton dominates a stray Hinglish noun)
    #   • 0 Hinglish tokens                                  → fall through
    tokens = set(''.join(c.lower() if c.isalnum() else ' ' for c in msg).split())
    hinglish_hits = tokens & HINDI_HINGLISH_TOKENS
    english_hits = tokens & ENGLISH_GRAMMAR_WORDS
    if len(hinglish_hits) >= 2:
        return 'hinglish'
    if len(hinglish_hits) == 1 and len(english_hits) <= 2:
        return 'hinglish'

    # 4. Hinglish in history (sticky) — also gets the smart-scoring upgrade.
    # If a past message had 2+ Hinglish triggers OR was Hinglish-dominant
    # (>= Hinglish tokens than English-grammar words), it's a Hinglish thread.
    if history:
        for m in (history[-6:] or []):
            t = (m.get('text') or '')
            ht = set(''.join(c.lower() if c.isalnum() else ' ' for c in t).split())
            h_hits = ht & HINDI_HINGLISH_TOKENS
            e_hits = ht & ENGLISH_GRAMMAR_WORDS
            if len(h_hits) >= 2 or (len(h_hits) >= 1 and len(h_hits) >= len(e_hits)):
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


async def get_ai_reply(message: str, conversation_history: list | None = None, force_close: bool = False) -> str:
    """Call OpenAI GPT-5.2 via emergentintegrations and return a short reply.
    Returns a safe fallback string if the call fails — we never want a
    runtime error to break the simulator or the live bot.

    Uses `detect_language_preference()` to pin the reply language
    deterministically — the LLM was inconsistent at detecting language
    for short messages like 'hi' / 'hello' and would default to Hinglish.

    `force_close=True` is set when the catch-up sweep finds a thread that
    the bot keeps asking "which city?" without progress. We override the
    soft FLOW step 1 (ask one question) and force the model to share a
    compact directory of major-city stores so the customer can self-serve.
    """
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
        # Maps link is taken VERBATIM from `store.mapsLink` only — never
        # auto-built from coordinates (coords are reserved for employee
        # geofencing and many are placeholders). If a store has no maps link
        # uploaded yet, we surface that to the model so it can omit it
        # gracefully instead of sharing a junk URL.
        # Call number and WhatsApp link are listed AS SEPARATE FIELDS so the
        # model can offer the customer both touchpoints (voice call vs chat).
        def _format_mobile(m: str) -> str:
            """5+5 split for readability — '98765 43210' is easier to dial."""
            if not m or len(m) != 10:
                return m or 'number not set'
            return f'{m[:5]} {m[5:]}'

        directory_lines = []
        for s in stores:
            maps_link = (s.get('mapsLink') or '').strip()
            maps_part = f'Maps: {maps_link}' if maps_link else 'Maps: (link not uploaded yet — do NOT invent a URL)'
            mc = await _get_store_manager_contact(s)
            mobile_str = _format_mobile(mc.get('mobile') or '')
            wa_str = mc['whatsappLink'] or 'WhatsApp not set'
            contact = (
                f"{mc['name']} — Call: {mobile_str} — WhatsApp: {wa_str}"
            )
            directory_lines.append(
                f"- {s.get('name', '?')} ({s.get('storeId', '?')}) — {maps_part} — Manager: {contact}"
            )

        # Detect an already-mentioned store so we can spoon-feed GPT
        matched = _pick_best_store(stores, message, conversation_history)
        matched_hint = ''
        if matched:
            ml = (matched.get('mapsLink') or '').strip()
            mc = await _get_store_manager_contact(matched)
            mobile_raw = mc.get('mobile') or ''
            mobile_str = _format_mobile(mobile_raw)
            wa = mc['whatsappLink'] or ''
            maps_clause = (
                f"  • Google Maps link (paste verbatim): {ml}\n"
                if ml else
                "  • DO NOT share a Maps URL — none is on file for this store yet. "
                "Mention the store name and area only, and let the customer reach the manager for directions.\n"
            )
            if mobile_raw and wa:
                contact_clause = (
                    f"  • Manager's name: {mc['name']}\n"
                    f"  • Manager's CALL number (write it out exactly as shown — "
                    f"customer should be able to dial it): {mobile_str}\n"
                    f"  • Manager's WHATSAPP link (separate from the call number, "
                    f"paste verbatim as a clickable URL): {wa}\n"
                    f"  • Frame these as THREE different touchpoints: 'visit the "
                    f"store via the Maps link, call {mobile_str}, or WhatsApp on "
                    f"{wa}'. Never omit the call number when including the "
                    f"WhatsApp link.\n"
                )
            else:
                contact_clause = (
                    f"  • Manager's name: {mc['name']} — direct number not on "
                    f"file yet, so encourage the customer to visit the store "
                    f"or DM us back for the latest contact.\n"
                )
            matched_hint = (
                f"\n\nCONTEXT: The customer's message clearly points to "
                f"'{matched.get('name')}'. Do NOT ask for city/area again. "
                f"In a warm 3-5 sentence reply (flowing prose, NOT bullet points, "
                f"in the CUSTOMER'S OWN LANGUAGE — re-read the language-mirroring "
                f"rule above), share:\n"
                f"  • the store name ({matched.get('name')}) woven into a sentence\n"
                f"{maps_clause}"
                f"{contact_clause}"
                f"  • a friendly closer encouraging them to visit, call, or "
                f"WhatsApp the manager.\n"
                f"Read like a friend giving a tip — three independent reachable "
                f"options. NEVER invent a Maps URL or phone number; only use the "
                f"ones provided above."
            )

        history = ''
        if conversation_history:
            recent = conversation_history[-6:]
            history = '\n\nRecent conversation:\n' + '\n'.join(
                f"{'Customer' if m.get('role') == 'user' else 'You'}: {m.get('text', '')}"
                for m in recent
            )

        # When force_close is on, override step 1 of the FLOW (asking one
        # soft question about city) — the bot has already asked multiple
        # times without progress AND the customer's latest message still
        # contains no city/area/product hint. Switch to a "self-serve
        # directory" tone so customers can pick the nearest store themselves.
        force_close_block = ''
        if force_close:
            force_close_block = (
                "\n\n⚡ CATCH-UP / FORCE-CLOSE MODE — NON-NEGOTIABLE ⚡\n"
                "The bot has already asked the customer for their city/area "
                "and the customer's latest message STILL doesn't contain any "
                "city/area/product. STOP asking. "
                "Write ONE concise (3-5 sentence) WARM message that:\n"
                "  1. Acknowledges them politely ('hope I didn't miss you' / "
                "     'thodi der hui').\n"
                "  2. Mentions clearly that VALUE PLUS has stores across "
                "     FOUR states — Uttar Pradesh, Uttarakhand, Rajasthan "
                "     and West Bengal — so the customer knows their region "
                "     is covered.\n"
                "  3. Lists AT MOST 3 representative stores (one per state if "
                "     present in the directory below), each on its own line "
                "     with the Maps link + the manager's CALL number + "
                "     WhatsApp link. Plain text, no bullets. NEVER list "
                "     more than 3 stores — readability over coverage.\n"
                "  4. Closes with: 'If your city is somewhere else within these "
                "     states, just reply with the city name and I'll share the "
                "     nearest store right away.' (or the Hinglish equivalent "
                "     based on the language lock above).\n"
                "DO NOT ask 'kis city mein ho?' again. DO NOT ask any other "
                "question. This is the customer's LAST chance to self-serve "
                "before the manager team takes over manually."
            )

        system_msg = (
            f"{_LANGUAGE_OVERRIDE_PROMPTS.get(detected_lang, '')}"
            f"{_AI_SYSTEM_PROMPT}"
            f"{force_close_block}\n\n"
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


async def _build_handoff_reack_reply(
    message: str,
    conversation_history: list | None = None,
    customer_name: str = '',
) -> dict:
    """Short, warm re-acknowledgement sent when a customer continues to
    DM us AFTER the concierge handoff has already been delivered.

    The handoff already shared Maps + Call + WhatsApp — re-running the AI
    path would just produce "kaunsi city me ho" all over again (the AI is
    inconsistent at re-reading earlier turns when the latest message has
    no city signal). Instead we send a single language-mirrored ack that
    points the customer back to the manager touchpoints we already
    shared.

    Tagged `source='handoff_reack'` so the live loop can detect we've
    already re-acked once and stay silent on subsequent customer messages
    in the same thread (manager is now in the loop — bot shouldn't
    keep interrupting).
    """
    detected = detect_language_preference(message, conversation_history)
    name_frag = ''
    if customer_name and customer_name not in ('unknown', '?'):
        clean = customer_name.lstrip('@').strip()
        if clean and len(clean) <= 22:
            name_frag = f'{clean} ji, '

    if detected == 'english':
        prefix = name_frag.capitalize() if name_frag else ''
        reply_text = (
            f"{prefix}the store manager has been looped in — please use the "
            f"WhatsApp link or call number I shared above so they can "
            f"personally confirm the best price and live availability for "
            f"you. 🙏"
        )
    elif detected == 'hindi':
        reply_text = (
            f"{name_frag}store manager ji aapse personally baat karenge. "
            f"Bas upar share kiya hua WhatsApp link tap kar do ya call "
            f"number par message bhej do — best price aur live availability "
            f"dono wahi pe confirm ho jaayegi. 🙏"
        )
    else:  # hinglish
        reply_text = (
            f"{name_frag}store manager ji aapko personally guide karenge. "
            f"Aap upar share kiya hua WhatsApp link tap kar do ya call "
            f"number pe message bhej do — best price aur availability wahi "
            f"pe confirm kar denge. 🙏"
        )
    return {
        'response': reply_text,
        'source': 'handoff_reack',
        'ruleName': 'handoff_reack',
        'ruleId': None,
    }



async def generate_reply(message: str, conversation_history: list | None = None, customer_name: str = '', force_close: bool = False) -> dict:
    """End-to-end reply pipeline used by both /simulate and the live bot:
    1. try keyword rules → if match, expand template vars
    2. else if a matched store + maps link + manager mobile are all on
       file → deterministic 3-message concierge handoff (no LLM, no
       inline wa.me URL that confuses IG's Android dialer)
    3. else fall back to GPT-5.2

    `force_close=True` is set by the catch-up sweep for threads where the
    bot has asked for city repeatedly without progress. Bypasses rules
    (those keep asking the same questions) and pushes the AI into a
    direct "here's our directory" closing mode.

    Returns:
      Single-message: {response, source, ruleName, ruleId}
      Multi-message:  {response, messages: list[str], source: 'concierge_handoff',
                       ruleName: 'concierge_handoff_3msg', ruleId: None}
        — `response` is the '\n\n'-joined preview so downstream logging /
          closing detection / analytics keep working unchanged.
        — Sender uses `messages` when present, else `response`.
    """
    if not force_close:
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

    # ── Deterministic concierge handoff (3 separate IG bubbles) ──
    # Only kicks in when we have HIGH confidence: a matched store with
    # both Maps link AND a manager mobile uploaded. Skipped for
    # force_close (need the multi-store directory dump) and skipped
    # whenever the customer's message is too short to count as a real
    # intent signal (handled implicitly by _pick_best_store returning
    # None for noise like 'hi' / 'ok').
    if not force_close:
        try:
            stores = await db.stores.find({}, {'_id': 0}).to_list(200)
            matched = _pick_best_store(stores, message, conversation_history)
            if matched:
                mc = await _get_store_manager_contact(matched)
                msgs = _build_concierge_handoff_messages(
                    matched, mc,
                    detected_lang=detect_language_preference(message, conversation_history),
                    customer_name=customer_name,
                )
                if msgs:
                    joined = '\n\n'.join(msgs)
                    return {
                        'response': joined,
                        'messages': msgs,
                        'source': 'concierge_handoff',
                        'ruleName': 'concierge_handoff_3msg',
                        'ruleId': None,
                    }
        except Exception as e:
            logger.warning('concierge handoff bypass failed (falling back to AI): %s', e)

    response = await get_ai_reply(message, conversation_history, force_close=force_close)
    return {
        'response': response,
        'source': 'ai',
        'ruleName': None,
        'ruleId': None,
    }
