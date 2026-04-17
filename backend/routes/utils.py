"""Shared route utilities for date handling and query building."""
from datetime import datetime


def build_date_filter(start_str: str, end_str: str) -> dict:
    """Build a MongoDB date filter using string comparison (index-friendly).

    All dates were migrated to YYYY-MM-DD strings in database.py startup,
    so BSON Date fallback is no longer needed.
    """
    if start_str == end_str:
        return {'date': start_str}
    return {'date': {'$gte': start_str, '$lte': end_str}}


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
