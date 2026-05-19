"""Regression tests for `detect_language_preference` — pins behaviour
for pure-English customer DMs that were incorrectly Hinglish-detected
because `"the"` was in HINDI_HINGLISH_TOKENS (fixed 26 Feb 2026).
"""
from __future__ import annotations

import pytest

from services.bot_rule_engine import (
    HINDI_HINGLISH_TOKENS,
    detect_language_preference,
)


# ─── The actual fix: `"the"` must NOT be in the Hinglish trigger set ─────

def test_the_is_not_in_hinglish_token_set():
    """The English article 'the' was a long-standing false-positive in
    HINDI_HINGLISH_TOKENS, causing every English DM with "the" to flip
    to Hinglish mode. This test is a perma-pin that it stays removed."""
    assert 'the' not in HINDI_HINGLISH_TOKENS, (
        "'the' is a high-frequency English article and must NEVER be a "
        "Hinglish trigger. Devanagari 'थे' is already auto-detected."
    )


# ─── Common English DMs that previously mis-detected as Hinglish ─────────

@pytest.mark.parametrize('msg', [
    'Where is the store?',
    'Can you tell me the location of your Lucknow showroom?',
    'What is the warranty on the iPhone 15?',
    'Hi, do you have the Samsung 55 inch TV in stock?',
    'Please share the address of the nearest outlet',
    'Is the AC available right now?',
])
def test_english_dms_with_the_are_detected_as_english(msg):
    """Every one of these messages was Hinglish-tagged before the fix —
    the 'the' token alone tipped the scale. Customer then got a Hinglish
    reply ("aap kahan ho ji" instead of "where are you based"), which
    English-only customers found jarring.

    NOTE: queries with the word 'price' are INTENTIONALLY excluded — Indian
    Hinglish customers very commonly code-switch ("kya price hai?"), so we
    keep 'price' as a Hinglish trigger by design.
    """
    detected = detect_language_preference(msg, history=None)
    assert detected == 'english', (
        f'expected english for {msg!r}, got {detected!r}. The Hinglish '
        f"trigger set may have regressed."
    )


# ─── Mixed-case sanity — Hinglish DMs MUST still be detected correctly ──

@pytest.mark.parametrize('msg', [
    'Aap kahan se ho bhai?',
    'Mujhe AC chahiye bhai',
    'Kya price hai',
    'Main meerut hu',
    'Kitna discount milega',
    'Kal aaunga store par',
])
def test_hinglish_dms_still_detected_correctly(msg):
    """Sanity — removing 'the' must NOT have broken Hinglish detection.
    These are the canonical Hinglish patterns the bot must handle."""
    detected = detect_language_preference(msg, history=None)
    assert detected in ('hinglish', 'hindi'), (
        f'expected hindi/hinglish for {msg!r}, got {detected!r}'
    )


# ─── Devanagari fallback — pure Hindi still routes correctly ──────────────

@pytest.mark.parametrize('msg', [
    'मुझे एसी चाहिए',
    'क्या आप मेरठ में हैं?',
    'दुकान का पता बताइए',
])
def test_devanagari_messages_detected_as_hindi(msg):
    """Devanagari codepoint detection (the first rule in the function) is
    completely independent of the token set — must still work."""
    detected = detect_language_preference(msg, history=None)
    assert detected == 'hindi', f'expected hindi for {msg!r}, got {detected!r}'


# ─── History-driven fallback ─────────────────────────────────────────────

def test_history_with_only_english_keeps_english():
    """If a customer chats purely in English (current msg AND history),
    we MUST stay in English. Previously a stray "the" in history would
    flip the whole conversation to Hinglish."""
    detected = detect_language_preference(
        'Sounds good',
        history=[
            {'role': 'user', 'text': 'Where is the closest store?'},
            {'role': 'bot', 'text': 'We have outlets in Lucknow'},
            {'role': 'user', 'text': 'Could I have the phone number please?'},
        ],
    )
    assert detected == 'english'


def test_history_with_one_hinglish_msg_flips_to_hinglish():
    """Conversely — if the customer's FIRST message was Hinglish but they
    later switched to short English ("ok", "thanks"), we should still
    treat the thread as Hinglish (mirror their original language)."""
    detected = detect_language_preference(
        'ok thanks',
        history=[
            {'role': 'user', 'text': 'Aap kahan se ho bhai?'},
            {'role': 'bot', 'text': 'Lucknow se'},
            {'role': 'user', 'text': 'ok thanks'},
        ],
    )
    assert detected in ('hinglish', 'hindi')
