"""AI Retail Assistant — natural language queries over retail operations data."""
from fastapi import APIRouter, HTTPException, Depends
from datetime import datetime, timezone, timedelta
from pydantic import BaseModel
from typing import Optional
import uuid
import logging
import json
import os
from dotenv import load_dotenv

load_dotenv()

from emergentintegrations.llm.chat import LlmChat, UserMessage
from core.security import User, get_current_user
from core.database import db
from core.config import MAX_PAGE_SIZE

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ai", tags=["AI Assistant"])

EMERGENT_LLM_KEY = os.environ.get('EMERGENT_LLM_KEY', '')
IST_OFFSET = timedelta(hours=5, minutes=30)

ALLOWED_ROLES = ['admin', 'head', 'head_mobile', 'head_marketing', 'head_accounts', 'power_user']

SYSTEM_PROMPT = """You are an AI retail operations analyst for VALUE PLUS retail chain.
Your job is to interpret natural language questions about retail data and return a structured JSON response.

You MUST return ONLY valid JSON with this exact structure:
{
  "intent": "one of: task_compliance | mobile_audit_failure | promoter_absence | store_visit_status | sales_summary | promoter_incentive | general_query",
  "filters": {
    "date_from": "YYYY-MM-DD or null",
    "date_to": "YYYY-MM-DD or null",
    "store_id": "string or null",
    "brand": "string or null",
    "category": "string or null"
  },
  "description": "Brief description of what you understood the user is asking"
}

Today's date is {today}. Use IST timezone.
If the user asks about "today", use today's date. "Yesterday" = yesterday. "This month" = current month range.
If no date is specified, default to last 7 days.
Return ONLY the JSON, no other text."""


class ChatRequest(BaseModel):
    question: str
    sessionId: Optional[str] = None


async def get_store_filter(user: User):
    """Get store IDs the user can access based on their role."""
    if user.role == 'admin':
        return None  # All stores
    elif user.role == 'power_user':
        head_ids = user.assignedRetailHeads or []
        stores = await db.stores.find({'retailHeadId': {'$in': head_ids}}, {'_id': 0, 'storeId': 1}).to_list(MAX_PAGE_SIZE)
        return [s['storeId'] for s in stores]
    else:  # head types
        return user.assignedStores or []


def _build_date_range(filters: dict) -> tuple[str, str]:
    """Extract and default date range from filters."""
    date_from = filters.get('date_from') or (datetime.now(timezone.utc) + IST_OFFSET - timedelta(days=7)).strftime('%Y-%m-%d')
    date_to = filters.get('date_to') or (datetime.now(timezone.utc) + IST_OFFSET).strftime('%Y-%m-%d')
    return date_from, date_to


def _build_base_query(date_from: str, date_to: str, store_ids: list, filters: dict) -> dict:
    """Build the common MongoDB query with date range and store filters."""
    query = {'date': {'$gte': date_from, '$lte': date_to}}
    if store_ids is not None:
        query['storeId'] = {'$in': store_ids}
    if filters.get('store_id'):
        query['storeId'] = filters['store_id']
    return query


async def _handle_task_compliance(base_query: dict) -> dict:
    total = await db.submissions.count_documents(base_query)
    approved = await db.submissions.count_documents({**base_query, 'status': 'approved'})
    rejected = await db.submissions.count_documents({**base_query, 'status': 'rejected'})
    pending = await db.submissions.count_documents({**base_query, 'status': 'pending'})
    pipeline = [{'$match': base_query}, {'$group': {'_id': '$storeName', 'total': {'$sum': 1},
                 'approved': {'$sum': {'$cond': [{'$eq': ['$status', 'approved']}, 1, 0]}}}},
                {'$sort': {'approved': 1}}, {'$limit': 10}]
    store_data = await db.submissions.aggregate(pipeline).to_list(10)
    return {
        'summary': f"{total} submissions: {approved} approved, {rejected} rejected, {pending} pending",
        'data': {'total': total, 'approved': approved, 'rejected': rejected, 'pending': pending,
                 'complianceRate': f"{round(approved/total*100)}%" if total else "0%"},
        'storeBreakdown': [{'store': s['_id'] or 'Unknown', 'total': s['total'], 'approved': s['approved']} for s in store_data],
    }


async def _handle_mobile_audit(date_from: str, date_to: str, store_ids: list) -> dict:
    audit_query = {'date': {'$gte': date_from, '$lte': date_to}}
    if store_ids is not None:
        audit_query['storeId'] = {'$in': store_ids}
    failed = await db.failed_audit_resolutions.find(
        {**audit_query, 'status': {'$in': ['pending', 'resolution_submitted']}},
        {'_id': 0, 'storeName': 1, 'expectedSerial': 1, 'modelName': 1, 'status': 1, 'auditDate': 1}
    ).limit(20).to_list(20)
    total_failed = await db.failed_audit_resolutions.count_documents(
        {**audit_query, 'status': {'$in': ['pending', 'resolution_submitted']}})
    return {'summary': f"{total_failed} unresolved failed audits in the period", 'data': failed}


async def _handle_promoter_absence(base_query: dict, filters: dict, store_ids: list, date_from: str, date_to: str) -> dict:
    att_query = {'date': {'$gte': date_from, '$lte': date_to}, 'present': False, 'weekOff': {'$ne': True}}
    if store_ids is not None:
        att_query['storeId'] = {'$in': store_ids}
    if filters.get('brand'):
        att_query['brand'] = filters['brand']
    absent_count = await db.promoter_attendance.count_documents(att_query)
    pipeline = [{'$match': att_query}, {'$group': {'_id': {'name': '$promoterName', 'store': '$storeName'},
                 'absentDays': {'$sum': 1}}}, {'$sort': {'absentDays': -1}}, {'$limit': 15}]
    top_absent = await db.promoter_attendance.aggregate(pipeline).to_list(15)
    return {
        'summary': f"{absent_count} absence records in the period",
        'data': [{'promoter': a['_id']['name'], 'store': a['_id']['store'], 'absentDays': a['absentDays']} for a in top_absent],
    }


async def _handle_store_visit(date_from: str, date_to: str, store_ids: list) -> dict:
    visit_query = {'date': {'$gte': date_from, '$lte': date_to}, 'status': 'completed'}
    if store_ids is not None:
        visit_query['storeId'] = {'$in': store_ids}
    visits = await db.store_visits.find(visit_query, {'_id': 0, 'storeName': 1, 'retailHeadEmail': 1,
            'date': 1, 'averageRating': 1, 'timeSpentMinutes': 1}).sort('date', -1).limit(20).to_list(20)
    total = await db.store_visits.count_documents(visit_query)
    all_stores = await db.stores.find({'storeId': {'$in': store_ids}} if store_ids else {}, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(MAX_PAGE_SIZE)
    visited_ids = set()
    for v in await db.store_visits.find(visit_query, {'_id': 0, 'storeId': 1}).to_list(1000):
        visited_ids.add(v['storeId'])
    not_visited = [s['name'] for s in all_stores if s['storeId'] not in visited_ids]
    return {
        'summary': f"{total} visits completed. {len(not_visited)} stores not visited.",
        'data': visits,
        'notVisited': not_visited[:20],
    }


async def _handle_sales_summary(date_from: str, date_to: str, store_ids: list, filters: dict) -> dict:
    sales_query = {'billDate': {'$gte': date_from, '$lte': date_to}, 'billStatus': 'Active'}
    if store_ids is not None:
        sales_query['storeId'] = {'$in': store_ids}
    if filters.get('brand'):
        sales_query['brand'] = filters['brand']
    if filters.get('category'):
        sales_query['category'] = filters['category']
    pipeline = [{'$match': sales_query}, {'$group': {'_id': None, 'totalQty': {'$sum': '$quantity'},
                 'totalValue': {'$sum': '$salesValue'}, 'billCount': {'$sum': 1}}}]
    agg = await db.sales_transactions.aggregate(pipeline).to_list(1)
    totals = agg[0] if agg else {'totalQty': 0, 'totalValue': 0, 'billCount': 0}
    cat_pipeline = [{'$match': sales_query}, {'$group': {'_id': '$category', 'qty': {'$sum': '$quantity'},
                     'value': {'$sum': '$salesValue'}}}, {'$sort': {'value': -1}}]
    cat_data = await db.sales_transactions.aggregate(cat_pipeline).to_list(20)
    return {
        'summary': f"{totals['billCount']} bills, {round(totals['totalQty'])} units, \u20b9{round(totals['totalValue']):,} sales value",
        'data': {'totalBills': totals['billCount'], 'totalQty': round(totals['totalQty']),
                 'totalValue': round(totals['totalValue'])},
        'categoryBreakdown': [{'category': c['_id'] or 'Unknown', 'qty': round(c['qty']), 'value': round(c['value'])} for c in cat_data],
    }


async def _handle_promoter_incentive(date_from: str, store_ids: list) -> dict:
    month = date_from[:7] if date_from else (datetime.now(timezone.utc) + IST_OFFSET).strftime('%Y-%m')
    inc_query = {'month': month}
    if store_ids is not None:
        inc_query['storeId'] = {'$in': store_ids}
    incentives = await db.promoter_monthly_incentives.find(inc_query, {'_id': 0, 'promoterName': 1, 'storeName': 1,
            'totalIncentive': 1, 'finalAmount': 1, 'status': 1, 'roleType': 1}).sort('finalAmount', -1).limit(20).to_list(20)
    total_payout = sum(i.get('finalAmount', 0) for i in incentives)
    return {
        'summary': f"{len(incentives)} incentive records for {month}, total \u20b9{round(total_payout):,}",
        'data': incentives,
    }


INTENT_HANDLERS = {
    'task_compliance': lambda bq, df, dt, si, f: _handle_task_compliance(bq),
    'mobile_audit_failure': lambda bq, df, dt, si, f: _handle_mobile_audit(df, dt, si),
    'promoter_absence': lambda bq, df, dt, si, f: _handle_promoter_absence(bq, f, si, df, dt),
    'store_visit_status': lambda bq, df, dt, si, f: _handle_store_visit(df, dt, si),
    'sales_summary': lambda bq, df, dt, si, f: _handle_sales_summary(df, dt, si, f),
    'promoter_incentive': lambda bq, df, dt, si, f: _handle_promoter_incentive(df, si),
}


async def execute_intent(intent: str, filters: dict, store_ids: list):
    """Execute the detected intent against MongoDB."""
    date_from, date_to = _build_date_range(filters)
    base_query = _build_base_query(date_from, date_to, store_ids, filters)
    results = {'intent': intent, 'dateRange': f"{date_from} to {date_to}"}

    handler = INTENT_HANDLERS.get(intent)
    if handler:
        results.update(await handler(base_query, date_from, date_to, store_ids, filters))
    else:
        results['summary'] = "I can help with: task compliance, mobile audit failures, promoter absence, store visits, sales summary, and promoter incentives."
        results['data'] = None

    return results


@router.post('/chat')
async def ai_chat(req: ChatRequest, current_user: User = Depends(get_current_user)):
    """AI-powered natural language query over retail data."""
    if current_user.role not in ALLOWED_ROLES:
        raise HTTPException(status_code=403, detail='AI Assistant is available for Admin, Retail Heads, and Power Users')

    ist_now = datetime.now(timezone.utc) + IST_OFFSET
    today = ist_now.strftime('%Y-%m-%d')
    session_id = req.sessionId or f"ai_{current_user.id}_{uuid.uuid4().hex[:8]}"

    # Step 1: Use AI to interpret the question
    try:
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"intent_{session_id}",
            system_message=SYSTEM_PROMPT.replace('{today}', today)
        ).with_model("openai", "gpt-4o")

        intent_response = await chat.send_message(UserMessage(text=req.question))

        # Parse the JSON intent
        clean = intent_response.strip()
        if clean.startswith('```'):
            clean = clean.split('\n', 1)[1].rsplit('```', 1)[0]
        parsed = json.loads(clean)
        intent = parsed.get('intent', 'general_query')
        filters = parsed.get('filters', {})
        description = parsed.get('description', '')

    except json.JSONDecodeError:
        intent = 'general_query'
        filters = {}
        description = 'Could not parse intent'
    except Exception as e:
        logger.error(f"AI intent error: {e}")
        intent = 'general_query'
        filters = {}
        description = str(e)

    # Step 2: Get store access filter
    store_ids = await get_store_filter(current_user)

    # Step 3: Execute query
    query_results = await execute_intent(intent, filters, store_ids)

    # Step 4: Generate human-friendly response with AI
    try:
        response_chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"response_{session_id}",
            system_message="You are a retail operations analyst. Given query results, provide a clear summary with key insights and recommended actions. Be concise. Use bullet points. Format numbers with commas and ₹ for currency."
        ).with_model("openai", "gpt-4o")

        final_response = await response_chat.send_message(
            UserMessage(text=f"Question: {req.question}\n\nData Results:\n{json.dumps(query_results, default=str)}\n\nProvide a summary, key insights, and recommended actions.")
        )
    except Exception as e:
        logger.error(f"AI response error: {e}")
        final_response = query_results.get('summary', 'Unable to generate response')

    # Step 5: Store chat log
    log_entry = {
        'id': str(uuid.uuid4()),
        'userId': current_user.id,
        'userEmail': current_user.email,
        'userRole': current_user.role,
        'question': req.question,
        'intent': intent,
        'filters': filters,
        'description': description,
        'response': final_response,
        'queryResults': query_results,
        'sessionId': session_id,
        'timestamp': datetime.now(timezone.utc).isoformat(),
    }
    await db.ai_chat_logs.insert_one(log_entry)

    return {
        'response': final_response,
        'intent': intent,
        'description': description,
        'data': query_results,
        'sessionId': session_id,
    }


@router.get('/history')
async def get_chat_history(limit: int = 20, current_user: User = Depends(get_current_user)):
    """Get user's chat history."""
    if current_user.role not in ALLOWED_ROLES:
        raise HTTPException(status_code=403, detail='Access denied')
    logs = await db.ai_chat_logs.find(
        {'userId': current_user.id}, {'_id': 0}
    ).sort('timestamp', -1).limit(limit).to_list(limit)
    return logs
