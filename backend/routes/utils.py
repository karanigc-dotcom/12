"""Shared route utilities for date handling and query building."""
from datetime import datetime


def build_date_filter(start_str: str, end_str: str) -> dict:
    """Build a MongoDB date filter that handles both string and BSON Date formats.
    
    Uses $or with:
    1. Simple string comparison (index-friendly, fast for string dates)
    2. BSON Date range comparison (for datetime objects)
    """
    from datetime import datetime
    start_dt = datetime.strptime(start_str, '%Y-%m-%d')
    end_dt = datetime.strptime(end_str, '%Y-%m-%d').replace(hour=23, minute=59, second=59)

    if start_str == end_str:
        return {'$or': [
            {'date': start_str},
            {'date': {'$gte': start_dt, '$lte': end_dt}},
        ]}
    return {'$or': [
        {'date': {'$gte': start_str, '$lte': end_str}},
        {'date': {'$gte': start_dt, '$lte': end_dt}},
    ]}


def normalize_date_expr() -> dict:
    """MongoDB aggregation expression to normalize date field to YYYY-MM-DD string."""
    return {
        '$cond': [
            {'$eq': [{'$type': '$date'}, 'date']},
            {'$dateToString': {'format': '%Y-%m-%d', 'date': '$date'}},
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
