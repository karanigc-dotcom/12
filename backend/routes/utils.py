"""Shared route utilities for date handling and query building."""
from datetime import datetime


def build_date_filter(start_str: str, end_str: str) -> dict:
    """Build a MongoDB date filter that handles ALL date storage formats.
    
    Uses $expr with $cond to normalize the date field to a comparable string,
    then does a simple string range comparison. This handles:
    - String: '2026-04-12'
    - BSON Date: ISODate('2026-04-12T00:00:00Z')
    - ISO string: '2026-04-12T10:30:00.000Z'
    """
    # Normalize expression: converts any date type to 'YYYY-MM-DD' string
    norm_expr = {
        '$cond': [
            {'$eq': [{'$type': '$date'}, 'date']},
            {'$dateToString': {'format': '%Y-%m-%d', 'date': '$date'}},
            {'$substrCP': [{'$ifNull': [{'$toString': '$date'}, '']}, 0, 10]}
        ]
    }
    return {'$expr': {
        '$and': [
            {'$gte': [norm_expr, start_str]},
            {'$lte': [norm_expr, end_str]}
        ]
    }}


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
