/**
 * Image compression utility for reducing upload size
 * Compresses images before upload to reduce bandwidth and storage
 * Adds a timestamp watermark (date + time IST) at the bottom of every photo
 */

/**
 * Get current IST date+time string
 */
const getISTTimestamp = () => {
  const now = new Date();
  // IST = UTC + 5:30
  const istMs = now.getTime() + (5 * 60 + 30) * 60 * 1000;
  const ist = new Date(istMs);
  const dd = String(ist.getUTCDate()).padStart(2, '0');
  const mm = String(ist.getUTCMonth() + 1).padStart(2, '0');
  const yyyy = ist.getUTCFullYear();
  let hh = ist.getUTCHours();
  const min = String(ist.getUTCMinutes()).padStart(2, '0');
  const sec = String(ist.getUTCSeconds()).padStart(2, '0');
  const ampm = hh >= 12 ? 'PM' : 'AM';
  hh = hh % 12 || 12;
  return `${dd}/${mm}/${yyyy}  ${hh}:${min}:${sec} ${ampm} IST`;
};

/**
 * Draw timestamp watermark at the bottom of a canvas
 */
const drawTimestamp = (ctx, width, height) => {
  const text = getISTTimestamp();
  const barHeight = Math.max(28, Math.round(height * 0.04));
  const fontSize = Math.max(14, Math.round(barHeight * 0.55));

  // Semi-transparent black bar at bottom
  ctx.fillStyle = 'rgba(0, 0, 0, 0.6)';
  ctx.fillRect(0, height - barHeight, width, barHeight);

  // White text
  ctx.fillStyle = '#ffffff';
  ctx.font = `bold ${fontSize}px monospace`;
  ctx.textBaseline = 'middle';
  ctx.textAlign = 'center';
  ctx.fillText(text, width / 2, height - barHeight / 2);
};

/**
 * Compress an image file to a smaller size and add timestamp watermark
 * @param {File} file - The image file to compress
 * @param {Object} options - Compression options
 * @param {number} options.maxWidth - Maximum width (default: 1200)
 * @param {number} options.maxHeight - Maximum height (default: 1200)
 * @param {number} options.quality - JPEG quality 0-1 (default: 0.7)
 * @returns {Promise<string>} - Base64 data URL of compressed image with timestamp
 */
export const compressImage = (file, options = {}) => {
  const {
    maxWidth = 1200,
    maxHeight = 1200,
    quality = 0.7
  } = options;

  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    
    reader.onload = (event) => {
      const img = new Image();
      
      img.onload = () => {
        // Calculate new dimensions while maintaining aspect ratio
        let { width, height } = img;
        
        if (width > maxWidth) {
          height = (height * maxWidth) / width;
          width = maxWidth;
        }
        
        if (height > maxHeight) {
          width = (width * maxHeight) / height;
          height = maxHeight;
        }
        
        // Create canvas and draw resized image
        const canvas = document.createElement('canvas');
        canvas.width = width;
        canvas.height = height;
        
        const ctx = canvas.getContext('2d');
        ctx.drawImage(img, 0, 0, width, height);
        
        // Add timestamp watermark at bottom
        drawTimestamp(ctx, width, height);
        
        // Convert to compressed JPEG
        const compressedDataUrl = canvas.toDataURL('image/jpeg', quality);
        
        // Log compression stats
        const originalSize = event.target.result.length;
        const compressedSize = compressedDataUrl.length;
        const savings = ((1 - compressedSize / originalSize) * 100).toFixed(1);
        console.log(`Image compressed: ${(originalSize/1024).toFixed(1)}KB → ${(compressedSize/1024).toFixed(1)}KB (${savings}% smaller)`);
        
        resolve(compressedDataUrl);
      };
      
      img.onerror = () => {
        reject(new Error('Failed to load image'));
      };
      
      img.src = event.target.result;
    };
    
    reader.onerror = () => {
      reject(new Error('Failed to read file'));
    };
    
    reader.readAsDataURL(file);
  });
};

/**
 * Compress multiple images
 * @param {FileList|File[]} files - Array of image files
 * @param {Object} options - Compression options
 * @returns {Promise<string[]>} - Array of base64 data URLs
 */
export const compressImages = async (files, options = {}) => {
  const fileArray = Array.from(files);
  const compressed = await Promise.all(
    fileArray.map(file => compressImage(file, options))
  );
  return compressed;
};

/**
 * Get estimated file size from base64 string
 * @param {string} base64 - Base64 data URL
 * @returns {number} - Estimated size in bytes
 */
export const getBase64Size = (base64) => {
  // Remove data URL prefix if present
  const base64Data = base64.split(',')[1] || base64;
  return Math.ceil((base64Data.length * 3) / 4);
};

/**
 * Format bytes to human readable string
 * @param {number} bytes - Size in bytes
 * @returns {string} - Formatted string (e.g., "1.5 MB")
 */
export const formatFileSize = (bytes) => {
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
};
