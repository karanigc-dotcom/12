"""Rule-based parser for handwritten Purchase Order text.

Handles:
  * Standalone product + variant + qty on one line — "Ace 7.0 Sup Soak Grey - 10"
  * Separate base & variant lines — base + indented "Grey - 10" below
  * Ditto marks — `"` or `"` at line start means "repeat previous base"
  * Multi-word variants — "Grey Dazzle", "Wine Dazzle"
  * OCR spelling fixes — gzey→grey, dazzel→dazzle, pooh→pro h
"""
import re
from typing import Optional

# ─── Vocabulary ──────────────────────────────────────────────────────
PRODUCT_KEYWORDS = {
    'ace', 'bw', 'xl', 'sup', 'soak', 'dry', 'tub', 'tsb', 'tab', 'mini',
    'max', 'pro', 'plus', 'classic', 'premium', 'economy', 'dmix', 'xtraa',
    'xtra', 'kg', 'ltr', 'liter', 'litre',
}
COLOR_WORDS = {
    'grey', 'gray', 'wine', 'purple', 'blue', 'dazzle', 'dazzel', 'black',
    'white', 'red', 'green', 'yellow', 'orange', 'pink', 'brown', 'silver',
    'gold', 'cream', 'beige', 'maroon', 'navy', 'graphite', 'rose',
    'burgundy', 'royal',
}
FINISH_WORDS = {'dazzle', 'dazzel', 'matte', 'glossy', 'shiny'}

# Common OCR mistakes → corrected
OCR_FIXES = {
    r'\bgzey\b': 'grey',
    r'\bgzay\b': 'gray',
    r'\bdazzel\b': 'dazzle',
    r'\bdazzie\b': 'dazzle',
    r'\bdazzlu\b': 'dazzle',
    r'\bpooh\b': 'pro h',
    r'\bproh\b': 'pro h',
    r'\b(\d)kg\b': r'\1 kg',
    r'\bwiu\b': 'wine',
    r'\bwine\s+dazzel\b': 'wine dazzle',
    r'\btub\s+day\b': 'trb dry',
    r'\btub\s+dry\b': 'trb dry',
    r'\btsb\s+dry\b': 'trb dry',
    r'\btsb\b': 'trb',
    r'\bxtraa\b': 'xtra',
    r'\bblce\b': 'blue',
    r'\bpurpel\b': 'purple',
    r'\bvvhite\b': 'white',
    r'\bd\s+mix\b': 'dmix',
}

# Anything a ditto could look like in OCR output: literal quote, smart-quote,
# straight-quote, or "11"/"II" / "i i" misreads of a quote mark.
_DITTO_RE = re.compile(r'^\s*(?:"|"|„|\'\'|\'\'|`|‹‹|11|ll|ii|II)\s+', re.IGNORECASE)

_TRAILING_QTY = re.compile(r'(?:[-–—:=]\s*)?(\d{1,4})\s*$')


# ─── Utilities ──────────────────────────────────────────────────────

def clean_line(line: str) -> str:
    """Lowercase, strip, preserve hyphens & dots, apply OCR fixes."""
    s = line.strip().lower()
    # Preserve double-quote (for ditto), hyphen, dot, digits, letters, space
    s = re.sub(r'[^a-z0-9\-.\s"]', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    for bad, good in OCR_FIXES.items():
        s = re.sub(bad, good, s)
    return s


def extract_trailing_qty(line: str) -> Optional[int]:
    m = _TRAILING_QTY.search(line)
    if not m:
        return None
    try:
        return int(m.group(1))
    except ValueError:
        return None


def strip_trailing_qty(line: str) -> str:
    return _TRAILING_QTY.sub('', line).strip(' -–—:=')


def _strip_ditto(line: str) -> tuple[bool, str]:
    """If line starts with a ditto marker, return (True, line_without_ditto).
    Otherwise (False, line)."""
    m = _DITTO_RE.match(line)
    if m:
        return True, line[m.end():].strip()
    return False, line


def _tokens(body: str) -> list[str]:
    return [t for t in body.split() if t]


# ─── SKU detection ───────────────────────────────────────────────────

def _looks_like_sku_token(tok: str) -> bool:
    """True if a single token looks like a product SKU code.

    SKU-like tokens mix letters AND digits and have length >= 4, or contain
    a hyphen with any digit (e.g. "hrd-2115pmga", "55s60qx", "hwm80-h688bk",
    "hrf-3182pkga-p").
    """
    if len(tok) < 4:
        return False
    has_d = any(c.isdigit() for c in tok)
    has_l = any(c.isalpha() for c in tok)
    if not (has_d and has_l):
        return False
    if '-' in tok:
        return True
    # Must have both letters and digits; reject pure "7.0", "8kg", "10yr"
    # Heuristic: letters must span at least 2 chars OR SKU has >=5 mixed chars
    letter_run = max((len(s) for s in re.findall(r'[a-z]+', tok.lower())), default=0)
    return letter_run >= 2 and len(tok) >= 4


def _looks_like_sku_line(body: str) -> bool:
    """Line that's a pure product SKU code (tabular PO rows)."""
    toks = _tokens(body)
    if not toks:
        return False
    # At least one token must look like an SKU code
    return any(_looks_like_sku_token(t) for t in toks)


# ─── Line classification ─────────────────────────────────────────────

def _find_last_color_index(tokens: list[str]) -> int:
    """Return index of last token that matches a color word; -1 if none."""
    for i in range(len(tokens) - 1, -1, -1):
        if tokens[i] in COLOR_WORDS:
            return i
    return -1


def _split_base_and_variant_from_complete_line(tokens: list[str]) -> tuple[str, str]:
    """Given tokens from a "complete" line (product + variant on one line),
    split at the first color word. Everything before = base, from color = variant.

    If the line has a finish word (e.g. "dazzle") attached to the color, include it.
    """
    color_idx = -1
    for i, tok in enumerate(tokens):
        if tok in COLOR_WORDS:
            color_idx = i
            break
    if color_idx == -1:
        # No color found — whole thing is base, no variant
        return ' '.join(tokens), ''
    base_part = ' '.join(tokens[:color_idx]).strip()
    variant_part = ' '.join(tokens[color_idx:]).strip()
    return base_part, variant_part


# ─── Main parser ────────────────────────────────────────────────────

def parse_po_lines(raw_text: str, po_format: str = 'auto') -> list[dict]:
    """Parse multi-line OCR text into list of `{base, variant, qty, fullString, source}`.

    `po_format` hints the parser about the PO layout:
      - 'auto'     (default) — heuristic detection (works for both layouts)
      - 'tabular'  — every line is a standalone product + qty (HAIER/Samsung/LG MODEL|QTY tables)
      - 'base_variant' — classic base line followed by color/variant lines
      - 'mixed'    — same as auto (reserved for future weighted decisions)

    Mode differences:
      * `tabular`  skips base/variant composition entirely — every line stands alone.
      * `base_variant` disables the SKU-standalone fast-path so short cryptic lines
        are treated as variants of the current base.
    """
    mode = (po_format or 'auto').lower()
    if mode not in ('auto', 'tabular', 'base_variant', 'mixed'):
        mode = 'auto'

    lines = [clean_line(ln) for ln in raw_text.splitlines()]
    lines = [ln for ln in lines if ln]

    # Tabular shortcut: every line becomes its own product, no base chaining.
    if mode == 'tabular':
        out: list[dict] = []
        for src in lines:
            _, body_with_qty = _strip_ditto(src)
            qty = extract_trailing_qty(body_with_qty)
            body = strip_trailing_qty(body_with_qty).strip()
            if not body:
                continue
            out.append({
                'base': body, 'variant': '',
                'quantity': qty or 1, 'fullString': body, 'source': src,
            })
        return out

    current_base: Optional[str] = None
    out: list[dict] = []
    base_has_variant: dict[str, bool] = {}

    for src in lines:
        had_ditto, body_with_qty = _strip_ditto(src)
        qty = extract_trailing_qty(body_with_qty)
        body = strip_trailing_qty(body_with_qty).strip()
        if not body and not had_ditto:
            continue
        toks = _tokens(body)

        # --- Case 1: Ditto line ---
        if had_ditto and current_base:
            variant_text = body
            full = f'{current_base} {variant_text}'.strip()
            out.append({
                'base': current_base, 'variant': variant_text,
                'quantity': qty or 1, 'fullString': full, 'source': src,
            })
            base_has_variant[current_base] = True
            continue

        has_color = any(t in COLOR_WORDS for t in toks)
        has_product_kw = any(t in PRODUCT_KEYWORDS for t in toks)
        has_digit = any(re.search(r'\d', t) for t in toks)
        is_sku = _looks_like_sku_line(body)

        # --- Case 1.5: Tabular PO row — bare SKU code with qty ---
        # Disabled in 'base_variant' mode: cryptic tokens become variants instead.
        if mode != 'base_variant' and qty is not None and is_sku and not has_color:
            out.append({
                'base': body, 'variant': '',
                'quantity': qty, 'fullString': body, 'source': src,
            })
            current_base = body
            base_has_variant[current_base] = True
            continue

        # --- Case 2: Complete one-line product (product + color + qty) ---
        if qty is not None and has_color and (has_product_kw or has_digit) and len(toks) >= 5:
            base_part, variant_part = _split_base_and_variant_from_complete_line(toks)
            full = body
            out.append({
                'base': base_part, 'variant': variant_part,
                'quantity': qty, 'fullString': full, 'source': src,
            })
            # Establish new context so subsequent variant lines / ditto use this base
            current_base = base_part
            base_has_variant[current_base] = True
            continue

        # --- Case 3: Pure base line (has product descriptors, no color) ---
        if not has_color and (has_product_kw or has_digit) and len(toks) >= 2:
            current_base = body
            base_has_variant.setdefault(current_base, False)
            continue

        # --- Case 3.5: SKU code without qty — standalone product, qty defaults to 1 ---
        # Disabled in 'base_variant' mode.
        if mode != 'base_variant' and is_sku and not has_color:
            out.append({
                'base': body, 'variant': '',
                'quantity': qty or 1, 'fullString': body, 'source': src,
            })
            current_base = body
            base_has_variant[current_base] = True
            continue

        # --- Case 4: Variant line (color or short) ---
        if (has_color or len(toks) <= 4) and current_base:
            variant_text = body
            full = f'{current_base} {variant_text}'.strip()
            out.append({
                'base': current_base, 'variant': variant_text,
                'quantity': qty or 1, 'fullString': full, 'source': src,
            })
            base_has_variant[current_base] = True
            continue

        # --- Fallback: treat as standalone product ---
        full = body or src
        out.append({
            'base': body, 'variant': '',
            'quantity': qty or 1, 'fullString': full, 'source': src,
        })
        current_base = body
        base_has_variant[current_base] = True

    # Emit orphan bases (declared but never given a variant)
    for base, has_var in base_has_variant.items():
        if not has_var:
            out.append({
                'base': base, 'variant': '',
                'quantity': 1, 'fullString': base, 'source': base,
            })

    return out
