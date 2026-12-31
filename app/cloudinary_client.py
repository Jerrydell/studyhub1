"""Signed Cloudinary uploads. Browsers upload directly, so large pages never pass through Vercel."""

import hashlib
import hmac
import json
import os
import time
import urllib.parse
import urllib.request
from urllib.parse import unquote, urlsplit

FOLDER = 'studyhub/past-papers'
ALLOWED_FORMATS = 'jpg,jpeg,png,webp'
MAX_BYTES = 10 * 1024 * 1024


class CloudinaryError(Exception):
    """Message is safe to show to admins."""


def credentials():
    """(cloud name, api key, api secret) from CLOUDINARY_URL, or None."""
    parts = urlsplit(os.environ.get('CLOUDINARY_URL', ''))
    if parts.scheme != 'cloudinary' or not (parts.hostname and parts.username and parts.password):
        return None
    # netloc keeps the cloud name's case
    return parts.netloc.rsplit('@', 1)[1], unquote(parts.username), unquote(parts.password)


def _require():
    found = credentials()
    if not found:
        raise CloudinaryError('Image uploads are not set up. Add CLOUDINARY_URL in Vercel.')
    return found


def sign(params, secret):
    text = '&'.join(f'{k}={params[k]}' for k in sorted(params)) + secret
    return hashlib.sha1(text.encode()).hexdigest()


def upload_fields():
    """What the browser needs for one signed upload. The secret is not included."""
    cloud, key, secret = _require()
    params = {'allowed_formats': ALLOWED_FORMATS, 'folder': FOLDER, 'timestamp': int(time.time())}
    return {'url': f'https://api.cloudinary.com/v1_1/{cloud}/image/upload',
            'fields': {**params, 'api_key': key, 'signature': sign(params, secret)},
            'max_bytes': MAX_BYTES}


def verified_upload(data):
    """Check that an upload result really came from our Cloudinary account."""
    cloud, _, secret = _require()
    public_id = str(data.get('public_id', ''))
    version = str(data.get('version', ''))
    url = str(data.get('secure_url', ''))
    expected = sign({'public_id': public_id, 'version': version}, secret)
    if not (hmac.compare_digest(expected, str(data.get('signature', '')))
            and public_id.startswith(FOLDER + '/') and len(public_id) <= 255 and len(url) <= 500
            and url.startswith(f'https://res.cloudinary.com/{cloud}/image/upload/')
            and f'/v{version}/{public_id}.' in url):
        raise CloudinaryError('The upload could not be verified.')
    width, height = data.get('width'), data.get('height')
    return {'public_id': public_id, 'url': url,
            'width': width if isinstance(width, int) else 0,
            'height': height if isinstance(height, int) else 0}


def destroy(public_id):
    """Delete an image and its cached copies."""
    cloud, key, secret = _require()
    params = {'invalidate': 'true', 'public_id': public_id, 'timestamp': int(time.time())}
    body = urllib.parse.urlencode({**params, 'api_key': key, 'signature': sign(params, secret)}).encode()
    try:
        with urllib.request.urlopen(
                f'https://api.cloudinary.com/v1_1/{cloud}/image/destroy', body, timeout=15) as response:
            result = json.load(response).get('result')
    except Exception as error:
        raise CloudinaryError('Cloudinary could not be reached. Nothing was removed.') from error
    if result not in ('ok', 'not found'):
        raise CloudinaryError('Cloudinary refused to delete the image.')


def delivery_url(url, width):
    """A resized, automatically compressed version of an uploaded image."""
    return url.replace('/image/upload/', f'/image/upload/f_auto,q_auto,c_limit,w_{width}/', 1)
