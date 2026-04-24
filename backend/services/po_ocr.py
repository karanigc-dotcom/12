"""OCR service for handwritten POs using LlmChat via Emergent LLM Key.

Supports multiple vision models — user can pick whichever reads their
handwriting best.
"""
import base64
import logging
import uuid

from emergentintegrations.llm.chat import LlmChat, UserMessage, ImageContent
from core.config import EMERGENT_LLM_KEY

logger = logging.getLogger(__name__)

# Supported models (provider, model_name) — all are vision-capable.
SUPPORTED_MODELS = {
    'gpt-4o': ('openai', 'gpt-4o'),
    'gpt-5.2': ('openai', 'gpt-5.2'),
    'gpt-5.1': ('openai', 'gpt-5.1'),
    'gemini-2.5-pro': ('gemini', 'gemini-2.5-pro'),
    'gemini-3-flash': ('gemini', 'gemini-3-flash-preview'),
    'claude-sonnet-4.5': ('anthropic', 'claude-sonnet-4-5-20250929'),
}
DEFAULT_MODEL = 'gemini-2.5-pro'

_SYSTEM = (
    "You are an OCR assistant specialised in handwritten Indian retail Purchase Orders "
    "for home-appliance products (washing machines, coolers, TVs, water heaters). "
    "You read an image of a hand-written PO and output ONLY the raw text, "
    "one product / variant line per newline, preserving the original order. "
    "Do NOT summarise, do NOT re-order, do NOT add bullets or numbering."
)

_PROMPT = """Extract all text from this handwritten Purchase Order image.

RULES:
- Output one line per handwritten line in the EXACT same order as the image.
- Preserve product names exactly — keep numbers, model codes, sizes (e.g. "Ace 7.0 Sup Soak", "360 BW Pro H 8KG", "Ace 8.5 Tsb Dry Xtraa").
- Preserve quantities exactly — keep the hyphen & digits together ("Grey - 10", "Wine Dazzle - 6").
- DITTO MARKS: if a line starts with a ditto symbol — any of `"`, `"`, `„`, `''`, `''`, or double-quote-like marks — OUTPUT IT AS A LITERAL DOUBLE-QUOTE `"` followed by the rest of the line. Do NOT replace it with `11` or the word "eleven". Example: `" Wine - 6` means "same as above base product, Wine variant, qty 6".
- DROP page headers (store codes like "V + LKO"), store names, signatures, dates. Only output product + variant lines.
- If a product line mentions a color at the end followed by a number (like "Ace 7.0 Sup Soak Grey - 10"), keep them on ONE line exactly as written.
- Output plain text. Do NOT wrap in backticks, JSON, or markdown."""


async def ocr_po_image(image_b64: str, model: str = DEFAULT_MODEL) -> str:
    """Run vision OCR on a base64-encoded PO image and return raw text.

    `model` must be a key in SUPPORTED_MODELS. Falls back to DEFAULT_MODEL on unknown.
    """
    if not EMERGENT_LLM_KEY:
        raise RuntimeError('EMERGENT_LLM_KEY not configured')

    provider, model_name = SUPPORTED_MODELS.get(model) or SUPPORTED_MODELS[DEFAULT_MODEL]

    chat = LlmChat(
        api_key=EMERGENT_LLM_KEY,
        session_id=f'po-ocr-{uuid.uuid4()}',
        system_message=_SYSTEM,
    )
    chat.with_model(provider, model_name)

    if image_b64.startswith('data:'):
        image_b64 = image_b64.split(',', 1)[1] if ',' in image_b64 else image_b64

    image_content = ImageContent(image_base64=image_b64)
    response = await chat.send_message(
        UserMessage(text=_PROMPT, file_contents=[image_content])
    )
    text = response.text if hasattr(response, 'text') else str(response)
    logger.info('PO OCR (%s) returned %d chars', model, len(text or ''))
    return (text or '').strip()


def read_upload_as_b64(file_bytes: bytes) -> str:
    return base64.b64encode(file_bytes).decode('utf-8')
