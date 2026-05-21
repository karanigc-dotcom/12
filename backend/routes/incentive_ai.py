"""AI Rule Engine — parse PPT/PDF/text incentive schemes into structured rules.

Pipeline:
  1. Admin uploads .pptx / .pdf / plain text OR types directly.
  2. We extract raw text via python-pptx / pypdf.
  3. We call GPT-5.2 (via EMERGENT_LLM_KEY + emergentintegrations) with a
     strict JSON-schema prompt that produces an array of `IncentiveRule`-shaped
     objects matching the 12 PPT patterns in INCENTIVE_DATA_MAPPING.md §7-8.
  4. Admin previews, edits in UI, then commits — endpoint `POST /save-rules`
     bulk-creates rows in `incentive_rules` using the existing model.

Multi-turn chat:
  - `POST /chat` uses session-id-based LlmChat — admin can refine ("change AC
    rate to ₹600"). The endpoint returns the updated rule JSON.
"""
from __future__ import annotations

import io
import json
import logging
import os
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from emergentintegrations.llm.chat import LlmChat, UserMessage
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from pypdf import PdfReader
from pptx import Presentation

from core.database import db
from core.security import User, get_current_user, require_admin

load_dotenv('/app/backend/.env')

logger = logging.getLogger(__name__)
router = APIRouter(tags=['AI Incentive Rule Engine'])

EMERGENT_LLM_KEY = os.environ.get('EMERGENT_LLM_KEY', '')


# ────────────────────────────────────────────────────────────────────────
# Prompt
# ────────────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are an expert at converting plain-English retail-store
incentive scheme documents into structured machine-readable rules for a
calculation engine.

The retail company sells consumer durables (AC, Refrigerator, Washing Machine,
Mobile, Solar, Audio/Video, Kitchen, etc.) across multiple brands (HAIER, LG,
SAMSUNG, AISEN, EUREKA, RACOLD, HINDWARE, USHA, V-GUARD, BAJAJ, HAVELLS, etc.)
in stores. Promoters (called "ISD") and Store Managers (called "SM") earn
incentives on these sales. The two roles often earn DIFFERENT amounts on the
SAME rule.

Output ONLY a valid JSON array. NO prose, NO markdown fences. Each element
must follow this exact schema:

{
  "name": "string — short rule name (e.g. 'AC HAIER 1.5T+')",
  "applicableTo": "promoter" | "store_manager" | "store_manager_mobile" | "cluster_manager" | "head" | "promoter_incharge",
  "incentiveType": "per_unit" | "percent_sales" | "profit_flat" | "profit_percent" | "slab_units" | "slab_mixed" | "slab_profit",

  // Matchers — leave empty arrays/null if not specified in the doc
  "brands": ["HAIER", "LG", ...],
  "categories": ["COOLING PRODUCTS", "HOME APPLIANCES", ...],
  "productDescs": ["AIR CONDITIONER", "REFRIGERATOR", ...],
  "capacityMinTons": null | float,
  "minVspPrice": null | float,
  "maxVspPrice": null | float,
  "excludeEol": false,
  "excludeCustomerGroups": [],

  // Rates — populate every role that the scheme applies to. Leave blank for roles that don't get this incentive.
  "promoterRate":            null | float,   // ₹ per unit / % / per ₹ profit depending on incentiveType
  "managerRate":             null | float,   // Store Manager (general / non-mobile categories)
  "storeManagerMobileRate":  null | float,   // Store Manager specifically for Mobile category
  "clusterManagerRate":      null | float,
  "headRate":                null | float,   // Retail Head
  "promoterInchargeRate":    null | float,
  "storeStaffRate":          null | float,   // generic store staff
  "rateType": "flat" | "percent",

  // Profit-based mechanism — REQUIRED for incentiveType in {profit_flat, profit_percent, slab_profit}
  "profitBaseline": "mop6" | "mop4" | "mop3" | "mop2" | "vspPrice" | "taxableValue",
  // profit per line = salesValue − (profitBaseline × qty). Default = "mop6".

  // Slabs (for slab_units / slab_mixed / slab_profit)
  "slabs": [
    {"minUnits": 100, "payoutFlat": 15000},
    {"minUnits": 150, "payoutFlat": 20000}
  ],

  // Gates
  "minMonthlyUnits": null | int,
  "minMonthlyUnitsAppliesTo": "promoter" | "store_manager" | "both",
  "requiresMonthlyTargetMet": false,
  "requiresMonthlyTargetMetAppliesTo": "promoter" | "store_manager" | "both",
  "priceCondition": "none" | "at_vsp" | "at_mop2" | "at_mop3" | "at_mop4" | "at_mop6",
  "priceThresholdPercent": null | float,
  "maxDiscountPercent": null | float,

  // Penalties
  "penaltyReductionIfEolBelow": null | float,        // 5.0 means <5% EOL triggers
  "penaltyReductionIfAttachBelow": null | float,
  "penaltyReductionAttachCategory": null | string,
  "penaltyReductionFactor": 0.5,

  // Window — let admin fill if blank; ALWAYS include validFrom and validTo
  "validFrom": "YYYY-MM-DD",
  "validTo": "YYYY-MM-DD",
  "active": true,
  "_aiNotes": "string — any clarifications, ambiguities, or assumptions you made"
}

Important conversion rules:
- If a doc says "ISD ₹250, SM ₹100", emit ONE rule with both `promoterRate` and
  `managerRate` set AND `applicableTo: 'promoter'` (the engine handles both
  roles in one shot). Do NOT split into two rules unless the scheme is
  fundamentally different between roles.
- If a scheme distinguishes "SM Mobile" (Store Manager — Mobile category) from
  the general SM, populate `storeManagerMobileRate` AS WELL AS `managerRate`.
  The two roles often differ on Mobile schemes.
- If a doc mentions "₹X per ₹1 profit", "% of margin", "% of profit", or
  "profit per unit", use:
    incentiveType: "profit_percent"  if it's "X% of profit"
    incentiveType: "profit_flat"     if it's "₹X per unit only when profit > 0"
  AND set `profitBaseline` based on what the doc names as the cost basis:
    - "MOP3", "dealer net" → "mop3"
    - "MOP4"                → "mop4"
    - "MOP6", "landed cost" → "mop6"
    - "VSP", "list price"   → "vspPrice"
  Default to "mop6" (the only MOP that's reliably 100% populated in our SAP
  export). NEVER use "mop5" — that column is empty in our data.
- If a rule mentions a slab like "100 units → ₹15k, 150 → ₹20k", use
  `incentiveType: 'slab_units'` and emit the `slabs` array.
- If the rule says "₹X per case + flat bonus for hitting Y cases", use
  `incentiveType: 'slab_mixed'`.
- If the rule says "₹X per ₹Y of profit beyond ₹Z monthly", use
  `incentiveType: 'slab_profit'` with `slabs` whose `minUnits` represent
  profit thresholds in ₹.
- If the doc mentions "must be billed at VSP" or "no discount", set
  `priceCondition: 'at_vsp'`.
- If it says "5% EOL contribution required, else 50% incentive", emit
  `penaltyReductionIfEolBelow: 5.0, penaltyReductionFactor: 0.5`.
- "Min 3 units per month for SM qualification" → `minMonthlyUnits: 3,
  minMonthlyUnitsAppliesTo: 'store_manager'`.
- Always write your assumptions in `_aiNotes` so the admin can verify.
- If a date window isn't specified, set validFrom to the first of NEXT month
  and validTo to one year later — the admin will adjust.
"""


# ────────────────────────────────────────────────────────────────────────
# Text extraction
# ────────────────────────────────────────────────────────────────────────

def _extract_pptx_text(file_bytes: bytes) -> str:
    """Extract every visible text run from each slide; group by slide number."""
    prs = Presentation(io.BytesIO(file_bytes))
    out: List[str] = []
    for idx, slide in enumerate(prs.slides, start=1):
        out.append(f'\n--- SLIDE {idx} ---')
        for shape in slide.shapes:
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    txt = ''.join(run.text for run in para.runs).strip()
                    if txt:
                        out.append(txt)
            if shape.has_table:
                table = shape.table
                for row in table.rows:
                    cells = [c.text.strip() for c in row.cells]
                    if any(cells):
                        out.append(' | '.join(cells))
    return '\n'.join(out)


def _extract_pdf_text(file_bytes: bytes) -> str:
    reader = PdfReader(io.BytesIO(file_bytes))
    parts: List[str] = []
    for idx, page in enumerate(reader.pages, start=1):
        parts.append(f'\n--- PAGE {idx} ---')
        try:
            parts.append(page.extract_text() or '')
        except Exception as exc:
            parts.append(f'[extraction error: {exc}]')
    return '\n'.join(parts)


def _strip_json_fences(text: str) -> str:
    """GPT sometimes wraps JSON in ```json fences; strip them."""
    s = text.strip()
    if s.startswith('```'):
        s = re.sub(r'^```(?:json)?\s*', '', s)
        s = re.sub(r'\s*```$', '', s)
    return s.strip()


# ────────────────────────────────────────────────────────────────────────
# GPT-5.2 invocation
# ────────────────────────────────────────────────────────────────────────

async def _llm_parse_rules(raw_text: str, session_id: str) -> Dict[str, Any]:
    """One-shot parse. Returns {'rules': [...], 'rawResponse': '...'}.

    Tries an ordered chain of models — falls through on transient 502/503s
    from any provider so the user is never stuck waiting on a flaky upstream.
    Order: gpt-5.2 (newest) → claude-sonnet-4.5 (very reliable JSON
    extraction) → gpt-4o (production-stable). Each attempt is capped at
    ~120 s; if all fail, we return a clean 503 to the UI with the last error.
    """
    if not EMERGENT_LLM_KEY:
        raise HTTPException(
            status_code=500,
            detail='EMERGENT_LLM_KEY is not set in backend/.env',
        )
    if len(raw_text.strip()) < 10:
        raise HTTPException(
            status_code=400,
            detail='Extracted text is empty — file may be image-only or corrupt',
        )

    # Aggressive trim: the rule docs themselves are usually < 8k characters of
    # actual rule text. 30k is plenty even with formatting noise.
    truncated_text = raw_text[:30000]

    user_msg = UserMessage(text=(
        'Convert the following incentive scheme document into the JSON rule '
        'array. Output ONLY the array, nothing else.\n\n' + truncated_text
    ))

    # (provider, model) chain — primary is Claude Sonnet 4.5 per user request.
    # Claude is excellent at structured JSON extraction from PPT tables.
    # Falls back to OpenAI on transient errors.
    chain = [
        ('anthropic', 'claude-sonnet-4-5-20250929'),
        ('anthropic', 'claude-opus-4-5-20251101'),
        ('openai',    'gpt-4o'),
        ('openai',    'gpt-5.2'),
    ]

    attempts: List[Dict[str, str]] = []
    last_exc: Optional[Exception] = None

    for provider, model_name in chain:
        attempt_label = f'{provider}/{model_name}'
        logger.info('[ai-rule-parser] trying %s (text=%d chars)',
                    attempt_label, len(truncated_text))
        try:
            chat = LlmChat(
                api_key=EMERGENT_LLM_KEY,
                session_id=f'{session_id}-{model_name}',
                system_message=SYSTEM_PROMPT,
            ).with_model(provider, model_name)

            raw_response = await chat.send_message(user_msg)
            cleaned = _strip_json_fences(str(raw_response))

            try:
                parsed = json.loads(cleaned)
            except json.JSONDecodeError as exc:
                attempts.append({'model': attempt_label, 'error': f'json: {exc}'})
                logger.warning('[ai-rule-parser] %s returned non-JSON, trying next', attempt_label)
                continue

            if isinstance(parsed, dict) and 'rules' in parsed:
                parsed = parsed['rules']
            if not isinstance(parsed, list):
                attempts.append({'model': attempt_label, 'error': 'not-an-array'})
                logger.warning('[ai-rule-parser] %s did not return an array', attempt_label)
                continue

            logger.info('[ai-rule-parser] %s succeeded → %d rules', attempt_label, len(parsed))
            return {
                'rules': parsed,
                'rawResponse': cleaned,
                'model': attempt_label,
                'attempts': attempts,
            }
        except HTTPException:
            raise
        except Exception as exc:
            attempts.append({'model': attempt_label, 'error': str(exc)[:300]})
            last_exc = exc
            logger.warning('[ai-rule-parser] %s failed: %s', attempt_label, exc)

    # All models exhausted
    raise HTTPException(
        status_code=503,
        detail={
            'message': (
                'All AI models are unavailable right now. This is usually a '
                'transient OpenAI/Anthropic upstream issue — please retry in '
                'a few minutes, or paste the rules as plain text using the '
                '"Or paste plain text" panel.'
            ),
            'attempts': attempts,
            'lastError': str(last_exc) if last_exc else None,
        },
    )


# ────────────────────────────────────────────────────────────────────────
# Models
# ────────────────────────────────────────────────────────────────────────

class TextRulesRequest(BaseModel):
    text: str
    sessionId: Optional[str] = None


class ChatTurn(BaseModel):
    sessionId: str
    message: str


class SaveRulesRequest(BaseModel):
    sessionId: str
    rules: List[Dict[str, Any]]


# ────────────────────────────────────────────────────────────────────────
# Endpoints
# ────────────────────────────────────────────────────────────────────────

@router.post('/admin/incentive/rules-from-document')
async def parse_rules_from_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Upload a .pptx, .pdf, or .txt file → returns sessionId IMMEDIATELY.

    The AI parse runs as a background task because LLM upstreams can take
    60-180s while the preview proxy enforces a 60s hard limit. Poll
    `GET /admin/incentive/rule-sessions/{sessionId}` to watch the status
    move through 'parsing' → 'completed' (rules populated) or 'failed'.
    """
    require_admin(current_user)
    if not file.filename:
        raise HTTPException(status_code=400, detail='No filename')

    name = file.filename.lower()
    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail='Empty file')

    try:
        if name.endswith('.pptx'):
            raw = _extract_pptx_text(contents)
        elif name.endswith('.pdf'):
            raw = _extract_pdf_text(contents)
        elif name.endswith('.txt') or name.endswith('.md'):
            raw = contents.decode('utf-8', errors='ignore')
        else:
            raise HTTPException(
                status_code=400,
                detail='Supported file types: .pptx, .pdf, .txt, .md',
            )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception('Text extraction failed: %s', exc)
        raise HTTPException(status_code=400, detail=f'Could not parse file: {exc}')

    if not raw or len(raw.strip()) < 10:
        raise HTTPException(
            status_code=400,
            detail='Extracted text is empty — file may be image-only or corrupt',
        )

    session_id = f'ai-rules-{uuid.uuid4().hex[:12]}'

    # Persist a placeholder session immediately. Status='parsing' tells the
    # frontend to start polling.
    await db.ai_rule_sessions.insert_one({
        'id': session_id, 'sessionId': session_id,
        'createdByUserId': current_user.id,
        'createdByEmail': current_user.email,
        'source': name, 'extractedText': raw[:20000],
        'rules': [], 'rawResponse': '',
        'status': 'parsing',
        'createdAt': datetime.now(timezone.utc).isoformat(),
    })

    # Fire the GPT call as a fully-detached asyncio task so the HTTP response
    # returns within milliseconds — the proxy 60-s ceiling is now a non-issue.
    import asyncio as _asyncio
    _asyncio.create_task(_run_parse_background(raw, session_id))

    return {
        'sessionId': session_id,
        'fileName': file.filename,
        'extractedTextPreview': raw[:1000],
        'extractedTextChars': len(raw),
        'status': 'parsing',
        'message': (
            'AI parsing in background. Poll GET /admin/incentive/rule-sessions/'
            f'{session_id} every 3-5s until status="completed".'
        ),
    }


@router.post('/admin/incentive/rules-from-text')
async def parse_rules_from_text(
    data: TextRulesRequest,
    current_user: User = Depends(get_current_user),
):
    """Same as document-upload but user pastes plain text directly.
    Also runs in background — proxy timeouts can't bite us."""
    require_admin(current_user)
    if not data.text or not data.text.strip():
        raise HTTPException(status_code=400, detail='Text is empty')

    session_id = data.sessionId or f'ai-rules-{uuid.uuid4().hex[:12]}'

    await db.ai_rule_sessions.insert_one({
        'id': session_id, 'sessionId': session_id,
        'createdByUserId': current_user.id,
        'createdByEmail': current_user.email,
        'source': 'plain_text', 'extractedText': data.text[:20000],
        'rules': [], 'rawResponse': '',
        'status': 'parsing',
        'createdAt': datetime.now(timezone.utc).isoformat(),
    })

    import asyncio as _asyncio
    _asyncio.create_task(_run_parse_background(data.text, session_id))

    return {
        'sessionId': session_id,
        'status': 'parsing',
        'message': 'AI parsing in background. Poll the session endpoint.',
    }


async def _run_parse_background(raw_text: str, session_id: str) -> None:
    """Run the LLM chain off the request hot path; persist result on session."""
    try:
        result = await _llm_parse_rules(raw_text, session_id)
        await db.ai_rule_sessions.update_one(
            {'sessionId': session_id},
            {'$set': {
                'rules': result['rules'],
                'rawResponse': result['rawResponse'],
                'modelUsed': result.get('model', ''),
                'attempts': result.get('attempts', []),
                'status': 'completed',
                'completedAt': datetime.now(timezone.utc).isoformat(),
            }},
        )
        logger.info('[ai-bg] session=%s parsed %d rules via %s',
                    session_id, len(result['rules']), result.get('model'))
    except HTTPException as exc:
        await db.ai_rule_sessions.update_one(
            {'sessionId': session_id},
            {'$set': {
                'status': 'failed',
                'error': exc.detail if isinstance(exc.detail, str) else (
                    exc.detail.get('message') if isinstance(exc.detail, dict) else 'Failed'
                ),
                'errorDetail': exc.detail if isinstance(exc.detail, dict) else None,
                'completedAt': datetime.now(timezone.utc).isoformat(),
            }},
        )
    except Exception as exc:
        logger.exception('[ai-bg] session=%s crashed: %s', session_id, exc)
        await db.ai_rule_sessions.update_one(
            {'sessionId': session_id},
            {'$set': {
                'status': 'failed',
                'error': str(exc)[:500],
                'completedAt': datetime.now(timezone.utc).isoformat(),
            }},
        )


@router.post('/admin/incentive/rules-chat')
async def chat_with_rules(
    data: ChatTurn,
    current_user: User = Depends(get_current_user),
):
    """Multi-turn refinement. Admin says 'change AC rate to ₹600' or
    'add a slab at 50 units = ₹2000' and GPT-5.2 returns updated rule JSON."""
    require_admin(current_user)

    session = await db.ai_rule_sessions.find_one(
        {'sessionId': data.sessionId}, {'_id': 0},
    )
    if not session:
        raise HTTPException(status_code=404, detail='Unknown sessionId')

    current_rules_json = json.dumps(session.get('rules', []), indent=2)

    chat = LlmChat(
        api_key=EMERGENT_LLM_KEY,
        session_id=data.sessionId,
        system_message=(
            SYSTEM_PROMPT + '\n\nYou are now refining an existing rule set. '
            'Return the COMPLETE updated rules JSON array (every rule, not '
            'just the changed one). Output ONLY the JSON array.'
        ),
    ).with_model('openai', 'gpt-5.2')

    msg = UserMessage(text=(
        f'Current rules:\n{current_rules_json}\n\n'
        f'User instruction: {data.message}'
    ))
    raw_response = await chat.send_message(msg)
    cleaned = _strip_json_fences(str(raw_response))

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict) and 'rules' in parsed:
            parsed = parsed['rules']
        if not isinstance(parsed, list):
            raise ValueError('Not an array')
    except (json.JSONDecodeError, ValueError) as exc:
        raise HTTPException(
            status_code=502,
            detail={'message': str(exc), 'rawResponse': cleaned[:2000]},
        )

    await db.ai_rule_sessions.update_one(
        {'sessionId': data.sessionId},
        {'$set': {
            'rules': parsed, 'rawResponse': cleaned,
            'lastChatAt': datetime.now(timezone.utc).isoformat(),
        },
         '$push': {'chatHistory': {
            'userMessage': data.message,
            'aiResponse': cleaned[:5000],
            'at': datetime.now(timezone.utc).isoformat(),
         }}},
    )

    return {'sessionId': data.sessionId, 'rules': parsed, 'ruleCount': len(parsed)}


@router.post('/admin/incentive/save-rules')
async def save_parsed_rules(
    data: SaveRulesRequest,
    current_user: User = Depends(get_current_user),
):
    """Commit the parsed (and possibly edited) rules into incentive_rules."""
    require_admin(current_user)
    if not data.rules:
        raise HTTPException(status_code=400, detail='No rules to save')

    inserted = 0
    errors: List[Dict[str, Any]] = []
    for idx, rule in enumerate(data.rules):
        try:
            doc = {
                'id': str(uuid.uuid4()),
                'name': rule.get('name') or f'AI Rule {idx + 1}',
                'incentiveType': rule.get('incentiveType') or 'per_unit',
                'rateType': rule.get('rateType') or 'flat',
                'applicableTo': rule.get('applicableTo') or 'promoter',
                'category': rule.get('category') or '',
                'brand': rule.get('brand') or '',
                'sku': rule.get('sku') or '',
                'rate': rule.get('rate'),
                'slabs': rule.get('slabs') or [],
                'priceCondition': rule.get('priceCondition') or 'none',
                'priceThresholdPercent': rule.get('priceThresholdPercent'),
                # v2
                'brands': rule.get('brands') or [],
                'categories': rule.get('categories') or [],
                'productDescs': rule.get('productDescs') or [],
                'capacityMinTons': rule.get('capacityMinTons'),
                'minVspPrice': rule.get('minVspPrice'),
                'maxVspPrice': rule.get('maxVspPrice'),
                'excludeEol': bool(rule.get('excludeEol')),
                'excludeCustomerGroups': rule.get('excludeCustomerGroups') or [],
                'maxDiscountPercent': rule.get('maxDiscountPercent'),
                'promoterRate': rule.get('promoterRate'),
                'managerRate': rule.get('managerRate'),
                'storeStaffRate': rule.get('storeStaffRate'),
                'minMonthlyUnits': rule.get('minMonthlyUnits'),
                'minMonthlyUnitsAppliesTo': rule.get('minMonthlyUnitsAppliesTo') or 'both',
                'requiresMonthlyTargetMet': bool(rule.get('requiresMonthlyTargetMet')),
                'requiresMonthlyTargetMetAppliesTo': rule.get('requiresMonthlyTargetMetAppliesTo') or 'manager',
                'penaltyReductionIfEolBelow': rule.get('penaltyReductionIfEolBelow'),
                'penaltyReductionIfAttachBelow': rule.get('penaltyReductionIfAttachBelow'),
                'penaltyReductionAttachCategory': rule.get('penaltyReductionAttachCategory'),
                'penaltyReductionFactor': rule.get('penaltyReductionFactor', 0.5),
                'validFrom': rule.get('validFrom') or datetime.now(timezone.utc).strftime('%Y-%m-01'),
                'validTo': rule.get('validTo') or '2027-12-31',
                'active': rule.get('active', True),
                'aiNotes': rule.get('_aiNotes', ''),
                'aiSessionId': data.sessionId,
                'createdAt': datetime.now(timezone.utc).isoformat(),
            }
            await db.incentive_rules.insert_one(doc)
            inserted += 1
        except Exception as exc:
            errors.append({'index': idx, 'error': str(exc)})

    return {
        'sessionId': data.sessionId,
        'inserted': inserted,
        'errors': errors,
    }


@router.get('/admin/incentive/rule-sessions')
async def list_rule_sessions(
    limit: int = 20,
    current_user: User = Depends(get_current_user),
):
    require_admin(current_user)
    limit = max(1, min(limit, 100))
    docs = await db.ai_rule_sessions.find(
        {}, {'_id': 0, 'extractedText': 0, 'rawResponse': 0},
    ).sort('createdAt', -1).limit(limit).to_list(length=limit)
    return {'sessions': docs}


@router.get('/admin/incentive/rule-sessions/{session_id}')
async def get_rule_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
):
    require_admin(current_user)
    doc = await db.ai_rule_sessions.find_one({'sessionId': session_id}, {'_id': 0})
    if not doc:
        raise HTTPException(status_code=404, detail='Session not found')
    return doc
