"""AI-powered serial number verification service."""
import logging
import uuid
import base64
from emergentintegrations.llm.chat import LlmChat, UserMessage, ImageContent
from core.config import EMERGENT_LLM_KEY

logger = logging.getLogger(__name__)


async def verify_serial_number_in_image(image_url: str, expected_serial: str) -> dict:
    """
    Use AI (GPT-4o Vision) to verify if the serial number in an image matches the expected serial number.
    Returns a dict with:
    - verified: bool - True if serial number matches
    - confidence: float - Confidence level (0-1)
    - extracted_serial: str - The serial number found in the image (if any)
    - message: str - Human-readable message
    """
    try:
        if not EMERGENT_LLM_KEY:
            logger.warning("EMERGENT_LLM_KEY not configured, skipping AI verification")
            return {
                'verified': False,
                'confidence': 0,
                'extracted_serial': '',
                'message': 'AI verification not configured',
                'status': 'needs_review'
            }
        
        logger.info(f"Starting AI verification for expected serial: {expected_serial}")
        
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"audit-verify-{uuid.uuid4()}",
            system_message="You are an expert at reading serial numbers and IMEI numbers from mobile phone images. You must carefully examine images and extract any visible serial numbers, IMEI numbers, or identification codes. Be very careful with similar-looking characters like O/0, I/1/l, S/5, B/8, etc."
        )
        
        # Use OpenAI GPT-4o for vision tasks (original working model)
        chat.with_model("openai", "gpt-4o")
        
        prompt = f"""Analyze this image of a mobile phone box carefully.

TASK: This is a mobile phone box that typically has MULTIPLE IMEI/serial numbers printed on it (usually 2-3 numbers on labels or stickers).

I need you to check if this specific number exists ANYWHERE on the box:
**TARGET NUMBER: {expected_serial}**

INSTRUCTIONS:
1. Carefully scan the ENTIRE image for ALL visible numbers (IMEI, serial numbers, barcodes with numbers)
2. Mobile boxes often have multiple IMEI numbers - check ALL of them
3. Look at labels, stickers, printed text, and any barcodes with visible numbers
4. The target number may be formatted differently (with spaces, dashes, or in segments)

RESPOND IN THIS EXACT FORMAT:
NUMBERS_FOUND: [List ALL numbers you can see on the box, separated by commas. Write NOT_FOUND if no numbers visible]
TARGET_PRESENT: [YES if the target number {expected_serial} is found among the numbers, NO if not found, UNCLEAR if image is not clear]
CONFIDENCE: [HIGH if numbers are clearly readable, MEDIUM if somewhat visible, LOW if hard to read]
EXPLANATION: [brief explanation]

IMPORTANT:
- The target number {expected_serial} may appear with or without spaces/dashes
- Compare the digits only, ignore formatting differences
- Answer YES for TARGET_PRESENT only if you find the exact sequence of digits matching {expected_serial}"""

        # Extract base64 data and determine content type
        if image_url.startswith('data:'):
            # Parse data URL: data:image/png;base64,<data>
            parts = image_url.split(',', 1)
            base64_data = parts[1] if len(parts) > 1 else image_url
            logger.info(f"Extracted base64 data, length: {len(base64_data)} chars")
        else:
            # For URL-based images, download and convert to base64
            import httpx
            with httpx.Client() as client:
                img_response = client.get(image_url)
                image_bytes = img_response.content
            base64_data = base64.b64encode(image_bytes).decode('utf-8')
            logger.info(f"Downloaded image and converted to base64, length: {len(base64_data)} chars")
        
        # Create ImageContent for OpenAI vision (sets content_type="image" internally)
        image_content = ImageContent(image_base64=base64_data)
        
        # Send message with image
        logger.info("Sending image to GPT-4o for analysis...")
        response = await chat.send_message(
            UserMessage(text=prompt, file_contents=[image_content])
        )
        
        # Get response text
        response_text = response.text if hasattr(response, 'text') else str(response)
        logger.info(f"AI Response received: {response_text[:500]}...")
        
        # Parse response - handle new format with NUMBERS_FOUND and TARGET_PRESENT
        lines = response_text.strip().split('\n')
        numbers_found = ''
        target_present = 'UNCLEAR'
        confidence = 'LOW'
        explanation = ''
        
        for line in lines:
            line_upper = line.upper().strip()
            # Handle new format
            if 'NUMBERS_FOUND:' in line_upper or line_upper.startswith('NUMBERS_FOUND'):
                if ':' in line:
                    numbers_found = line.split(':', 1)[1].strip()
            elif 'TARGET_PRESENT:' in line_upper or line_upper.startswith('TARGET_PRESENT'):
                if ':' in line:
                    match_value = line.split(':', 1)[1].strip().upper()
                    if 'YES' in match_value:
                        target_present = 'YES'
                    elif 'NO' in match_value:
                        target_present = 'NO'
                    else:
                        target_present = 'UNCLEAR'
            # Also handle old format for backwards compatibility
            elif 'FOUND_SERIAL:' in line_upper or line_upper.startswith('FOUND_SERIAL'):
                if ':' in line:
                    numbers_found = line.split(':', 1)[1].strip()
            elif 'MATCH:' in line_upper or line_upper.startswith('MATCH'):
                if ':' in line:
                    match_value = line.split(':', 1)[1].strip().upper()
                    if 'YES' in match_value:
                        target_present = 'YES'
                    elif 'NO' in match_value:
                        target_present = 'NO'
                    elif 'PARTIAL' in match_value:
                        target_present = 'PARTIAL'
                    else:
                        target_present = 'UNCLEAR'
            elif 'CONFIDENCE:' in line_upper or line_upper.startswith('CONFIDENCE'):
                if ':' in line:
                    conf_value = line.split(':', 1)[1].strip().upper()
                    if 'HIGH' in conf_value:
                        confidence = 'HIGH'
                    elif 'MEDIUM' in conf_value or 'MED' in conf_value:
                        confidence = 'MEDIUM'
                    else:
                        confidence = 'LOW'
            elif 'EXPLANATION:' in line_upper or line_upper.startswith('EXPLANATION'):
                if ':' in line:
                    explanation = line.split(':', 1)[1].strip()
        
        logger.info(f"Parsed - Numbers found: '{numbers_found}', Target present: {target_present}, Confidence: {confidence}")
        
        # Convert confidence to score
        confidence_score = {'HIGH': 0.9, 'MEDIUM': 0.6, 'LOW': 0.3}.get(confidence, 0.3)
        
        # Determine result based on whether target number was found
        if target_present == 'YES':
            return {
                'verified': True,
                'confidence': confidence_score,
                'extracted_serial': numbers_found,
                'message': f'Target IMEI found on box. Numbers visible: {numbers_found}',
                'status': 'verified'
            }
        elif target_present == 'PARTIAL':
            return {
                'verified': False,
                'confidence': confidence_score,
                'extracted_serial': numbers_found,
                'message': f'Partial match - similar numbers found: {numbers_found}. Manual review recommended.',
                'status': 'needs_review'
            }
        elif target_present == 'NO':
            return {
                'verified': False,
                'confidence': confidence_score,
                'extracted_serial': numbers_found,
                'message': f'Target IMEI not found on box. Numbers visible: {numbers_found}. Expected: {expected_serial}',
                'status': 'failed'
            }
        else:
            # UNCLEAR or unparseable
            return {
                'verified': False,
                'confidence': confidence_score,
                'extracted_serial': numbers_found,
                'message': 'Could not clearly read numbers on box. Manual review required.',
                'status': 'needs_review'
            }
            
    except Exception as e:
        logger.error(f"AI verification error: {e}", exc_info=True)
        return {
            'verified': False,
            'confidence': 0,
            'extracted_serial': '',
            'message': f'Verification error: {str(e)}',
            'status': 'needs_review'
        }
