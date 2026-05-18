"""Regression tests for the bot auto-recovery classifier + thresholds.

Locks in the mapping of common error messages → recovery category so a
future refactor can't silently break which auto-action triggers (e.g. an
IG challenge accidentally classified as a SEND failure would let the bot
keep hammering Instagram instead of pausing).
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.instagram_bot import _classify_recovery  # noqa: E402


def test_classify_ig_challenge():
    assert _classify_recovery('Instagram triggered a security challenge — verify') == 'IG_CHALLENGE'
    assert _classify_recovery('IG challenge detected') == 'IG_CHALLENGE'
    assert _classify_recovery('checkpoint required') == 'IG_CHALLENGE'


def test_classify_session_expired():
    assert _classify_recovery('Instagram session expired — please re-login') == 'SESSION'
    assert _classify_recovery('User logged out — cookies invalid') == 'SESSION'
    assert _classify_recovery('cookie has expired') == 'SESSION'


def test_classify_wrong_url_is_session():
    """`wrong_url` (IG redirected away from /direct/t/{thread}) is the most
    common signature of an expired session. Must classify as SESSION so
    auto-recovery pauses + pings admins to re-import cookies."""
    assert _classify_recovery('wrong_url — IG redirected away from thread ABC123 to /direct/inbox/') == 'SESSION'
    assert _classify_recovery('wrong url detected') == 'SESSION'


def test_classify_browser():
    assert _classify_recovery('Chromium executable missing at /pw-browsers') == 'BROWSER'
    assert _classify_recovery('Playwright browser failed to launch') == 'BROWSER'
    assert _classify_recovery('browser failed to start') == 'BROWSER'


def test_classify_rate_limit():
    assert _classify_recovery('Rate limited by IG (429)') == 'RATE_LIMIT'
    assert _classify_recovery('Hit per-hour rate limit') == 'RATE_LIMIT'


def test_classify_send():
    assert _classify_recovery('Send failed @user123 — send button not reachable') == 'SEND'
    assert _classify_recovery('[CATCHUP] Send failed @navindarling') == 'SEND'
    assert _classify_recovery('send_button never appeared') == 'SEND'


def test_classify_other_does_not_misroute():
    # Generic / unknown errors must NOT be classified as an actionable
    # category — otherwise auto-recovery would fire spurious pauses.
    assert _classify_recovery('disk full') == 'OTHER'
    assert _classify_recovery('json parse error') == 'OTHER'
    assert _classify_recovery('') == 'OTHER'


def test_classify_priority_order():
    # If multiple keywords appear, IG_CHALLENGE wins over SESSION (more
    # urgent — bot must pause immediately, not just re-import cookies).
    assert _classify_recovery('checkpoint detected — please verify; session may be invalid') == 'IG_CHALLENGE'
