"""AI-powered serial number verification service."""
import logging
import uuid
import base64
import tempfile
import os
import re
from emergentintegrations.llm.chat import LlmChat, UserMessage, FileContentWithMimeType
from core.config import EMERGENT_LLM_KEY

logger = logging.getLogger(__name__)


async def verify_serial_number_in_image(image_url: str, expected_serial: str) -> dict:
    """
    Use AI (Gemini Vision) to verify if the serial number in an image matches the expected serial number.
    Returns a dict with:
    - verified: bool - True if serial number matches
    - confidence: float - Confidence level (0-1)
    - extracted_serial: str - The serial number found in the image (if any)
    - message: str - Human-readable message
    """
    temp_file_path = None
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
        
        prompt = f"""Analyze this image of a mobile phone carefully.

TASK: Find and read ANY serial number, IMEI number, or identification code visible in the image.

Expected serial number to match: {expected_serial}

INSTRUCTIONS:
1. Look for serial numbers on labels, stickers, screens, or printed text
2. Extract the EXACT characters you see - do not guess or auto-correct
3. Compare what you found with the expected serial number above

RESPOND IN THIS EXACT FORMAT (each on its own line):
FOUND_SERIAL: [exact serial number you found, or NOT_FOUND if nothing visible]
MATCH: [YES if matches expected exactly, NO if different, PARTIAL if similar but not exact, UNCLEAR if cannot read]
CONFIDENCE: [HIGH if clearly readable, MEDIUM if somewhat visible, LOW if hard to read]
EXPLANATION: [brief reason for your assessment]

IMPORTANT: 
- Only respond YES for MATCH if the found serial EXACTLY matches "{expected_serial}"
- If you cannot find or read any serial number, respond with NOT_FOUND and MATCH: NO
- Be strict - partial matches should be PARTIAL, not YES"""

        # Extract base64 data and determine content type
        if image_url.startswith('data:'):
            # Parse data URL: data:image/png;base64,<data>
            parts = image_url.split(',', 1)
            base64_data = parts[1] if len(parts) > 1 else image_url
            
            # Extract mime type
            mime_type = 'image/jpeg'
            if 'image/png' in parts[0]:
                mime_type = 'image/png'
            elif 'image/webp' in parts[0]:
                mime_type = 'image/webp'
            
            # Decode base64 and save to temp file
            image_bytes = base64.b64decode(base64_data)
            
            # Determine file extension
            ext = '.jpg'
            if mime_type == 'image/png':
                ext = '.png'
            elif mime_type == 'image/webp':
                ext = '.webp'
            
            # Create temp file
            fd, temp_file_path = tempfile.mkstemp(suffix=ext)
            os.close(fd)
            with open(temp_file_path, 'wb') as f:
                f.write(image_bytes)
            
            logger.info(f"Saved image to temp file: {temp_file_path}, mime: {mime_type}, size: {len(image_bytes)} bytes")
        else:
            # For URL-based images, download first
            import httpx
            with httpx.Client() as client:
                img_response = client.get(image_url)
                image_bytes = img_response.content
            
            mime_type = 'image/jpeg'
            fd, temp_file_path = tempfile.mkstemp(suffix='.jpg')
            os.close(fd)
            with open(temp_file_path, 'wb') as f:
                f.write(image_bytes)
            
            logger.info(f"Downloaded image to temp file: {temp_file_path}, size: {len(image_bytes)} bytes")
        
        # Create FileContentWithMimeType for image
        image_file = FileContentWithMimeType(
            file_path=temp_file_path,
            mime_type=mime_type
        )
        
        # Send message with image
        logger.info("Sending image to Gemini for analysis...")
        response = await chat.send_message(
            UserMessage(text=prompt, file_contents=[image_file])
        )
        
        # Get response text
        response_text = response.text if hasattr(response, 'text') else str(response)
        logger.info(f"AI Response received: {response_text[:500]}...")
        
        # Parse response - be more flexible with parsing
        lines = response_text.strip().split('\n')
        found_serial = ''
        match_status = 'UNCLEAR'
        confidence = 'LOW'
        explanation = ''
        
        for line in lines:
            line_upper = line.upper().strip()
            if 'FOUND_SERIAL:' in line_upper or line_upper.startswith('FOUND_SERIAL'):
                # Extract value after the colon
                if ':' in line:
                    found_serial = line.split(':', 1)[1].strip()
            elif 'MATCH:' in line_upper or line_upper.startswith('MATCH'):
                if ':' in line:
                    match_value = line.split(':', 1)[1].strip().upper()
                    # Clean up the match value
                    if 'YES' in match_value:
                        match_status = 'YES'
                    elif 'NO' in match_value:
                        match_status = 'NO'
                    elif 'PARTIAL' in match_value:
                        match_status = 'PARTIAL'
                    else:
                        match_status = 'UNCLEAR'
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
        
        logger.info(f"Parsed - Found: '{found_serial}', Match: {match_status}, Confidence: {confidence}")
        
        # Convert confidence to score
        confidence_score = {'HIGH': 0.9, 'MEDIUM': 0.6, 'LOW': 0.3}.get(confidence, 0.3)
        
        # Determine result based on match status
        if match_status == 'YES' and confidence_score >= 0.6:
            return {
                'verified': True,
                'confidence': confidence_score,
                'extracted_serial': found_serial,
                'message': f'Serial number verified: {found_serial}',
                'status': 'verified'
            }
        elif match_status == 'PARTIAL':
            return {
                'verified': False,
                'confidence': confidence_score,
                'extracted_serial': found_serial,
                'message': f'Partial match found: {found_serial}. Manual review recommended.',
                'status': 'needs_review'
            }
        elif match_status == 'NO':
            return {
                'verified': False,
                'confidence': confidence_score,
                'extracted_serial': found_serial,
                'message': f'Serial number mismatch. Found: {found_serial}, Expected: {expected_serial}',
                'status': 'failed'
            }
        else:
            # UNCLEAR or unparseable
            return {
                'verified': False,
                'confidence': confidence_score,
                'extracted_serial': found_serial,
                'message': 'Could not clearly read serial number. Manual review required.',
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
    finally:
        # Clean up temp file
        if temp_file_path and os.path.exists(temp_file_path):
            try:
                os.unlink(temp_file_path)
            except:
                pass
