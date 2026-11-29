import pytest

from webdav_knowledge_mcp import documents, server


def test_markdown_keeps_original_lines_and_section_context():
    from webdav_knowledge_mcp.markdown import markdown_blocks

    source = (
        '---\r\ntitle: 控制\r\n---\r\n\r\n# 控制 **笔记**\r\n\r\n'
        '参见[模型][ref]。\r\n\r\n观测器\r\n------\r\n\r\n'
        '```python\r\n# 这是注释，不是标题\r\nx = 1\r\n```\r\n\r\n'
        '$$\r\nx = A x\r\n\r\ny = C x\r\n$$\r\n\r\n[ref]: https://example.test/model\r\n'
    )
    blocks = markdown_blocks(source)
    assert [block['kind'] for block in blocks] == [
        'frontmatter', 'heading', 'paragraph', 'heading', 'code', 'math',
    ]
    assert blocks[2]['links'] == [{'label': '模型', 'href': 'https://example.test/model'}]
    assert blocks[4]['language'] == 'python'
    assert blocks[4]['heading_path'] == [
        {'level': 1, 'title': '控制 笔记', 'line': 5},
        {'level': 2, 'title': '观测器', 'line': 9},
    ]
    for block in blocks:
        assert block['content'] == ''.join(
            source.splitlines(keepends=True)[block['start_line'] - 1:block['end_line']]
        )
    assert blocks[-1]['end_line'] == 21


def test_empty_input_and_no_frontmatter():
    from webdav_knowledge_mcp.markdown import markdown_blocks

    assert markdown_blocks('') == []
    assert [b['kind'] for b in markdown_blocks('# 标题\n\n`inline code`\n')] == ['heading', 'paragraph']


def test_search_and_markdown_number_the_same_physical_lines():
    from webdav_knowledge_mcp.content import find_snippets
    from webdav_knowledge_mcp.markdown import heading_lookup

    source = '# 上节\n行内\u2028分隔符\n\n## 下节\n定位目标\n'
    hit = find_snippets(source, '目标')[0]
    assert hit['line'] == 5
    assert heading_lookup(source)(hit['line'])[-1]['title'] == '下节'


def test_paginated_markdown_does_not_split_an_oversized_code_block(monkeypatch):
    class Fixture:
        def read_file(self, path, max_bytes):
            source = '# Notes\n\n```python\n' + 'x' * 2000 + '\n```\n\nNext.\n'
            return {'path': path, 'content': source, 'byte_count': len(source)}

    monkeypatch.setattr(documents.Settings, 'from_env', lambda: None)
    monkeypatch.setattr(documents, 'NutstoreWebDAV', lambda _: Fixture())
    first = server.read_markdown('notes.md', max_blocks=1)
    assert first['next_block'] == 2 and first['blocks'][0]['kind'] == 'heading'
    second = server.read_markdown('notes.md', start_block=2, max_output_chars=1024)
    assert second['blocks'] == [] and second['next_block'] == 3
    assert second['omitted_block'] == {'kind': 'code', 'start_line': 3, 'end_line': 5}
    assert server.read_markdown('notes.md', start_block=3)['blocks'][0]['content'] == 'Next.\n'
    with pytest.raises(ValueError, match='Markdown'):
        server.read_markdown('notes.txt')
