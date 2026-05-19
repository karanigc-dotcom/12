"""Instagram inbox reader — uses the private web API via aiohttp.

Far cheaper than running Playwright for read-only traffic. The sender
still uses Playwright because IG only accepts message-send POSTs from
authenticated browser sessions (the private-API send endpoint requires
extra signed-cookie steps that aren't worth re-implementing).
"""
from __future__ import annotations

import logging
from typing import Optional

import aiohttp

from ._session import load_session

logger = logging.getLogger('instagram_bot')


class InboxReader:
    BASE = 'https://www.instagram.com/api/v1'

    def __init__(self):
        self.cookies: dict = {}
        self.user_id: str = ''
        self.headers: dict = {}

    async def load(self) -> bool:
        session = await load_session()
        if not session:
            return False
        self.cookies = {c['name']: c['value'] for c in (session.get('cookies') or [])}
        self.user_id = self.cookies.get('ds_user_id', '')
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
            'X-CSRFToken': self.cookies.get('csrftoken', ''),
            'X-IG-App-ID': '936619743392459',
            'X-Requested-With': 'XMLHttpRequest',
            'Accept': '*/*',
            'Origin': 'https://www.instagram.com',
            'Referer': 'https://www.instagram.com/direct/',
        }
        return bool(self.cookies.get('sessionid'))

    async def get_inbox(self, limit: int = 20):
        """Fetch the Primary inbox top page (default 20 threads).
        Returns thread list, or sentinel strings 'session_expired' / 'rate_limited'."""
        try:
            timeout = aiohttp.ClientTimeout(total=15)
            params = {'limit': str(min(limit, 50)), 'visual_message_return_type': 'unseen'}
            async with aiohttp.ClientSession(timeout=timeout, cookies=self.cookies, headers=self.headers) as s:
                async with s.get(f'{self.BASE}/direct_v2/inbox/', params=params) as r:
                    if r.status == 200:
                        body = await r.json()
                        return body.get('inbox', {}).get('threads', [])
                    if r.status == 429:
                        return 'rate_limited'
                    if r.status in (401, 403):
                        return 'session_expired'
                    return None
        except Exception as e:
            logger.error('Inbox read error: %s', e)
            return None

    async def get_pending_inbox(self, limit: int = 50):
        """Fetch the pending message-requests inbox. NEW customers who don't
        follow us send their first DM here — IG hides these from the
        Primary inbox until accepted. Without this, we'd never see a
        non-follower's first 'Hi'."""
        try:
            timeout = aiohttp.ClientTimeout(total=15)
            params = {'limit': str(min(limit, 50))}
            async with aiohttp.ClientSession(timeout=timeout, cookies=self.cookies, headers=self.headers) as s:
                async with s.get(f'{self.BASE}/direct_v2/pending_inbox/', params=params) as r:
                    if r.status == 200:
                        body = await r.json()
                        return body.get('inbox', {}).get('threads', [])
                    return None
        except Exception as e:
            logger.error('Pending inbox read error: %s', e)
            return None

    async def get_inbox_paginated(self, total: int = 100):
        """Walk the Primary inbox with `cursor` to grab `total` threads
        (typically 100). Used by catch-up only — the live loop sticks to
        the top page since IG promotes any thread with a new message to
        the top automatically. Catch-up needs the deep view to find old
        unreplied messages buried under newer activity."""
        all_threads: list = []
        cursor: Optional[str] = None
        seen_thread_ids: set = set()
        # Each page = 20 threads, so /20 pages max. Hard-cap at 10 pages.
        for _ in range(max(1, total // 20 + 1)):
            try:
                timeout = aiohttp.ClientTimeout(total=20)
                params = {'limit': '20', 'visual_message_return_type': 'unseen'}
                if cursor:
                    params['cursor'] = cursor
                async with aiohttp.ClientSession(timeout=timeout, cookies=self.cookies, headers=self.headers) as s:
                    async with s.get(f'{self.BASE}/direct_v2/inbox/', params=params) as r:
                        if r.status != 200:
                            break
                        body = await r.json()
                        inbox = body.get('inbox', {}) or {}
                        threads = inbox.get('threads', []) or []
                        for t in threads:
                            tid = t.get('thread_id')
                            if tid and tid not in seen_thread_ids:
                                seen_thread_ids.add(tid)
                                all_threads.append(t)
                        if not inbox.get('has_older') or not threads:
                            break
                        cursor = inbox.get('oldest_cursor')
                        if not cursor:
                            break
                        if len(all_threads) >= total:
                            break
            except Exception as e:
                logger.error('Paginated inbox read error: %s', e)
                break
        return all_threads

    async def get_thread(self, thread_id: str, limit: int = 20):
        """Fetch the latest N messages for a single IG thread directly from
        the private API. Used by `manual_send_to_thread` to SYNC the live
        IG inbox just before generating the AI reply, so the customer's
        most-recent message (which may have arrived after our last poll)
        is captured. Returns a dict shaped like `inbox.threads[i]` (with
        `items`, `users`, `thread_id`, etc.) or None on error.
        """
        if not thread_id:
            return None
        try:
            timeout = aiohttp.ClientTimeout(total=15)
            params = {'limit': str(min(limit, 50)), 'visual_message_return_type': 'unseen'}
            async with aiohttp.ClientSession(timeout=timeout, cookies=self.cookies, headers=self.headers) as s:
                async with s.get(f'{self.BASE}/direct_v2/threads/{thread_id}/', params=params) as r:
                    if r.status == 200:
                        body = await r.json()
                        return body.get('thread') or None
                    if r.status in (401, 403):
                        return 'session_expired'
                    return None
        except Exception as e:
            logger.error('Single thread fetch error (%s): %s', thread_id[:12], e)
            return None
