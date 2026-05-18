"""Regression tests for `_customer_gave_useful_info()`.

The Samaira Agarwal bug: when a customer said "im from Ghaziabad", the
catchup heuristic still set force_close=True (because >2h since last
non-closing bot reply). Force-close dumped 4-6 stores from random
cities (Bareilly, Lucknow, Dehradun) — terrible UX.

Fix: only fire force-close when the customer's message has ZERO useful
hints (no city, area, or product mention). Otherwise let the regular AI
handle it — it can pick the single nearest store.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.instagram_bot import _customer_gave_useful_info  # noqa: E402


def test_city_mention_in_up_is_useful():
    assert _customer_gave_useful_info('im from Ghaziabad')
    assert _customer_gave_useful_info('I am in Lucknow')
    assert _customer_gave_useful_info('Meerut se hu')


def test_city_mention_other_states_is_useful():
    assert _customer_gave_useful_info('jaipur')
    assert _customer_gave_useful_info('I am in kolkata')
    assert _customer_gave_useful_info('Dehradun mein hu')


def test_product_mention_is_useful():
    assert _customer_gave_useful_info('Looking for a Samsung phone')
    assert _customer_gave_useful_info('mujhe ek fridge chahiye')
    assert _customer_gave_useful_info('TV ka price kya hai')
    assert _customer_gave_useful_info('washing machine on emi')


def test_generic_replies_are_not_useful():
    """These are the messages that genuinely warrant force-close."""
    assert not _customer_gave_useful_info('hi')
    assert not _customer_gave_useful_info('hello')
    assert not _customer_gave_useful_info('ok')
    assert not _customer_gave_useful_info('thanks')
    assert not _customer_gave_useful_info('')


def test_short_geo_phrases_are_useful():
    assert _customer_gave_useful_info('mein hu')
    assert _customer_gave_useful_info('from delhi')
