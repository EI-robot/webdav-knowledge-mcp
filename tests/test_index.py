import asyncio
import json
import os
import sys
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote
from xml.sax.saxutils import escape

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from webdav_knowledge_mcp.config import Settings
from webdav_knowledge_mcp import server
from webdav_knowledge_mcp.webdav import NutstoreWebDAV


@pytest.fixture
def indexed_dav(monkeypatch, tmp_path):
    files = {'notes/a.md': ['初始 控制'.encode(), '"a1"']}
    calls = []
    flags = {}

    class Handler(BaseHTTPRequestHandler):
        def do_PROPFIND(self):
            path = unquote(self.path).removeprefix('/dav/')
            calls.append(('PROPFIND', path, None))
            assert self.headers['Depth'] == '1'
            body = self.rfile.read(int(self.headers.get('Content-Length', '0')))
            assert not body or b'getetag' in body
            if flags.get('directory_error'):
                self.send_body(403, b'')
                return
            responses = [] if flags.get('omit_self') else [self.entry(path, is_dir=True)]
            directories = set()
            for name, (body, etag) in sorted(files.items()):
                if not name.startswith(path):
                    continue
                remainder = name[len(path):]
                if '/' in remainder:
                    directories.add(path + remainder.split('/')[0] + '/')
                else:
                    responses.append(self.entry(name, body, None if flags.get('no_dav_etag') else etag))
            responses += [self.entry(name, is_dir=True) for name in sorted(directories)]
            if flags.get('bad_child'):
                responses.append(self.entry(path + 'not-a-child/secret.md', b'x', '"b1"'))
            if flags.get('denied_child'):
                responses.append(
                    f'<d:response><d:href>/dav/{quote(path)}missing.md</d:href>'
                    '<d:status>HTTP/1.1 403 Forbidden</d:status></d:response>'
                )
            self.send_body(207, ('<d:multistatus xmlns:d="DAV:">' + ''.join(responses) + '</d:multistatus>').encode())

        @staticmethod
        def entry(name, body=b'', etag=None, *, is_dir=False):
            resource_type = '<d:collection/>' if is_dir else ''
            tag = f'<d:getetag>{escape(etag)}</d:getetag>' if etag else ''
            return (
                f'<d:response><d:href>/dav/{quote(name)}</d:href><d:propstat><d:prop>'
                f'<d:resourcetype>{resource_type}</d:resourcetype>{tag}'
                f'<d:getcontentlength>{len(body)}</d:getcontentlength>'
                '<d:getlastmodified>Sat, 28 Nov 2026 21:00:00 GMT</d:getlastmodified>'
                '</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>'
            )

        def do_GET(self):
            path = unquote(self.path).removeprefix('/dav/')
            validator = self.headers.get('If-None-Match')
            calls.append(('GET', path, validator))
            if path in flags.get('denied', ()):
                self.send_body(403, b'')
                return
            if path not in files:
                self.send_body(404, b'')
                return
            body, etag = files[path]
            if etag and self.headers.get('If-Match') not in (None, etag):
                self.send_body(412, b'')
            elif etag and validator == etag:
                self.send_body(304, b'', etag)
            else:
                self.send_body(200, body, etag)

        def send_body(self, status, body, etag=None):
            self.send_response(status)
            self.send_header('Content-Length', str(len(body)))
            if etag:
                self.send_header('ETag', etag)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as http:
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            monkeypatch.setenv('NUTSTORE_URL', f'http://127.0.0.1:{http.server_port}/dav/')
            monkeypatch.setenv('NUTSTORE_USERNAME', 'fixture')
            monkeypatch.setenv('NUTSTORE_PASSWORD', 'fixture')
            monkeypatch.setenv('NUTSTORE_INDEX_DIR', str(tmp_path / 'index'))
            yield files, calls, flags
        finally:
            http.shutdown()
            thread.join()


def test_index_sync_reuses_etag_and_searches_persisted_chinese(indexed_dav):
    files, calls, _ = indexed_dav
    initial = server.sync_index('notes')
    assert initial['added'] == 1 and not initial['incomplete']
    assert initial['downloaded_bytes'] == len(files['notes/a.md'][0])
    calls.clear()
    second = server.sync_index('notes/')
    assert second['unchanged'] == 1 and second['downloaded_bytes'] == 0
    assert calls == [('PROPFIND', 'notes/', None)]
    calls.clear()
    result = server.search_index('控制', 'notes/')
    assert [(hit['path'], hit['line'], hit['snippet']) for hit in result['matches']] == [
        ('notes/a.md', 1, '初始 控制'),
    ]
    assert result['last_complete_sync_at'] and not result['incomplete']
    assert not calls
    assert server.index_status('notes/')['indexed_documents'] == 1


@pytest.mark.parametrize(('first_tag', 'next_tag'), [('W/"a1"', 'W/"a2"'), ('a1-nutstore', 'a2-nutstore')])
def test_get_etag_without_propfind_etag_uses_304_and_detects_update(indexed_dav, first_tag, next_tag):
    files, calls, flags = indexed_dav
    flags['no_dav_etag'] = True
    files['notes/a.md'][1] = first_tag
    server.sync_index('notes')
    calls.clear()
    report = server.sync_index('notes')
    assert report['unchanged'] == 1 and report['downloaded_bytes'] == 0
    assert calls[-1] == ('GET', 'notes/a.md', first_tag)
    files['notes/a.md'] = [b'changed', next_tag]
    assert server.sync_index('notes')['updated'] == 1
    assert server.search_index('changed', 'notes')['matches'][0]['path'] == 'notes/a.md'
    assert not server.search_index('控制', 'notes')['matches']


def test_missing_validators_rechecks_even_when_size_and_date_match(indexed_dav):
    files, calls, _ = indexed_dav
    files['notes/a.md'] = [b'first', None]
    server.sync_index('notes')
    files['notes/a.md'] = [b'other', None]
    calls.clear()
    assert server.sync_index('notes')['updated'] == 1
    assert calls[-1] == ('GET', 'notes/a.md', None)
    assert server.search_index('other', 'notes')['matches']


@pytest.mark.parametrize('problem', ['directory_error', 'omit_self', 'bad_child', 'denied_child', 'depth', 'max_entries'])
def test_partial_or_untrustworthy_listing_cannot_delete_cached_file(indexed_dav, problem):
    files, _, flags = indexed_dav
    server.sync_index('notes')
    del files['notes/a.md']
    files['notes/nested/b.md'] = [b'new', '"b1"']
    options = {'max_depth': 0} if problem == 'depth' else {'max_entries': 1} if problem == 'max_entries' else {}
    flags[problem] = True
    truncated = server.sync_index('notes', **options)
    assert truncated['incomplete'] and truncated['removed'] == 0
    previous = server.search_index('控制', 'notes')
    assert previous['matches'][0]['path'] == 'notes/a.md' and previous['incomplete']
    flags.clear()
    assert server.sync_index('notes')['removed'] == 1
    assert not server.search_index('控制', 'notes')['matches']


def test_retries_failed_files_and_only_prunes_after_complete_sync(indexed_dav):
    files, _, flags = indexed_dav
    server.sync_index('notes')
    del files['notes/a.md']
    files['notes/b.md'] = [b'new', '"b1"']
    flags['denied'] = {'notes/b.md'}
    report = server.sync_index('notes')
    assert report['removed'] == 0 and report['incomplete']
    assert report['file_errors'] == [{'path': 'notes/b.md', 'reason': 'forbidden'}]
    assert server.index_status('notes')['failed_documents'] == 1
    flags.clear()
    complete = server.sync_index('notes')
    assert complete['added'] == complete['removed'] == 1 and not complete['incomplete']
    assert server.index_status('notes')['failed_documents'] == 0


def test_verified_empty_directory_removes_last_document(indexed_dav):
    files, calls, _ = indexed_dav
    server.sync_index('notes')
    files.clear()
    calls.clear()
    report = server.sync_index('notes')
    assert report['removed'] == 1 and not report['incomplete']
    assert report['indexed_documents'] == 0
    assert calls == [('PROPFIND', 'notes/', None)]


@pytest.mark.parametrize('problem', ['bad_child', 'denied_child', 'omit_self'])
def test_online_listing_and_search_reject_invalid_inventory(indexed_dav, problem):
    _, _, flags = indexed_dav
    flags[problem] = True
    dav = NutstoreWebDAV(Settings.from_env())
    with pytest.raises(RuntimeError, match='WebDAV request failed'):
        dav.list_directory('notes')
    with pytest.raises(RuntimeError, match='WebDAV request failed'):
        dav.search_file('.md', path='notes')
    with pytest.raises(RuntimeError, match='WebDAV request failed'):
        dav.search_content('控制', path='notes')


def test_limited_sync_resumes_and_rebuild_forces_download(indexed_dav):
    files, calls, _ = indexed_dav
    files['notes/b.md'] = [b'control', '"b1"']
    first = server.sync_index('notes', max_files=1)
    assert first['limit_reasons'] == ['max_files']
    assert server.index_status('notes')['pending_documents'] == 1
    assert server.sync_index('notes', max_files=1)['added'] == 1
    assert server.index_status('notes')['indexed_documents'] == 2
    calls.clear()
    assert not server.sync_index('notes', rebuild=True)['incomplete']
    assert [c[1] for c in calls if c[0] == 'GET'] == ['notes/a.md', 'notes/b.md']


def test_local_scope_and_account_are_isolated(indexed_dav, monkeypatch):
    server.sync_index('notes')
    assert not server.index_status('')['initialized']
    settings = Settings.from_env()
    monkeypatch.setattr(Settings, 'from_env', lambda: replace(settings, username='someone-else'))
    assert not server.index_status('notes')['initialized']
    assert not server.search_index('控制', 'notes')['matches']


def test_index_tools_through_mcp_subprocess(indexed_dav):
    async def run():
        params = StdioServerParameters(
            command=sys.executable, args=['-m', 'webdav_knowledge_mcp.server'], env=dict(os.environ),
        )

        async def exercise(calls):
            async with stdio_client(params) as streams, ClientSession(*streams) as session:
                await session.initialize()
                for name, arguments, key, value in calls:
                    result = await session.call_tool(name, arguments)
                    assert not result.isError
                    assert json.loads(result.content[0].text)[key] == value

        await exercise([('sync_index', {'path': 'notes'}, 'added', 1)])
        await exercise([
            ('index_status', {'path': 'notes'}, 'indexed_documents', 1),
            ('search_index', {'path': 'notes', 'keyword': '控制'}, 'incomplete', False),
        ])
    asyncio.run(run())


def test_markdown_context_through_mcp_subprocess(indexed_dav):
    files, _, _ = indexed_dav
    source = '# 控制\n\n## 模型\n\n状态空间 [资料](https://example.test/model)\n'
    files['notes/a.md'] = [source.encode(), '"a2"']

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

            raw = await call('read_file', path='notes/a.md')
            assert raw['content'] == source
            doc = await call('read_markdown', path='notes/a.md')
            paragraph = doc['blocks'][-1]
            assert paragraph['start_line'] == 5
            assert paragraph['links'] == [{'label': '资料', 'href': 'https://example.test/model'}]
            assert (await call('sync_index', path='notes'))['added'] == 1
            hits = await call('search_index', path='notes', keyword='状态空间', include_headings=True)
            hit = hits['matches'][0]
            assert hit['path'] == doc['path']
            assert hit['line'] == paragraph['start_line'] and hit['heading_path'] == paragraph['heading_path']

    asyncio.run(run())
