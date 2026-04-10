"""Shared route utilities for date handling and query building."""
from datetime import datetime


def build_date_filter(start_str: str, end_str: str) -> dict:
    """Build a MongoDB date filter that matches BOTH string dates and BSON Date objects.
    Production data may have date stored as either type due to historical migrations."""
    start_dt = datetime.strptime(start_str, '%Y-%m-%d')
    end_dt = datetime.strptime(end_str, '%Y-%m-%d').replace(hour=23, minute=59, second=59)
    return {'$or': [
        {'date': {'$gte': start_str, '$lte': end_str}},
        {'date': {'$gte': start_dt, '$lte': end_dt}},
    ]}


def normalize_date_expr():
    """MongoDB aggregation expression to normalize date field to YYYY-MM-DD string,
    regardless of whether it's stored as a string or BSON Date."""
    return {
        '$cond': [
            {'$eq': [{'$type': '$date'}, 'date']},
            {'$dateToString': {'format': '%Y-%m-%d', 'date': '$date'}},
            '$date'
        ]
    }


def normalize_date_value(doc_date) -> str:
    """Normalize a date value from a document to YYYY-MM-DD string."""
    if isinstance(doc_date, datetime):
        return doc_date.strftime('%Y-%m-%d')
    if hasattr(doc_date, 'strftime'):
        return doc_date.strftime('%Y-%m-%d')
    return str(doc_date)[:10] if doc_date else ''
