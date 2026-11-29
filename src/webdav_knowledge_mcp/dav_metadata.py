"""Strict Depth: 1 WebDAV directory listings."""
import re
from urllib.parse import unquote, urlsplit


DAV = '{DAV:}'
PROPFIND_BODY = (
    b'<d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/><d:getetag/>'
    b'<d:getlastmodified/><d:getcontentlength/></d:prop></d:propfind>'
)
_QUOTED_TAG = r'"[\x21\x23-\x7e]{0,256}"'
_VALIDATOR = re.compile(rf'(?:W/)?{_QUOTED_TAG}|[!#$&+.^_`|~0-9A-Za-z-]{{1,256}}')


def usable_etag(value):
    """Accept quoted tags and Nutstore's bare tokens. Never accept a wildcard."""
    value = (value or '').strip()
    return value if _VALIDATOR.fullmatch(value) else None


def strong_etag(value):
    return bool(value and re.fullmatch(_QUOTED_TAG, value))


def _status(value):
    parts = (value or '').split()
    if len(parts) < 2 or not parts[0].startswith('HTTP/') or not re.fullmatch(r'[0-9]{3}', parts[1]):
        raise ValueError('Invalid DAV response status.')
    return int(parts[1])


def _properties(response):
    status = response.find(DAV + 'status')
    if status is not None and not 200 <= _status(status.text) < 300:
        raise ValueError('DAV resource status is not successful.')
    props = {}
    successful = status is not None
    for propstat in response.findall(DAV + 'propstat'):
        code = _status(propstat.findtext(DAV + 'status'))
        if code == 404:
            continue  # A server can omit optional properties.
        prop = propstat.find(DAV + 'prop')
        if not 200 <= code < 300 or prop is None:
            raise ValueError('DAV resource properties are incomplete.')
        successful = True
        props.update((child.tag, child) for child in prop)
    if not successful:
        raise ValueError('DAV resource has no successful response.')
    return props


def parse_inventory(tree, request_url):
    """Return validated direct children and their observed metadata."""
    request = urlsplit(request_url)
    expected = unquote(request.path, errors='strict').rstrip('/')
    prefix = expected + '/'
    result = {}
    found_self = False
    for response in tree.findall(DAV + 'response'):
        href = urlsplit(response.findtext(DAV + 'href') or '')
        if (href.scheme or href.netloc) and (href.scheme, href.netloc) != (request.scheme, request.netloc):
            raise ValueError('DAV href points to another origin.')
        if href.query or href.fragment:
            raise ValueError('DAV href contains an unexpected query or fragment.')
        path = unquote(href.path, errors='strict')
        props = _properties(response)
        resource_type = props.get(DAV + 'resourcetype')
        if resource_type is None:
            raise ValueError('DAV inventory is missing a resource type.')
        is_dir = resource_type.find(DAV + 'collection') is not None
        if path in (expected, prefix):
            if found_self or not is_dir:
                raise ValueError('DAV inventory has an invalid collection response.')
            found_self = True
            continue
        name = path[len(prefix):].removesuffix('/')
        if not path.startswith(prefix) or name in ('', '.', '..') or '/' in name or name in result or (
            path.endswith('/') and not is_dir
        ):
            raise ValueError('DAV href is not a unique direct child.')
        length = props.get(DAV + 'getcontentlength')
        modified = props.get(DAV + 'getlastmodified')
        etag = props.get(DAV + 'getetag')
        size_text = (length.text or '').strip() if length is not None else ''
        size = int(size_text) if re.fullmatch(r'[0-9]{1,18}', size_text) else None
        modified_text = (modified.text or '').strip() if modified is not None else ''
        result[name] = {
            'name': name + '/' if is_dir else name,
            'size': size,
            'modified': modified_text or None,
            'etag': usable_etag(etag.text) if etag is not None else None,
        }
    if not found_self:
        raise ValueError('DAV inventory is missing the queried collection.')
    return list(result.values())
