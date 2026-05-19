"""Regression tests for the 26 May 2026 production bugs:

  1. Maps URL bubble dropped → bubble 1 must have a label prefix so IG
     doesn't filter the bare URL as spam.
  2. Live loop re-asked "kaunsi city me ho" after concierge handoff was
     already delivered → live loop must (a) pass conversation_history
     so the matcher sees earlier city mentions, and (b) short-circuit
     closed threads with a `handoff_reack` reply.
"""
from __future__ import annotations

import asyncio
import uuid

from services.bot_rule_engine import (
    _build_concierge_handoff_messages,
    _build_handoff_reack_reply,
)


def _async_test(coro):
    return asyncio.get_event_loop().run_until_complete(coro()) if asyncio.get_event_loop().is_closed() is False else asyncio.run(coro())


# ─── Bug 1: Maps URL bubble must have a label prefix ─────────────────────

def test_handoff_bubble_1_has_label_prefix_not_bare_url():
    """The first bubble of the 3-message concierge handoff MUST start with
    a label line (e.g. '📍 Store location') above the URL. IG's spam
    filter silently drops messages that contain only a URL, which left
    customers in Meerut seeing prose referencing 'location upar share kar
    diya hai' with NO actual Maps card above (reported 26 May)."""
    matched = {
        'name': 'VPlus Meerut Chipi Tank',
        'city': 'Meerut', 'state': 'Uttar Pradesh',
        'mapsLink': 'https://maps.app.goo.gl/abc123',
    }
    mc = {'mobile': '9311488929', 'name': 'manager', 'whatsappLink': 'https://wa.me/919311488929'}
    msgs = _build_concierge_handoff_messages(matched, mc, 'hinglish', 'someuser')
    assert isinstance(msgs, list)
    assert len(msgs) == 3
    # Bubble 1 must NOT start with 'http' — it must have a label first.
    assert not msgs[0].lstrip().startswith('http'), (
        f'bubble 1 starts with bare URL — IG will filter it. Got: {msgs[0][:60]!r}'
    )
    # The URL itself must still be present so IG renders the Maps card.
    assert 'maps.app.goo.gl/abc123' in msgs[0]
    # Sanity: the URL is on its own line so IG's link-preview engine
    # finds it cleanly.
    assert '\n' in msgs[0]


def test_handoff_bubble_1_label_works_for_all_languages():
    """Label prefix must be language-agnostic (works whether the customer
    chats in Hindi, English, or Hinglish — the label is just visual)."""
    matched = {
        'name': 'VPlus Lucknow Hazratganj',
        'city': 'Lucknow', 'state': 'Uttar Pradesh',
        'mapsLink': 'https://maps.app.goo.gl/lkn',
    }
    mc = {'mobile': '9111111111', 'name': 'manager', 'whatsappLink': 'https://wa.me/919111111111'}
    for lang in ('hindi', 'english', 'hinglish'):
        msgs = _build_concierge_handoff_messages(matched, mc, lang, 'u')
        assert len(msgs) == 3
        assert not msgs[0].lstrip().startswith('http'), f'lang={lang} bubble 1 bare URL'
        assert 'maps.app.goo.gl/lkn' in msgs[0]


# ─── Bug 2: handoff_reack reply ──────────────────────────────────────────

def test_handoff_reack_is_short_and_does_not_ask_for_city():
    """The re-ack must NOT contain a 'which city' question — that was
    exactly the bug. It should point the customer back to manager
    touchpoints already shared, in 1-2 sentences."""
    async def run():
        return await _build_handoff_reack_reply(
            'Career ki ac chahiye',
            conversation_history=[
                {'role': 'user', 'text': 'Mujhe Ac chahiye'},
                {'role': 'user', 'text': 'Main meerut hu'},
                {'role': 'bot', 'text': 'Concierge handoff already done'},
                {'role': 'user', 'text': 'Career ki ac chahiye'},
            ],
            customer_name='someuser',
        )
    reply = _async_test(run)
    assert isinstance(reply, dict)
    assert reply.get('source') == 'handoff_reack'
    response = reply.get('response', '').lower()
    # Must NOT re-ask for city or list states
    forbidden = ('kaunsi city', 'which city', 'kaunsa shahar', 'uttar pradesh', 'uttarakhand', 'rajasthan')
    for f in forbidden:
        assert f not in response, f'handoff re-ack should NOT contain {f!r}; got: {response[:200]}'
    # Must reference the already-shared touchpoints
    has_pointer = any(s in response for s in ('whatsapp', 'call', 'manager'))
    assert has_pointer, f'handoff re-ack must point to manager touchpoints; got: {response[:200]}'
    # Should be short (1-3 sentences)
    assert len(reply['response']) < 400, f're-ack too long ({len(reply["response"])} chars)'


def test_handoff_reack_language_mirrors_customer():
    """Customer chatting in Hinglish should get Hinglish re-ack; English
    chat should get English re-ack. Language mirroring is critical for
    perceived professionalism."""
    async def english_run():
        return await _build_handoff_reack_reply(
            'Got it, will message manager directly',
            conversation_history=[
                {'role': 'user', 'text': 'Where is your closest showroom please?'},
                {'role': 'user', 'text': 'Got it, will message manager directly'},
            ],
            customer_name='john',
        )
    r_en = _async_test(english_run)
    # English-mirroring should produce English text — at minimum the
    # presence of 'the' or 'has been' confirms we're in English mode.
    assert any(tok in r_en['response'].lower() for tok in ('the store', 'has been', 'please use')), \
        f'expected English reply; got: {r_en["response"]}'


# ─── Combined: re-ack source flag drives live-loop silence ──────────────

def test_handoff_reack_source_tag_for_live_loop_silence_detection():
    """The live loop reads `source` from past `ig_thread_replies` entries
    to decide whether the bot has ALREADY re-acked this thread. Tag must
    be `handoff_reack` (this is what the live loop searches for).
    """
    async def run():
        return await _build_handoff_reack_reply('anything', None, '')
    r = _async_test(run)
    assert r.get('source') == 'handoff_reack', \
        f'live loop matches on source=="handoff_reack"; got {r.get("source")!r}'
