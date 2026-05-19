"""Regression tests for the Feb 23, 2026 production handoff fix:

Production user reported two issues:
  1. **Dialer bug** — clicking IG's auto-attached "Call" button on a
     bot-sent message dialed `//918448292233` (with a `//` prefix).
     Root cause: the wa.me URL was placed INLINE with the call number;
     IG's Android renderer mis-fired a `tel://` intent on tap and the
     dialer stripped letters, leaving the spurious `//` prefix.
  2. **Hidden link UX** — the Maps URL was buried inside a multi-line
     prose paragraph, making it easy to miss. Customer would have to
     long-press / hunt for the link.

Fix: when we have a matched store with BOTH `mapsLink` AND a manager
mobile, bypass the AI and send a 3-message handoff:

  • Msg 1 — Maps URL ALONE → IG renders a Maps preview card.
  • Msg 2 — friendly prose with manager name + '+91 XXXXX XXXXX'
    formatted phone (so IG attaches a correct phone-number card).
  • Msg 3 — wa.me URL ALONE → IG renders a WhatsApp link card.

Tests below pin all behaviour in place.
"""
import asyncio
from datetime import datetime

from services.bot_rule_engine import (
    _build_concierge_handoff_messages,
    generate_reply,
)
from services import bot_rule_engine
from services import instagram_bot as bot


def _async_test(coro_fn):
    loop = asyncio.get_event_loop() if not asyncio.get_event_loop().is_closed() else None
    if loop is None or loop.is_closed():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro_fn())


# ─── _build_concierge_handoff_messages ───────────────────────────────────

def test_handoff_returns_3_messages_when_all_fields_present():
    matched = {
        'storeId': 'BLA1', 'name': 'Ballia Sikandarpur', 'city': 'Ballia',
        'mapsLink': 'https://maps.app.goo.gl/abc123',
    }
    mc = {'name': 'Sarfaraz', 'mobile': '8448292233', 'whatsappLink': 'https://wa.me/918448292233'}
    msgs = _build_concierge_handoff_messages(matched, mc, 'hinglish', 'muhammad_samir')
    assert len(msgs) == 3
    # Bubble 1: Maps URL with a label prefix (NOT a bare URL — IG drops
    # bare-URL messages as spam. Reported in prod 26 May 2026.)
    assert 'https://maps.app.goo.gl/abc123' in msgs[0]
    assert not msgs[0].lstrip().startswith('http')
    assert msgs[2] == 'https://wa.me/918448292233'      # wa.me URL alone (still bare — IG treats wa.me specially)
    # Prose middle bubble: contains formatted phone, store name, manager name
    assert '+91 84482 92233' in msgs[1]
    assert 'Ballia Sikandarpur' in msgs[1]
    assert 'Sarfaraz' in msgs[1]
    # ⚠️ The wa.me URL must NOT be inline in the prose — that's the
    # whole point of splitting messages (the dialer-bug fix).
    assert 'wa.me' not in msgs[1]
    assert 'whatsapp.com' not in msgs[1].lower()


def test_handoff_returns_empty_list_when_maps_missing():
    """No Maps link → fall back to AI path (return empty list, caller chooses)."""
    matched = {'storeId': 'X', 'name': 'X', 'mapsLink': ''}
    mc = {'name': 'Mgr', 'mobile': '9876543210', 'whatsappLink': 'https://wa.me/919876543210'}
    msgs = _build_concierge_handoff_messages(matched, mc, 'hinglish')
    assert msgs == []


def test_handoff_returns_empty_list_when_mobile_missing():
    """No manager mobile → fall back to AI path."""
    matched = {'storeId': 'X', 'name': 'X', 'mapsLink': 'https://maps.app.goo.gl/x'}
    mc = {'name': 'Mgr', 'mobile': '', 'whatsappLink': ''}
    msgs = _build_concierge_handoff_messages(matched, mc, 'hinglish')
    assert msgs == []


def test_handoff_english_prose_when_lang_english():
    matched = {'name': 'C Scheme', 'mapsLink': 'https://maps.app.goo.gl/jpr'}
    mc = {'name': 'Rohit', 'mobile': '9876543210', 'whatsappLink': 'https://wa.me/919876543210'}
    msgs = _build_concierge_handoff_messages(matched, mc, 'english')
    assert len(msgs) == 3
    prose = msgs[1].lower()
    assert 'i' in prose or 'share' in prose
    # No Hinglish-only words
    assert 'upar' not in prose
    assert 'seedha' not in prose


def test_handoff_phone_format_5_5_split():
    """Phone formatting is the visible signal IG uses to detect a callable
    number — must always be '+91 XXXXX XXXXX' (10-digit split as 5+5)."""
    matched = {'name': 'X', 'mapsLink': 'https://maps.app.goo.gl/x'}
    mc = {'name': 'M', 'mobile': '8448292233', 'whatsappLink': 'https://wa.me/918448292233'}
    msgs = _build_concierge_handoff_messages(matched, mc, 'hinglish')
    assert '+91 84482 92233' in msgs[1]


def test_handoff_skips_personalisation_for_long_handles():
    """IG handles like very_long_business_name should NOT be jammed in
    front of the prose — falls back to the no-name variant."""
    matched = {'name': 'X', 'mapsLink': 'https://maps.app.goo.gl/x'}
    mc = {'name': 'M', 'mobile': '8448292233', 'whatsappLink': 'https://wa.me/918448292233'}
    msgs = _build_concierge_handoff_messages(matched, mc, 'hinglish', 'some_extremely_long_business_handle')
    assert not msgs[1].lower().startswith('some_extremely_long_business_handle')


# ─── generate_reply integration: pipes messages through ──────────────────

def test_generate_reply_returns_messages_field_when_handoff_applies(monkeypatch):
    """If db.stores has a matched store with all closing fields, the bot
    should bypass the AI and return a multi-message reply with the
    `messages` key, `source='concierge_handoff'`, and a `\\n\\n`-joined
    `response` so legacy code paths (logging, closing detection) keep
    working unchanged."""

    fake_store = {
        'storeId': 'BLA1', 'name': 'Ballia Sikandarpur', 'city': 'Ballia',
        'state': 'Uttar Pradesh', 'mapsLink': 'https://maps.app.goo.gl/bla1',
    }
    fake_mgr = {'name': 'Sarfaraz', 'mobile': '8448292233', 'whatsappLink': 'https://wa.me/918448292233'}

    # Patch at the exact functions generate_reply calls. Going through
    # Motor's `db.stores.find(...).to_list(...)` is brittle because Motor
    # proxies attribute access; patching the higher-level functions is
    # both simpler and pins the bypass contract directly.
    class _FakeCursor:
        async def to_list(self, _n): return [fake_store]

    def _fake_find(*_a, **_kw):  # noqa: ARG001
        return _FakeCursor()

    async def _fake_get_mgr(_store):
        return fake_mgr

    async def _fake_match_rules(_msg):
        return None

    async def _ai_should_not_be_called(*_a, **_kw):
        raise AssertionError('AI must NOT be called when concierge handoff applies')

    # Stub out the stores collection lookup — replace the whole
    # `bot_rule_engine.db.stores` attribute with a tiny stub so we don't
    # fight Motor's proxy semantics.
    class _StubStores:
        def find(self, *_a, **_kw): return _FakeCursor()

    monkeypatch.setattr(bot_rule_engine.db, 'stores', _StubStores())
    monkeypatch.setattr(bot_rule_engine, '_get_store_manager_contact', _fake_get_mgr)
    monkeypatch.setattr(bot_rule_engine, 'match_rules', _fake_match_rules)
    monkeypatch.setattr(bot_rule_engine, 'get_ai_reply', _ai_should_not_be_called)

    async def run():
        return await generate_reply(
            'Up . Ballia, sikandarpur se hu me sir',
            conversation_history=[
                {'role': 'user', 'text': 'April ka offer abhi bhi he'},
                {'role': 'bot', 'text': 'Aap apna city/area bata do'},
                {'role': 'user', 'text': 'Up . Ballia, sikandarpur se hu me sir'},
            ],
            customer_name='muhammad_samir',
        )

    reply = _async_test(run)
    assert reply['source'] == 'concierge_handoff'
    assert reply['ruleName'] == 'concierge_handoff_3msg'
    assert 'messages' in reply
    assert len(reply['messages']) == 3
    # Bubble 1: Maps URL with a tiny label prefix so IG doesn't filter it
    # as spam (bare-URL messages were silently dropped in prod 26 May 2026).
    assert 'https://maps.app.goo.gl' in reply['messages'][0]
    assert not reply['messages'][0].lstrip().startswith('http')
    assert reply['messages'][2] == 'https://wa.me/918448292233'
    # Joined response — closing detection (_reply_is_closing) relies on
    # BOTH a Maps and a WA URL being present in one searchable string.
    assert 'maps.app.goo.gl' in reply['response']
    assert 'wa.me' in reply['response']


# ─── instagram_bot side: closing detection still works ──────────────────

def test_closing_detection_works_on_joined_3msg_response():
    """`_reply_is_closing` must still return True for the joined string
    representation of a 3-bubble handoff, so `is_thread_closed` /
    `is_thread_closed` count it as a finished conversation."""
    joined = (
        'https://maps.app.goo.gl/abc123\n\n'
        '📍 Ballia Sikandarpur ka location upar share kar diya hai. '
        '...call +91 84482 92233...\n\n'
        'https://wa.me/918448292233'
    )
    assert bot._reply_is_closing(joined) is True


def test_closing_detection_false_when_only_one_url():
    """Just Maps without WA → not closing. Pinned to avoid regressions."""
    assert bot._reply_is_closing('https://maps.app.goo.gl/abc only') is False
    assert bot._reply_is_closing('https://wa.me/91987 only') is False


# ─── MessageSender.send_multi orchestration ─────────────────────────────

class _FakeSender:
    """Minimal stand-in: records every send() call + can simulate failure."""

    def __init__(self, fail_on_index: int = -1):
        self.calls: list[tuple[str, str]] = []
        self.fail_on_index = fail_on_index

    async def send(self, thread_id, text):
        idx = len(self.calls)
        self.calls.append((thread_id, text))
        return idx != self.fail_on_index

    async def send_multi(self, thread_id, messages):
        # Delegate to the real implementation so the dispatcher test
        # actually exercises the production code path.
        return await bot.MessageSender.send_multi(self, thread_id, messages)


def test_send_multi_sends_each_message_in_order():
    """All 3 messages must reach the sender in order with the right thread."""
    fake = _FakeSender()

    async def run():
        # Bind the real send_multi to our fake. Borrow the method
        # off the class, pass `self=fake`.
        return await bot.MessageSender.send_multi(fake, 'thread_X', ['msg1', 'msg2', 'msg3'])

    ok = _async_test(run)
    assert ok is True
    assert fake.calls == [('thread_X', 'msg1'), ('thread_X', 'msg2'), ('thread_X', 'msg3')]


def test_send_multi_aborts_on_failure():
    """If message 2 fails, message 3 must NOT be attempted — half-
    delivered handoffs are worse than none at all."""
    fake = _FakeSender(fail_on_index=1)  # second send fails

    async def run():
        return await bot.MessageSender.send_multi(fake, 'thread_X', ['m1', 'm2', 'm3'])

    ok = _async_test(run)
    assert ok is False
    # Only m1 and m2 should have been attempted
    assert len(fake.calls) == 2
    assert fake.calls[0] == ('thread_X', 'm1')
    assert fake.calls[1] == ('thread_X', 'm2')


def test_send_multi_skips_empty_strings():
    """Empty/whitespace-only entries are silently dropped so we never
    spam a blank IG bubble."""
    fake = _FakeSender()

    async def run():
        return await bot.MessageSender.send_multi(fake, 'thread_X', ['m1', '   ', 'm3'])

    ok = _async_test(run)
    assert ok is True
    assert len(fake.calls) == 2
    assert fake.calls[0][1] == 'm1'
    assert fake.calls[1][1] == 'm3'


def test_send_multi_returns_false_for_empty_list():
    fake = _FakeSender()

    async def run():
        return await bot.MessageSender.send_multi(fake, 'thread_X', [])

    ok = _async_test(run)
    assert ok is False
    assert fake.calls == []


# ─── _send_reply_with_msgs dispatcher ───────────────────────────────────

def test_dispatcher_uses_send_multi_when_messages_present():
    fake = _FakeSender()
    reply = {
        'response': 'joined',
        'messages': ['a', 'b', 'c'],
        'source': 'concierge_handoff',
    }

    async def run():
        return await bot._send_reply_with_msgs(fake, 't1', reply)

    assert _async_test(run) is True
    assert [c[1] for c in fake.calls] == ['a', 'b', 'c']


def test_dispatcher_uses_single_send_for_legacy_reply():
    """Reply without `messages` key → falls back to single send()."""
    fake = _FakeSender()
    reply = {'response': 'single-shot text', 'source': 'ai'}

    async def run():
        return await bot._send_reply_with_msgs(fake, 't1', reply)

    assert _async_test(run) is True
    assert fake.calls == [('t1', 'single-shot text')]


def test_dispatcher_handles_messages_of_length_one():
    """A `messages: ['only one']` should still route through single send()
    (no point invoking the multi-send loop for a single bubble)."""
    fake = _FakeSender()
    reply = {'response': 'only one', 'messages': ['only one'], 'source': 'ai'}

    async def run():
        return await bot._send_reply_with_msgs(fake, 't1', reply)

    assert _async_test(run) is True
    assert fake.calls == [('t1', 'only one')]
