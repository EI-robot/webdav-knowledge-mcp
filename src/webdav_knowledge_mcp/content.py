"""Pure text matching. This module performs no I/O."""
import re
from bisect import bisect_left, bisect_right


_LINE_BREAK = re.compile(r'(?<=\n)|(?<=\r)(?!\n)')


def source_lines(text: str) -> list[str]:
    """Split physical document lines while keeping CRLF, LF or CR unchanged."""
    return _LINE_BREAK.split(text)


def validate_keyword(keyword: str) -> None:
    if not isinstance(keyword, str) or not keyword.strip() or len(keyword) > 256 or not keyword.casefold():
        raise ValueError('keyword must contain 1 to 256 characters and cannot be blank.')


def _line_parts(text: str) -> list[tuple[int, str]]:
    parts = []
    offset = 0
    for raw in source_lines(text):
        if raw.endswith('\r\n'):
            content = raw[:-2]
        elif raw.endswith('\n') or raw.endswith('\r'):
            content = raw[:-1]
        else:
            content = raw
        parts.append((offset, content))
        offset += len(raw)
    return parts


def _snippet(content: str, start: int, length: int, limit: int) -> tuple[str, bool]:
    if len(content) <= limit:
        return content, False
    if length >= limit:
        return content[start:start + limit], True
    window = max(0, min(start - (limit - length) // 2, len(content) - limit))
    return content[window:window + limit], True


def iter_snippets(text: str, keyword: str, *, max_snippet_chars: int = 200):
    validate_keyword(keyword)
    if isinstance(max_snippet_chars, bool) or not isinstance(max_snippet_chars, int) or max_snippet_chars < 1:
        raise ValueError('max_snippet_chars must be a positive integer.')
    needle = keyword.casefold()
    haystack = text.casefold()
    cursor = haystack.find(needle)
    if cursor < 0:
        return
    origin = None
    if len(haystack) != len(text):
        origin = [index for index, char in enumerate(text) for _ in char.casefold()]
    lines = _line_parts(text)
    offsets = [offset for offset, _ in lines]
    while cursor >= 0:
        folded_end = cursor + len(needle)
        start = cursor if origin is None else origin[cursor]
        end = folded_end if origin is None else origin[folded_end - 1] + 1
        line_index = bisect_right(offsets, start) - 1
        line_start, content = lines[line_index]
        overlap_start = min(start - line_start, len(content))
        overlap_length = min(end - line_start, len(content)) - overlap_start
        snippet, truncated = _snippet(content, overlap_start, overlap_length, max_snippet_chars)
        yield {'line': line_index + 1, 'snippet': snippet, 'snippet_truncated': truncated}
        resume = folded_end if origin is None else bisect_left(origin, end, lo=folded_end)
        cursor = haystack.find(needle, resume)


def find_snippets(text: str, keyword: str, *, max_snippet_chars: int = 200) -> list[dict]:
    return list(iter_snippets(text, keyword, max_snippet_chars=max_snippet_chars))
