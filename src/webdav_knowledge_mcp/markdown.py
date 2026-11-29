"""Parse Markdown into source spans without rendering or following links."""
import json
from bisect import bisect_right

from markdown_it import MarkdownIt
from mdit_py_plugins.dollarmath import dollarmath_plugin
from mdit_py_plugins.front_matter import front_matter_plugin

from .content import source_lines


MARKDOWN_SUFFIXES = {'.md', '.markdown'}
BLOCK_TYPES = {
    'heading_open': 'heading',
    'paragraph_open': 'paragraph',
    'fence': 'code',
    'code_block': 'code',
    'math_block': 'math',
    'math_block_label': 'math',
    'front_matter': 'frontmatter',
    'bullet_list_open': 'list',
    'ordered_list_open': 'list',
    'blockquote_open': 'blockquote',
    'table_open': 'table',
    'hr': 'separator',
    'html_block': 'html',
}
def _tokens(source):
    return (
        MarkdownIt('commonmark').enable('table')
        .use(front_matter_plugin).use(dollarmath_plugin)
        .parse(source)
    )


def _inline_text(token):
    if token.type in ('text', 'code_inline', 'math_inline', 'math_inline_double', 'image'):
        return token.content
    return ' ' if token.type in ('softbreak', 'hardbreak') else ''


def _heading(token, inline, path):
    level = int(token.tag[1:])
    while path and path[-1]['level'] >= level:
        path.pop()
    label = ''.join(_inline_text(child) for child in inline.children or [])
    path.append({'level': level, 'title': label.strip()[:200], 'line': token.map[0] + 1})


def _links(tokens):
    links = []
    for token in tokens:
        href = None
        label = []
        for child in token.children or []:
            if child.type == 'link_open':
                href = child.attrGet('href')
                label = []
            elif href is not None and child.type == 'link_close':
                links.append({'label': ''.join(label), 'href': href})
                href = None
            elif href is not None:
                label.append(_inline_text(child))
    return links


def markdown_blocks(source):
    """Return whole top-level blocks with 1-based inclusive source line ranges."""
    tokens = _tokens(source)
    lines = source_lines(source)
    heading_path = []
    blocks = []
    for index, token in enumerate(tokens):
        kind = BLOCK_TYPES.get(token.type)
        if token.level != 0 or token.map is None or kind is None:
            continue
        start, end = token.map
        if kind == 'heading':
            _heading(token, tokens[index + 1], heading_path)
        close = index + 1
        if token.nesting == 1:
            while close < len(tokens) and tokens[close].level > token.level:
                close += 1
        block = {
            'kind': kind, 'start_line': start + 1, 'end_line': end,
            'heading_path': heading_path.copy(), 'content': ''.join(lines[start:end]),
            'links': _links(tokens[index + 1:close]),
        }
        if token.type == 'fence':
            block['language'] = token.info.strip().split(maxsplit=1)[0] if token.info.strip() else ''
        blocks.append(block)
    return blocks


def heading_lookup(source):
    """Build a lookup for Markdown hit line numbers in an indexed document."""
    tokens = _tokens(source)
    lines = []
    paths = []
    path = []
    for index, token in enumerate(tokens):
        if token.type == 'heading_open' and token.level == 0 and token.map is not None:
            lines.append(token.map[0] + 1)
            _heading(token, tokens[index + 1], path)
            paths.append(path.copy())

    def lookup(line):
        index = bisect_right(lines, line) - 1
        return paths[index] if index >= 0 else []

    return lookup


def block_page(source, start_block, max_blocks, max_output_chars):
    """Page over complete blocks. Mark oversize blocks with their source range."""
    blocks = markdown_blocks(source)
    page = []
    remaining = max_output_chars
    cursor = start_block - 1
    omitted = None
    while cursor < len(blocks) and len(page) < max_blocks:
        block = blocks[cursor]
        size = len(json.dumps(block, ensure_ascii=False))
        if size > remaining:
            if not page:
                omitted = {key: block[key] for key in ('kind', 'start_line', 'end_line')}
                cursor += 1
            break
        page.append(block)
        remaining -= size
        cursor += 1
    next_block = cursor + 1 if cursor < len(blocks) else None
    return {
        'blocks': page, 'total_blocks': len(blocks), 'next_block': next_block,
        'omitted_block': omitted, 'truncated': next_block is not None or omitted is not None,
    }
