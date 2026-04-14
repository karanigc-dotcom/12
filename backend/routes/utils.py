"""Shared route utilities for date handling and query building."""
from datetime import datetime


def build_date_filter(start_str: str, end_str: str) -> dict:
    """Build a MongoDB date filter that matches string dates, BSON Date objects,
    and ISO datetime strings (e.g. '2026-04-12T10:30:00Z').
    
    Handles production data where date field may be any of:
    - String: '2026-04-12'
    - BSON Date: ISODate('2026-04-12T00:00:00Z')
    - ISO string: '2026-04-12T10:30:00.000Z'
    """
    start_dt = datetime.strptime(start_str, '%Y-%m-%d')
    end_dt = datetime.strptime(end_str, '%Y-%m-%d').replace(hour=23, minute=59, second=59)
    # ISO string with T suffix for datetime strings
    start_iso = start_str + 'T00:00:00'
    end_iso = end_str + 'T23:59:59'
    return {'$or': [
        # Match plain date strings: '2026-04-12'
        {'date': {'$gte': start_str, '$lte': end_str}},
        # Match BSON Date objects
        {'date': {'$gte': start_dt, '$lte': end_dt}},
        # Match ISO datetime strings: '2026-04-12T...'
        {'date': {'$gte': start_iso, '$lte': end_iso + 'Z'}},
    ]}


def normalize_date_expr() -> dict:
    """MongoDB aggregation expression to normalize date field to YYYY-MM-DD string,
    regardless of whether it's stored as a string or BSON Date."""
    return {
        '$cond': [
            {'$eq': [{'$type': '$date'}, 'date']},
            {'$dateToString': {'format': '%Y-%m-%d', 'date': '$date'}},
            # For strings, extract first 10 chars (YYYY-MM-DD)
            {'$substrCP': [{'$ifNull': [{'$toString': '$date'}, '']}, 0, 10]}
        ]
    }


def normalize_date_value(doc_date) -> str:
    """Normalize a date value from a document to YYYY-MM-DD string."""
    if isinstance(doc_date, datetime):
        return doc_date.strftime('%Y-%m-%d')
    if hasattr(doc_date, 'strftime'):
        return doc_date.strftime('%Y-%m-%d')
    s = str(doc_date) if doc_date else ''
    return s[:10]
