import { apiRequest } from './apiClient.js';

const MAX_IMAGE_BYTES = 8 * 1024 * 1024;
const ALLOWED_IMAGE_TYPES = new Set(['image/jpeg', 'image/png', 'image/webp']);

/** Upload an optimized image to the signed HunarLink Cloudinary product folder. */
export async function uploadCloudinaryProductImage(file, token) {
  if (!file || !ALLOWED_IMAGE_TYPES.has(file.type)) {
    throw new Error('Choose a JPG, PNG, or WebP image.');
  }
  if (file.size > MAX_IMAGE_BYTES) {
    throw new Error('Image is too large after optimization (maximum 8 MB).');
  }

  const signed = await apiRequest('/api/v1/media/cloudinary/signature', {
    method: 'POST',
    body: {},
    token
  });
  const form = new FormData();
  form.append('file', file);
  form.append('api_key', signed.api_key);
  form.append('timestamp', String(signed.timestamp));
  form.append('signature', signed.signature);
  form.append('folder', signed.folder);
  form.append('public_id', signed.public_id);
  form.append('overwrite', String(signed.overwrite));

  const response = await fetch(signed.upload_url, { method: 'POST', body: form });
  const payload = await response.json().catch(() => null);
  if (!response.ok || !payload?.secure_url) {
    throw new Error(payload?.error?.message || 'Cloudinary could not store this image. Please try again.');
  }

  const uploadedUrl = new URL(payload.secure_url);
  if (
    uploadedUrl.protocol !== 'https:' ||
    uploadedUrl.hostname !== 'res.cloudinary.com' ||
    !uploadedUrl.pathname.startsWith(`/${signed.cloud_name}/image/upload/`)
  ) {
    throw new Error('Cloudinary returned an unexpected image URL.');
  }
  // Let Cloudinary serve the best browser-supported format and quality.
  return payload.secure_url.replace('/image/upload/', '/image/upload/f_auto,q_auto/');
}
