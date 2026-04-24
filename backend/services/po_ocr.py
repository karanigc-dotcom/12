"""OCR service for handwritten POs using GPT-4o Vision via Emergent LLM Key."""
import base64
import logging
import uuid

from emergentintegrations.llm.chat import LlmChat, UserMessage, ImageContent
from core.config import EMERGENT_LLM_KEY

logger = logging.getLogger(__name__)


_SYSTEM = (
    "You are an OCR assistant specialised in handwritten retail Purchase Orders. "
    "You read an image of a hand-written PO and output ONLY the raw text, "
    "one product / variant line per newline, preserving the original order. "
    "Do NOT summarise, do NOT re-order, do NOT add bullets or numbering."
)

_PROMPT = """Extract all text from this handwritten Purchase Order image.

RULES:
- Output one line per handwritten line (same order as the image)
- Preserve product names exactly, including numbers (e.g. "Ace 7.0 Sup Soak")
- Preserve quantities exactly — keep the hyphen & digits together ("Grey - 10")
- Drop page headers, store names, signatures, dates — only product + variant lines
- Do NOT wrap the output in backticks or JSON. Plain text only."""


async def ocr_po_image(image_b64: str) -> str:
    """Run GPT-4o Vision OCR on a base64-encoded PO image and return raw text."""
    if not EMERGENT_LLM_KEY:
        raise RuntimeError('EMERGENT_LLM_KEY not configured')

    chat = LlmChat(
        api_key=EMERGENT_LLM_KEY,
        session_id=f'po-ocr-{uuid.uuid4()}',
        system_message=_SYSTEM,
    )
    chat.with_model('openai', 'gpt-4o')

    # image_b64 may be a data URL or plain base64
    if image_b64.startswith('data:'):
        image_b64 = image_b64.split(',', 1)[1] if ',' in image_b64 else image_b64

    image_content = ImageContent(image_base64=image_b64)
    response = await chat.send_message(
        UserMessage(text=_PROMPT, file_contents=[image_content])
    )
    text = response.text if hasattr(response, 'text') else str(response)
    logger.info('PO OCR returned %d chars', len(text or ''))
    return (text or '').strip()


def read_upload_as_b64(file_bytes: bytes) -> str:
    """Helper — convert raw upload bytes to plain base64 string."""
    return base64.b64encode(file_bytes).decode('utf-8')
