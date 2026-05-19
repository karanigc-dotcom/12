"""Headless Playwright sender — the only path that can actually POST a
DM to Instagram. The private-API send endpoint requires extra signed-
cookie steps we don't want to maintain, so we drive the real web UI.
"""
from __future__ import annotations

import asyncio
import logging
import os
import random
import uuid
from datetime import datetime, timezone
from typing import Optional

from core.database import db

from ._helpers import typing_delay
from ._messages import _log_activity
from ._session import materialise_session_file

logger = logging.getLogger('instagram_bot')


class MessageSender:
    def __init__(self, session_doc: dict):
        self.session_doc = session_doc
        self.session_file: Optional[str] = None
        self._pw = None
        self.browser = None
        self.context = None
        self.page = None

    @staticmethod
    async def _ensure_chromium_installed() -> tuple[bool, str]:
        """Run `playwright install chromium` unconditionally — it's a no-op
        when the binary is already cached (<50ms) and a one-time ~60s
        download otherwise.

        Returns (success, log_tail). The log tail is captured so the bot can
        surface the actual install error to the admin UI when something
        fails (missing system libs, no outbound internet, disk quota, etc.).
        """
        import sys
        try:
            proc = await asyncio.create_subprocess_exec(
                sys.executable, '-m', 'playwright', 'install', 'chromium',
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                env={**os.environ},
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=300)
            tail = (stdout or b'')[-1200:].decode(errors='ignore').strip()
            ok = proc.returncode == 0
            await db.ig_install_log.insert_one({
                'kind': 'install_chromium',
                'returnCode': proc.returncode,
                'output': tail,
                'createdAt': datetime.now(timezone.utc).isoformat(),
            })
            logger.info('Chromium install rc=%s output_tail=%s', proc.returncode, tail[-400:])
            return ok, tail
        except Exception as e:
            err = f'install subprocess error: {e}'
            logger.exception(err)
            await db.ig_install_log.insert_one({
                'kind': 'install_chromium',
                'returnCode': -1,
                'output': err,
                'createdAt': datetime.now(timezone.utc).isoformat(),
            })
            return False, err

    async def start(self) -> tuple[bool, str]:
        from playwright.async_api import async_playwright
        install_ok, install_log = await self._ensure_chromium_installed()
        if not install_ok:
            return False, f'Chromium install failed:\n{install_log}'
        self.session_file = materialise_session_file(self.session_doc)
        self._pw = await async_playwright().start()
        try:
            self.browser = await self._pw.chromium.launch(
                headless=True,
                args=[
                    '--no-sandbox', '--disable-setuid-sandbox',
                    '--disable-blink-features=AutomationControlled',
                    '--disable-dev-shm-usage',
                ],
            )
            self.context = await self.browser.new_context(
                storage_state=self.session_file,
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
                viewport={'width': 420, 'height': 740},
                locale='en-US', timezone_id='Asia/Kolkata',
            )
            await self.context.add_init_script(
                "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});window.chrome={runtime:{}};"
            )
            self.page = await self.context.new_page()
            await self.page.goto('https://www.instagram.com/direct/inbox/', wait_until='domcontentloaded', timeout=30000)
            await asyncio.sleep(5)
            await self._dismiss_overlays()
            if '/direct/' not in self.page.url:
                await self.page.goto('https://www.instagram.com/direct/inbox/', wait_until='domcontentloaded', timeout=20000)
                await asyncio.sleep(4)
                await self._dismiss_overlays()
            logger.info('Browser sender ready (url=%s)', self.page.url)
            return True, 'ok'
        except Exception as e:
            logger.exception('Browser init error: %s', e)
            return False, f'{type(e).__name__}: {e}'

    async def _dismiss_overlays(self):
        for sel in [
            'button:has-text("Not Now")', 'button:has-text("Not now")',
            'button:has-text("Continue")', 'div[role="button"]:has-text("Continue")',
            'button[aria-label="Close"]', 'svg[aria-label="Close"]',
        ]:
            try:
                btns = await self.page.query_selector_all(sel)
                for b in btns:
                    if await b.is_visible():
                        await b.click(timeout=2000)
                        await asyncio.sleep(0.6)
            except Exception:
                pass
        try:
            await self.page.keyboard.press('Escape')
        except Exception:
            pass

    async def send_multi(self, thread_id: str, messages: list) -> bool:
        """Send multiple messages to the same thread in order. Used by the
        deterministic concierge handoff (Maps URL → prose → wa.me URL),
        where each bubble triggers its own IG-side rendering (Maps card,
        WhatsApp card). Stops at the first failure.

        Spacing: 1.5–2.5s between bubbles. Short enough that the
        customer perceives them as a single coherent reply, long enough
        that IG's WebSocket pipeline doesn't merge or reorder them.

        Returns True iff every non-empty message in the list went
        through. A single failure aborts the remaining sends so a half-
        delivered handoff doesn't confuse the customer (e.g. Maps card
        with no follow-up prose).
        """
        if not messages:
            return False
        last_idx = len(messages) - 1
        for idx, msg in enumerate(messages):
            text = (msg or '').strip()
            if not text:
                continue
            ok = await self.send(thread_id, text)
            if not ok:
                logger.error(
                    'send_multi(%s/%s) failed on thread %s; aborting remaining messages',
                    idx + 1, len(messages), thread_id[:12],
                )
                return False
            if idx < last_idx:
                await asyncio.sleep(random.uniform(1.5, 2.5))
        return True

    async def send(self, thread_id: str, text: str) -> bool:
        """Send a message to an IG DM thread. Returns True only when we can
        actually VERIFY the message went through (input cleared, or our text
        appears as the latest outgoing bubble). False is now a real failure
        — no more silent successes that polluted analytics + made CATCHUP
        re-send to threads it had already replied to.

        Strategy:
          1. Navigate to the thread URL.
          2. Verify the URL actually loaded (IG sometimes redirects to
             inbox if the session has issues — we want to fail fast then).
          3. Find the message input scoped to `div[role="main"]` so we
             don't accidentally type into a sidebar/header element.
          4. Click, type, press Enter.
          5. Verify input was cleared. If not, try clicking the dedicated
             Send button as fallback. If still not cleared after both, log
             a screenshot and return False (real failure).
        """
        try:
            url = f'https://www.instagram.com/direct/t/{thread_id}/'
            await self.page.goto(url, wait_until='domcontentloaded', timeout=25000)
            await asyncio.sleep(random.uniform(3, 5))
            try:
                await self.page.wait_for_load_state('networkidle', timeout=10000)
            except Exception:
                pass
            await self._dismiss_overlays()

            # Did we actually land on the thread? We only treat the
            # navigation as failed when IG redirected us to a KNOWN-bad
            # destination (login wall, generic inbox, or security
            # checkpoint). A strict `thread_id in url` check produced false
            # positives in cases where IG's SPA router rewrites the URL or
            # appends query params — wasting a Playwright cold-start and
            # logging spurious wrong_url errors. The input-clear
            # verification below is the authoritative success signal; this
            # check only catches the clear "lost session" cases.
            current_url = (self.page.url or '').lower()
            bad_destinations = ('/accounts/login', '/challenge/', '/checkpoint', '/direct/inbox')
            if any(b in current_url for b in bad_destinations) and thread_id not in current_url:
                await self._screenshot('wrong_url')
                logger.error('send(): redirected to %s (expected thread %s)', current_url, thread_id)
                await _log_activity(
                    'error',
                    f'wrong_url — IG redirected away from thread {thread_id}: {current_url[:120]} (likely session expired)',
                )
                return False

            from playwright.async_api import Error as PWError
            input_loc = None
            # Selectors are tried in order. Scope to `div[role="main"]` so
            # we don't grab the search box / story-reply box. `.last` picks
            # the bottom-most match (the active conversation footer).
            scoped_selectors = [
                'div[role="main"] div[role="textbox"][contenteditable="true"]',
                'div[role="main"] div[aria-label*="Message"][contenteditable="true"]',
                'div[role="main"] div[contenteditable="true"][data-lexical-editor]',
                'div[role="main"] textarea[placeholder*="Message"]',
                'div[role="main"] div[contenteditable="true"]',
                # Last-resort unscoped fallbacks — kept so a layout change
                # doesn't completely break sending.
                'div[role="textbox"][contenteditable="true"]',
                'div[aria-label*="Message"][contenteditable="true"]',
                'div[contenteditable="true"]',
            ]
            for sel in scoped_selectors:
                try:
                    loc = self.page.locator(sel).last
                    await loc.wait_for(state='visible', timeout=4000)
                    input_loc = loc
                    break
                except Exception:
                    continue
            if not input_loc:
                await self._screenshot('input_missing')
                return False

            clicked = False
            for _ in range(3):
                try:
                    await input_loc.click(timeout=8000)
                    clicked = True
                    break
                except PWError:
                    await self._dismiss_overlays()
                    await asyncio.sleep(1)
            if not clicked:
                try:
                    await input_loc.click(force=True, timeout=5000)
                    clicked = True
                except Exception:
                    pass
            if not clicked:
                await self._screenshot('click_failed')
                return False

            await asyncio.sleep(random.uniform(0.5, 1.5))
            await asyncio.sleep(typing_delay(text))
            await self.page.keyboard.type(text, delay=random.randint(30, 70))
            await asyncio.sleep(random.uniform(0.5, 1.5))
            await self.page.keyboard.press('Enter')
            await asyncio.sleep(random.uniform(2, 4))

            # ── Verify the message actually sent ──
            # IG clears the input the instant it accepts a message. If text
            # is still there, Enter was swallowed (focus shifted, modifier
            # key state weird, etc.) — try the dedicated Send button.
            if await self._input_is_cleared(input_loc):
                return True

            logger.info('send(): Enter did not clear input, trying Send button fallback')
            send_btn_selectors = [
                'div[role="main"] div[role="button"][aria-label="Send"]',
                'div[role="main"] svg[aria-label="Send"]',
                'div[role="main"] div[role="button"]:has-text("Send")',
                'div[role="button"][aria-label="Send"]',
                'svg[aria-label="Send"]',
            ]
            for sel in send_btn_selectors:
                try:
                    btn = self.page.locator(sel).last
                    await btn.wait_for(state='visible', timeout=2000)
                    await btn.click(timeout=4000)
                    await asyncio.sleep(random.uniform(2, 3))
                    if await self._input_is_cleared(input_loc):
                        return True
                except Exception:
                    continue

            # Still not cleared — message did NOT send. Screenshot for diagnosis.
            await self._screenshot('send_unverified')
            return False
        except Exception as e:
            logger.error('Browser send error: %s', e)
            await self._screenshot('send_exc')
            return False

    async def _input_is_cleared(self, input_loc) -> bool:
        """True if the message input is now empty (post-send signal). IG
        clears the input atomically when a message is accepted, so this is
        the most reliable single signal of success."""
        try:
            try:
                content = (await input_loc.text_content(timeout=2000)) or ''
                if not content.strip():
                    return True
            except Exception:
                pass
            try:
                inner = (await input_loc.inner_text(timeout=1500)) or ''
                # IG shows placeholder text "Message..." when empty; treat
                # that as cleared too.
                if not inner.strip() or inner.strip().lower() in ('message...', 'message'):
                    return True
            except Exception:
                pass
            return False
        except Exception:
            return False

    async def _screenshot(self, label: str):
        try:
            shot_id = f'{label}_{uuid.uuid4().hex[:6]}'
            path = f'/tmp/ig_{shot_id}.png'
            await self.page.screenshot(path=path, full_page=True)
            # Persist the path so the admin UI can fetch it via /screenshot/<id>
            await db.ig_screenshots.insert_one({
                'id': shot_id, 'label': label, 'path': path,
                'createdAt': datetime.now(timezone.utc).isoformat(),
            })
            logger.info('Debug screenshot saved: %s', path)
        except Exception as e:
            logger.error('Screenshot save failed: %s', e)

    async def close(self):
        try:
            if self.browser:
                await self.browser.close()
            if self._pw:
                await self._pw.stop()
            if self.session_file and os.path.exists(self.session_file):
                os.remove(self.session_file)
        except Exception:
            pass
