import os

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from joey.common import error


class FeedDocument(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    source: str = Field(min_length=1, max_length=300)
    indicators: list[dict] = Field(max_length=1000)


def retrieve():
    url = os.getenv('THREAT_FEED_URL', '')
    if not url.startswith(('http://', 'https://')):
        error(503, 'Threat feed is not configured')
    try:
        timeout = float(os.getenv('THREAT_FEED_TIMEOUT', '3'))
        if not 0 < timeout <= 30:
            raise ValueError('Invalid feed timeout')
        with httpx.Client(timeout=timeout, follow_redirects=False) as client:
            with client.stream('GET', url) as response:
                response.raise_for_status()
                data = bytearray()
                for chunk in response.iter_bytes(chunk_size=65536):
                    data.extend(chunk)
                    if len(data) > 1_000_000:
                        error(503, 'Threat feed exceeds the permitted size')
        return FeedDocument.model_validate_json(data)
    except (httpx.HTTPError, ValidationError, ValueError):
        error(503, 'Threat feed is unavailable or returned invalid data')
