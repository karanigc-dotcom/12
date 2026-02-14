"""AI-powered serial number verification service."""
import logging
import uuid
import base64
import tempfile
import os
from emergentintegrations.llm.chat import LlmChat, UserMessage, FileContentWithMimeType
from core.config import EMERGENT_LLM_KEY

logger = logging.getLogger(__name__)


async def verify_serial_number_in_image(image_url: str, expected_serial: str) -> dict:
    """
    Use AI (GPT-4 Vision) to verify if the serial number in an image matches the expected serial number.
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
        
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"audit-verify-{uuid.uuid4()}",
            system_message="You are an expert at reading serial numbers from product images. Be very careful with similar-looking characters like O/0, I/1/l, etc."
        )
        
        # Use a vision-capable model (Gemini supports file attachments)
        chat.with_model("gemini", "gemini-2.0-flash")
        
        prompt = f"""I need you to:
1. Look at this image of a mobile phone
2. Find and read the serial number visible in the image (it may be on a label, screen, or sticker)
3. Compare it to the expected serial number: {expected_serial}

Please respond in this exact format:
FOUND_SERIAL: [the serial number you found, or "NOT_FOUND" if you cannot read it]
MATCH: [YES if it matches expected, NO if different, PARTIAL if partially matches, UNCLEAR if cannot determine]
CONFIDENCE: [HIGH, MEDIUM, or LOW]
EXPLANATION: [brief explanation of your finding]

Be very careful with similar-looking characters like O/0, I/1/l, etc."""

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
        
        # Create FileContentWithMimeType for image
        image_file = FileContentWithMimeType(
            file_path=temp_file_path,
            mime_type=mime_type
        )
        
        # Send message with image
        response = await chat.send_message(
            UserMessage(text=prompt, file_contents=[image_file])
        )
        
        response_text = response.text if hasattr(response, 'text') else str(response)
        
        lines = response_text.strip().split('\n')
        found_serial = ''
        match_status = 'UNCLEAR'
        confidence = 'LOW'
        
        for line in lines:
            if line.startswith('FOUND_SERIAL:'):
                found_serial = line.replace('FOUND_SERIAL:', '').strip()
            elif line.startswith('MATCH:'):
                match_status = line.replace('MATCH:', '').strip().upper()
            elif line.startswith('CONFIDENCE:'):
                confidence = line.replace('CONFIDENCE:', '').strip().upper()
        
        confidence_score = {'HIGH': 0.9, 'MEDIUM': 0.6, 'LOW': 0.3}.get(confidence, 0.3)
        
        if match_status == 'YES' and confidence_score >= 0.6:
            return {
                'verified': True,
                'confidence': confidence_score,
                'extracted_serial': found_serial,
                'message': f'Serial number verified: {found_serial}',
                'status': 'verified'
            }
        elif match_status == 'PARTIAL' or (match_status == 'YES' and confidence_score < 0.6):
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
            return {
                'verified': False,
                'confidence': confidence_score,
                'extracted_serial': found_serial,
                'message': 'Could not clearly read serial number. Manual review required.',
                'status': 'needs_review'
            }
            
    except Exception as e:
        logger.error(f"AI verification error: {e}")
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
