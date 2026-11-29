import asyncio
import io
import json
import os
import sqlite3
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject

from webdav_knowledge_mcp import server
from webdav_knowledge_mcp.config import Settings
from webdav_knowledge_mcp.index import DocumentIndex
from test_index import indexed_dav


def make_pdf(pages, *, password=None):
    """Make real PDF text, CJK via ToUnicode, or an image-only page."""
    writer = PdfWriter()
    for page_content in pages:
        page = writer.add_blank_page(width=200, height=150)
        stream = DecodedStreamObject()
        if page_content is None:
            image = DecodedStreamObject()
            image.update({
                NameObject('/Type'): NameObject('/XObject'),
                NameObject('/Subtype'): NameObject('/Image'),
                NameObject('/Width'): NumberObject(1),
                NameObject('/Height'): NumberObject(1),
                NameObject('/ColorSpace'): NameObject('/DeviceGray'),
                NameObject('/BitsPerComponent'): NumberObject(8),
            })
            image.set_data(b'\x00')
            page[NameObject('/Resources')] = DictionaryObject({
                NameObject('/XObject'): DictionaryObject({
                    NameObject('/Im1'): writer._add_object(image),
                }),
            })
            stream.set_data(b'q 40 0 0 40 10 40 cm /Im1 Do Q')
        else:
            font = DictionaryObject({
                NameObject('/Type'): NameObject('/Font'),
                NameObject('/Subtype'): NameObject('/Type1'),
                NameObject('/BaseFont'): NameObject('/Helvetica'),
            })
            if not page_content.isascii():
                alphabet = {char: index for index, char in enumerate(dict.fromkeys(page_content), 65)}
                assert len(alphabet) < 62
                unicode_map = ' '.join(
                    f'<{index:02X}> <{char.encode("utf-16-be").hex().upper()}>'
                    for char, index in alphabet.items()
                )
                cmap = DecodedStreamObject()
                cmap.set_data(
                    f'begincmap 1 begincodespacerange <00> <FF> endcodespacerange '
                    f'{len(alphabet)} beginbfchar {unicode_map} endbfchar endcmap'.encode()
                )
                font[NameObject('/ToUnicode')] = writer._add_object(cmap)
                operand = '<' + bytes(alphabet[char] for char in page_content).hex() + '>'
            else:
                operand = '(' + page_content.replace('(', '\\(').replace(')', '\\)') + ')'
            page[NameObject('/Resources')] = DictionaryObject({
                NameObject('/Font'): DictionaryObject({NameObject('/F1'): writer._add_object(font)}),
            })
            stream.set_data(f'BT /F1 12 Tf 20 100 Td {operand} Tj ET'.encode())
        page[NameObject('/Contents')] = writer._add_object(stream)
    if password:
        writer.encrypt(password)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_read_pdf_pages_pagination_and_image_only(indexed_dav):
    files, _, _ = indexed_dav
    files['notes/paper.PDF'] = [make_pdf(['Motion control', '运动控制', None]), '"p1"']
    first = server.read_pdf('notes/paper.PDF', max_pages=1)
    assert first['total_pages'] == 3
    assert first['pages'] == [{'page': 1, 'text': 'Motion control'}]
    assert first['next_page'] == 2 and first['truncated']
    remainder = server.read_pdf('notes/paper.PDF', start_page=first['next_page'])
    assert remainder['pages'] == [{'page': 2, 'text': '运动控制'}, {'page': 3, 'text': ''}]
    assert remainder['empty_pages'] == [3] and remainder['status'] == 'partial_text'
    last = server.read_pdf('notes/paper.PDF', start_page=3)
    assert last['status'] == 'no_extractable_text' and last['empty_pages'] == [3]
    assert not last['truncated']
    with pytest.raises(ValueError, match='page count'):
        server.read_pdf('notes/paper.PDF', start_page=4)
    with pytest.raises(ValueError, match='supported text file'):
        server.read_file('notes/paper.PDF')


def test_read_pdf_reports_size_encryption_and_damage(indexed_dav):
    files, _, _ = indexed_dav
    files['notes/encrypted.pdf'] = [make_pdf(['secret'], password='dummy'), '"p1"']
    files['notes/damaged.pdf'] = [b'%PDF-1.7\ninvalid body', '"p2"']
    with pytest.raises(ValueError, match='Encrypted'):
        server.read_pdf('notes/encrypted.pdf')
    with pytest.raises(ValueError, match='Invalid or unreadable PDF'):
        server.read_pdf('notes/damaged.pdf')
    with pytest.raises(ValueError, match='byte limit'):
        server.read_pdf('notes/encrypted.pdf', max_bytes=64)


def test_character_budget_preserves_whole_pages(indexed_dav):
    files, _, _ = indexed_dav
    files['notes/paper.pdf'] = [make_pdf(['one', 'second']), '"p1"']
    first = server.read_pdf('notes/paper.pdf', max_chars=4)
    assert first['pages'] == [{'page': 1, 'text': 'one'}] and first['next_page'] == 2
    with pytest.raises(ValueError, match='character limit'):
        server.read_pdf('notes/paper.pdf', start_page=2, max_chars=4)


def test_parser_has_wall_clock_timeout():
    from webdav_knowledge_mcp.pdf import PdfExtractionError, extract_pdf

    with pytest.raises(PdfExtractionError, match='time limit'):
        extract_pdf(make_pdf(['Motion control']), timeout=0.001)


def test_pdf_index_keeps_page_boundaries_updates_and_removes_pages(indexed_dav):
    files, calls, flags = indexed_dav
    files['notes/paper.pdf'] = [make_pdf(['alpha', '运动控制', 'beta']), 'pdf-v1']
    flags['no_dav_etag'] = True
    report = server.sync_index('notes')
    assert report['added'] == 2 and not report['incomplete']
    calls.clear()
    hits = server.search_index('控制', 'notes')['matches']
    assert any(hit['path'] == 'notes/a.md' and hit['line'] == 1 for hit in hits)
    assert {
        'path': 'notes/paper.pdf', 'page': 2, 'snippet': '运动控制', 'snippet_truncated': False,
    } in hits
    assert not server.search_index('控制beta', 'notes')['matches']
    assert not calls

    unchanged = server.sync_index('notes')
    assert unchanged['unchanged'] == 2 and unchanged['downloaded_bytes'] == 0
    assert ('GET', 'notes/paper.pdf', 'pdf-v1') in calls
    files['notes/paper.pdf'] = [make_pdf(['replacement on page one']), 'pdf-v2']
    assert server.sync_index('notes')['updated'] == 1
    assert not any(hit['path'].endswith('.pdf') for hit in server.search_index('控制', 'notes')['matches'])
    assert server.search_index('replacement', 'notes')['matches'][0]['page'] == 1
    del files['notes/paper.pdf']
    assert server.sync_index('notes')['removed'] == 1
    assert not server.search_index('replacement', 'notes')['matches']


def test_pdf_index_reports_page_limit_and_ocr_needed_without_invalidating_text(indexed_dav):
    files, _, _ = indexed_dav
    files['notes/image.pdf'] = [make_pdf([None]), '"scan"']
    files['notes/long.pdf'] = [make_pdf(['first', 'second']), '"long"']
    report = server.sync_index('notes', max_pdf_pages=1)
    assert report['indexed_documents'] == 1 and report['incomplete']
    assert {e['path']: e['reason'] for e in report['file_errors']} == {
        'notes/image.pdf': 'pdf_no_extractable_text', 'notes/long.pdf': 'pdf_page_limit',
    }
    assert server.search_index('second', 'notes')['matches'] == []


def test_legacy_index_requires_pdf_sync_but_keeps_text_results(indexed_dav):
    files, calls, _ = indexed_dav
    assert server.sync_index('notes')['indexed_documents'] == 1
    db = DocumentIndex(Settings.from_env()).database
    connection = sqlite3.connect(db)
    try:
        # Recreate pre-PDF schema using existing text rows.
        connection.execute('DROP TABLE pdf_pages')
        connection.executescript("""
            CREATE TABLE legacy_sync (
                scope TEXT PRIMARY KEY, revision INTEGER NOT NULL, synced_at TEXT NOT NULL,
                complete_at TEXT, reasons TEXT NOT NULL
            );
            INSERT INTO legacy_sync SELECT scope, revision, synced_at, complete_at, reasons FROM sync_state;
            DROP TABLE sync_state;
            ALTER TABLE legacy_sync RENAME TO sync_state;
        """)
        connection.commit()
    finally:
        connection.close()
    old = server.search_index('控制', 'notes')
    assert old['matches'][0]['path'] == 'notes/a.md' and old['incomplete']
    assert old['coverage_reasons'] == ['pdf_sync_required']
    assert old['last_complete_sync_at'] is None
    files['notes/paper.pdf'] = [make_pdf(['pdf marker']), '"p1"']
    calls.clear()
    updated = server.sync_index('notes')
    assert updated['added'] == 1 and updated['unchanged'] == 1 and not updated['incomplete']
    assert server.search_index('pdf marker', 'notes')['matches'][0]['page'] == 1
    assert ('GET', 'notes/a.md', None) not in calls


def test_mixed_pdf_page_warning_survives_304(indexed_dav):
    files, calls, flags = indexed_dav
    files['notes/mixed.pdf'] = [make_pdf(['searchable', None]), 'mixed-v1']
    flags['no_dav_etag'] = True
    assert server.sync_index('notes')['pdf_documents_with_empty_pages'] == 1
    calls.clear()
    cached = server.sync_index('notes')
    assert cached['pdf_documents_with_empty_pages'] == 1
    assert cached['downloaded_bytes'] == 0 and ('GET', 'notes/mixed.pdf', 'mixed-v1') in calls
    hit = server.search_index('searchable', 'notes')
    assert hit['pdf_documents_with_empty_pages'] == 1 and hit['matches'][0]['page'] == 1


def test_pdf_tools_through_mcp_session(indexed_dav):
    files, _, _ = indexed_dav
    files['notes/paper.pdf'] = [make_pdf(['background', '中文检索标记']), '"p1"']

    async def run():
        params = StdioServerParameters(
            command=sys.executable, args=['-m', 'webdav_knowledge_mcp.server'], env=dict(os.environ),
        )
        async with stdio_client(params) as streams, ClientSession(*streams) as session:
            await session.initialize()

            async def call(name, **args):
                result = await session.call_tool(name, args)
                assert not result.isError
                return json.loads(result.content[0].text)

            assert (await call('sync_index', path='notes'))['indexed_documents'] == 2
            hit = (await call('search_index', path='notes', keyword='检索标记'))['matches'][0]
            assert hit['path'] == 'notes/paper.pdf' and hit['page'] == 2
            result = await call('read_pdf', path=hit['path'], start_page=hit['page'], max_pages=1)
            assert result['pages'] == [{'page': 2, 'text': hit['snippet']}]

    asyncio.run(run())
