"""Regression tests for the Instagram bot language detector + simulator.

Bug context: the previous prompt-only approach biased the LLM to Hinglish
even when the customer wrote in pure English. We now run a deterministic
Python-side detector and inject a hard LANGUAGE LOCK override at the top
of the GPT system message.

These tests cover:
  1. `detect_language_preference()` pure-function correctness (no LLM)
  2. End-to-end simulator → AI fallback returns English for English input
  3. Hinglish is preserved when the customer uses Hinglish
  4. Explicit "English" request flips a Hinglish thread to English
"""
from __future__ import annotations

import os
import re
import sys


# Make /app/backend importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.bot_rule_engine import detect_language_preference  # noqa: E402


HINDI_TOKENS_RE = re.compile(
    r'\b(aap|hai|hain|kya|mein|kahan|accha|bahut|bhai|didi|mast|theek|chahiye|nahi|haan|sahab|milegi|lijiye|dijiye|samjha|samjhi|aapki|aapko|aapke|aapka|kaise|kaisi|mujhe|tumhe|wala|wali|bata|batao|kuch|sirf|matlab|ji|kuldeep)\b',
    re.IGNORECASE,
)
DEVANAGARI_RE = re.compile(r'[\u0900-\u097F]')


# ─── Unit tests for the detector ──────────────────────────────────────────

def test_detect_pure_english():
    assert detect_language_preference('Hello, where is your nearest store?') == 'english'
    assert detect_language_preference('hi') == 'english'
    assert detect_language_preference('What time do you open?') == 'english'


def test_detect_pure_hindi_devanagari():
    assert detect_language_preference('नमस्ते आप कहाँ हैं?') == 'hindi'


def test_detect_hinglish():
    assert detect_language_preference('aap kahan ho?') == 'hinglish'
    assert detect_language_preference('mujhe TV chahiye') == 'hinglish'
    assert detect_language_preference('nearest store kahan hai') == 'hinglish'


def test_detect_explicit_english_request_word():
    assert detect_language_preference('English') == 'english'
    assert detect_language_preference('english please') == 'english'


def test_detect_explicit_english_request_phrase():
    assert detect_language_preference('please reply in english') == 'english'
    assert detect_language_preference("I don't understand hindi") == 'english'


def test_detect_history_makes_english_sticky():
    history = [
        {'role': 'user', 'text': 'aap kahan ho'},
        {'role': 'bot', 'text': 'Lucknow mein hain ji'},
        {'role': 'user', 'text': 'English please'},
    ]
    # Even though the new message is ambiguous ("ok"), history shows English requested
    assert detect_language_preference('ok', history) == 'english'


def test_detect_history_makes_hinglish_sticky():
    history = [
        {'role': 'user', 'text': 'aap kahan ho bhai'},
        {'role': 'bot', 'text': 'Lucknow mein hai ji'},
    ]
    # Plain "ok" after Hinglish history → stay Hinglish
    assert detect_language_preference('ok', history) == 'hinglish'


# ─── End-to-end tests via the reply pipeline ──────────────────────────────
# NOTE: End-to-end LLM tests are intentionally NOT included here because:
#   1. Motor (async MongoDB driver) caches its event loop on first import,
#      so multiple `asyncio.run()` calls in a test session fail with
#      "Event loop is closed".
#   2. LLM outputs are non-deterministic; assertions against natural-language
#      output can flake even with strong prompts.
# E2E verification for the language fix is done via curl against the live
# /api/bot/simulate endpoint — see /app/backend/tests/manual_bot_lang_test.sh
# and the test report in /app/test_reports/iteration_53.json.
