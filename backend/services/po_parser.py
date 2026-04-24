"""Rule-based parser for handwritten Purchase Order text.

Splits raw OCR output into `base` product lines and `variant` (color + qty) lines,
then composes them into canonical item strings per the spec:

    Ace 7.0 Sup Soak          <- base
    Grey - 10                 <- variant
    Wine - 6                  <- variant

becomes:
    Ace 7.0 Sup Soak Grey  -> 10
    Ace 7.0 Sup Soak Wine  -> 6
"""
import re
from typing import Optional

# --- Constants (from spec + reasonable defaults) --------------------------
PRODUCT_KEYWORDS = {
    'ace', 'bw', 'xl', 'sup', 'soak', 'dry', 'mini', 'max', 'pro', 'plus',
    'classic', 'premium', 'economy',
}
COLOR_WORDS = {
    'grey', 'gray', 'wine', 'purple', 'blue', 'dazzle', 'black', 'white',
    'red', 'green', 'yellow', 'orange', 'pink', 'brown', 'silver', 'gold',
    'cream', 'beige', 'maroon', 'navy',
}
# Common OCR mistakes → corrected spelling. Applied after cleaning.
OCR_FIXES = {
    r'\bgzey\b': 'grey',
    r'\bgzay\b': 'gray',
    r'\bdazzel\b': 'dazzle',
    r'\bdazzie\b': 'dazzle',
    r'\bblce\b': 'blue',
    r'\bpurpel\b': 'purple',
    r'\bvvhite\b': 'white',
}


# --- Line-level helpers ---------------------------------------------------

def clean_line(line: str) -> str:
    """Lowercase, strip non-alpha-numeric (except hyphen), fix OCR errors."""
    s = line.strip().lower()
    # Keep letters, digits, hyphen, dot, space
    s = re.sub(r'[^a-z0-9\-.\s]', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    for bad, good in OCR_FIXES.items():
        s = re.sub(bad, good, s)
    return s


_TRAILING_QTY = re.compile(r'(?:[-–—:=]\s*)?(\d{1,4})\s*$')


def extract_trailing_qty(line: str) -> Optional[int]:
    """Return the trailing quantity on a line, or None.

    Matches: `Grey - 10`, `Wine 6`, `Blue-12`, `purple: 4`
    """
    m = _TRAILING_QTY.search(line)
    if not m:
        return None
    try:
        return int(m.group(1))
    except ValueError:
        return None


def strip_trailing_qty(line: str) -> str:
    return _TRAILING_QTY.sub('', line).strip(' -–—:=')


def is_variant_line(line: str) -> bool:
    """Variant = ends with qty OR contains a color word OR short (<=4 words)."""
    qty = extract_trailing_qty(line)
    if qty is not None:
        return True
    words = line.split()
    if any(w in COLOR_WORDS for w in words):
        return True
    return len(words) <= 4 and bool(words)


def is_base_line(line: str) -> bool:
    """Base = 3+ words, no trailing qty, contains product keyword OR a number token."""
    if extract_trailing_qty(line) is not None:
        return False
    words = line.split()
    if len(words) < 3:
        return False
    if any(w in PRODUCT_KEYWORDS for w in words):
        return True
    if any(re.search(r'\d', w) for w in words):
        return True
    return False


# --- Main parser ----------------------------------------------------------

def parse_po_lines(raw_text: str) -> list[dict]:
    """Parse multi-line OCR text into a list of `{base, variant, qty, fullString, source}`.

    A base line without any following variant becomes a single row with empty variant
    and qty=1 (user will edit). A variant line without a preceding base becomes a
    stand-alone row (base = variant text).
    """
    lines = [clean_line(ln) for ln in raw_text.splitlines()]
    lines = [ln for ln in lines if ln]

    current_base: Optional[str] = None
    out: list[dict] = []
    base_has_variant: dict[str, bool] = {}

    for ln in lines:
        if is_base_line(ln):
            current_base = ln
            base_has_variant[current_base] = False
            continue

        if is_variant_line(ln):
            qty = extract_trailing_qty(ln) or 1
            variant_text = strip_trailing_qty(ln).strip()
            if current_base:
                full = f"{current_base} {variant_text}".strip()
                out.append({
                    'base': current_base,
                    'variant': variant_text,
                    'quantity': qty,
                    'fullString': full,
                    'source': ln,
                })
                base_has_variant[current_base] = True
            else:
                out.append({
                    'base': variant_text,
                    'variant': '',
                    'quantity': qty,
                    'fullString': variant_text,
                    'source': ln,
                })
            continue

        # Otherwise — treat as standalone (rare fallback)
        if current_base is None:
            current_base = ln
            base_has_variant[current_base] = False

    # Emit orphan base lines (no variant) so the user can still confirm them
    for base, has_var in base_has_variant.items():
        if not has_var:
            out.append({
                'base': base,
                'variant': '',
                'quantity': 1,
                'fullString': base,
                'source': base,
            })

    return out
