"""Compression for the mixer's HTTP answers.

JSON and the page's own code are text and shrink four to five times under gzip (a 293 KB session answer is about
65 KB), so the page opens faster even on loopback, and much faster over a LAN or a tunnel. Audio, video and images
are already compressed or too large to be worth it, so they are sent as they are, with Range support."""
import gzip
import threading
from collections import OrderedDict

MIN_BYTES = 1024                     # smaller answers cost more to compress than they save
TEXT_TYPES = ('application/json', 'text/', 'application/javascript', 'image/svg+xml', 'application/xml')
_CACHE = OrderedDict()               # (path, etag) -> gzipped bytes of a page file
_CACHE_MAX_BYTES = 16 * 1024 * 1024
_cache_bytes = 0
_lock = threading.Lock()


def accepts_gzip(header):
    """True when an Accept-Encoding header allows gzip (and does not refuse it with q=0)."""
    for part in (header or '').split(','):
        bits = [b.strip() for b in part.split(';')]
        if bits[0].lower() in ('gzip', '*'):
            q = next((b[2:] for b in bits[1:] if b.lower().startswith('q=')), '1')
            try:
                return float(q) > 0
            except ValueError:
                return True
    return False


def wants_gzip(accept, ctype, size):
    """Compress this answer? Text types of at least MIN_BYTES, for a client that accepts gzip."""
    return size >= MIN_BYTES and accepts_gzip(accept) and (ctype or '').lower().startswith(TEXT_TYPES)


def gzip_bytes(data, level=6):
    # mtime=0 keeps the output identical for identical input (stable for tests and caches)
    return gzip.compress(bytes(data), compresslevel=level, mtime=0)


def gzip_file(path, etag):
    """The gzipped bytes of a page file, compressed once per version (etag) and kept in a small LRU."""
    global _cache_bytes
    key = (path, etag)
    with _lock:
        hit = _CACHE.get(key)
        if hit is not None:
            _CACHE.move_to_end(key)
            return hit
    with open(path, 'rb') as fh:
        data = gzip_bytes(fh.read(), level=9)
    with _lock:
        for k in [k for k in _CACHE if k[0] == path]:     # an older version of the same file
            _cache_bytes -= len(_CACHE.pop(k))
        _CACHE[key] = data
        _cache_bytes += len(data)
        while _cache_bytes > _CACHE_MAX_BYTES and _CACHE:
            _cache_bytes -= len(_CACHE.popitem(last=False)[1])
    return data
