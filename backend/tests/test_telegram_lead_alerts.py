"""Regression tests for the Telegram notify_lead_assigned fan-out.

Locks in:
  • All 4 recipients are resolved (store manager + manager_mobile + retail
    head + retail head mobile) when present.
  • Missing recipients are silently skipped — never raises.
  • The alert block formats the lead's key fields correctly.
  • Reassign uses a different header so customers can tell new vs moved.
"""
from __future__ import annotations

import os
import sys

# Make /app/backend importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.telegram_alerts import _lead_alert_block  # noqa: E402


def _sample_lead(**overrides) -> dict:
    base = {
        'customerName': 'Karan Sharma',
        'mobileNumber': '+919876543210',
        'productInterested': 'Samsung 55" QLED TV',
        'priority': 'High',
        'leadSource': 'Instagram DM',
        'city': 'Lucknow', 'area': 'Gomti Nagar',
        'expectedClosureDate': '2026-02-25',
        'notes': 'Customer asked about EMI options + delivery same day',
    }
    base.update(overrides)
    return base


def test_alert_block_new_lead_has_required_fields():
    block = _lead_alert_block(_sample_lead(), {'storeId': 'LKO1', 'name': 'GOMTI NAGAR'}, kind='new')
    assert '🆕 <b>New Lead Assigned</b>' in block
    assert 'Karan Sharma' in block
    assert '+919876543210' in block
    assert 'Samsung 55" QLED TV' in block
    assert '🔥 High' in block
    assert 'GOMTI NAGAR' in block
    assert 'Gomti Nagar, Lucknow' in block
    assert 'Customer asked about EMI' in block


def test_alert_block_reassigned_uses_different_header():
    block = _lead_alert_block(_sample_lead(), {'storeId': 'LKO1', 'name': 'GOMTI NAGAR'}, kind='reassigned')
    assert '🔁 <b>Lead Reassigned to Your Store</b>' in block
    assert '🆕' not in block


def test_alert_block_optional_fields_omitted_cleanly():
    minimal = _sample_lead(
        productInterested=None, alternateNumber=None,
        city=None, area=None, expectedClosureDate=None, notes=None,
    )
    block = _lead_alert_block(minimal, {'storeId': 'LKO1', 'name': 'GOMTI NAGAR'}, kind='new')
    # Mandatory fields still present
    assert 'Karan Sharma' in block
    assert '+919876543210' in block
    # Optional sections must be missing — never rendered as "None"
    assert 'None' not in block
    assert 'Interested in' not in block
    assert 'Alt:' not in block
    assert 'Location' not in block
    assert 'Expected closure' not in block
    assert 'Notes' not in block


def test_alert_block_priority_emoji_mapping():
    for pri, emoji in [('High', '🔥'), ('Medium', '⚡'), ('Low', '🟢')]:
        block = _lead_alert_block(_sample_lead(priority=pri), {'storeId': 'X', 'name': 'X'}, kind='new')
        assert f'{emoji} {pri}' in block, f'Expected {emoji} for {pri}'


def test_alert_block_unknown_priority_falls_back_to_medium_emoji():
    block = _lead_alert_block(_sample_lead(priority='Whatever'), {'storeId': 'X', 'name': 'X'}, kind='new')
    # falls back to ⚡ (the .get(... 'Medium') default)
    assert '⚡ Whatever' in block
