from dataclasses import replace

from webdav_knowledge_mcp import server
from webdav_knowledge_mcp.config import Settings
from test_index import indexed_dav
from test_pdf import make_pdf


class TestEncoder:
    __test__ = False
    model = 'deterministic-fixture'
    dimension = 3

    def __init__(self, revision='v1'):
        self.revision = revision
        self.embedded = []

    @staticmethod
    def vector(text):
        if any(word in text for word in ('域随机化', '虚拟条件')):
            return [1., 0., 0.]
        if any(word in text for word in ('指尖', '夹持')):
            return [0., 1., 0.]
        return [0., 0., 1.]

    def passages(self, texts):
        self.embedded.extend(texts)
        return [self.vector(text) for text in texts]

    def query(self, text):
        return self.vector(text)


def semantic(encoder):
    from webdav_knowledge_mcp.semantic import SemanticIndex
    return SemanticIndex(Settings.from_env(), encoder=encoder)


def test_semantic_retrieves_paraphrases_with_line_and_pdf_page(indexed_dav):
    files, _, _ = indexed_dav
    files['notes/a.md'] = ['# 人机接触\n\n指尖夹持监控\n'.encode(), '"a2"']
    files['notes/transfer.pdf'] = [make_pdf(['introduction', '域随机化']), '"p1"']
    assert server.sync_index('notes')['indexed_documents'] == 2
    enc = TestEncoder()
    report = semantic(enc).sync('notes')
    assert report['embedded_documents'] == 2 and not report['incomplete']
    assert report['dimension'] == 3 and report['chunk_version']
    hits = semantic(enc).search('调整虚拟条件', 'notes', max_results=1)['matches']
    assert [(h['path'], h['page'], h['score']) for h in hits] == [('notes/transfer.pdf', 2, 1.0)]
    assert 'start_line' not in hits[0]
    hit = semantic(enc).search('夹持', 'notes', max_results=1)['matches'][0]
    assert (hit['path'], hit['start_line'], hit['end_line']) == ('notes/a.md', 3, 3)


def test_incremental_vectors_exclude_modified_or_removed_sources_until_refresh(indexed_dav):
    files, _, _ = indexed_dav
    a = 'notes/a.md'
    files[a] = ['域随机化'.encode(), '"a2"']
    server.sync_index('notes')
    enc = TestEncoder()
    index = semantic(enc)
    assert index.sync('notes')['embedded_documents'] == 1
    assert index.sync('notes')['embedded_documents'] == 0
    assert len(enc.embedded) == 1
    files[a] = ['指尖夹持'.encode(), '"a3"']
    server.sync_index('notes')
    stale = index.search('虚拟条件', 'notes')
    assert stale['incomplete'] and stale['pending_documents'] == 1 and not stale['matches']
    assert index.sync('notes')['embedded_documents'] == 1
    assert index.search('夹持', 'notes')['matches'][0]['snippet'] == '指尖夹持'
    del files[a]
    server.sync_index('notes')
    assert not index.search('夹持', 'notes')['matches']
    assert index.sync('notes')['removed_documents'] == 1


def test_model_revision_is_part_of_vector_identity_and_scope(indexed_dav):
    server.sync_index('notes')
    assert semantic(TestEncoder()).sync('notes')['embedded_documents'] == 1
    upgraded = semantic(TestEncoder('v2'))
    incompatible = upgraded.search('控制', 'notes')
    assert not incompatible['matches'] and 'embedding_model_changed' in incompatible['coverage_reasons']
    assert upgraded.sync('notes')['embedded_documents'] == 1
    assert not upgraded.search('控制', 'notes')['incomplete']
    from webdav_knowledge_mcp.semantic import SemanticIndex
    other = SemanticIndex(replace(Settings.from_env(), username='other'), encoder=TestEncoder())
    assert not other.search('控制', 'notes')['matches']


def test_sync_reports_limits_and_resumes_without_reembedding(indexed_dav):
    files, _, _ = indexed_dav
    files['notes/b.md'] = [b'fresh content', '"b1"']
    server.sync_index('notes')
    enc = TestEncoder()
    index = semantic(enc)
    first = index.sync('notes', max_documents=1)
    assert first['embedded_documents'] == first['pending_documents'] == 1 and first['incomplete']
    second = index.sync('notes', max_documents=1)
    assert second['embedded_documents'] == 1 and second['pending_documents'] == 0 and not second['incomplete']
    assert len(enc.embedded) == 2
    limited = index.search('control', 'notes', max_scan_chunks=1)
    assert limited['truncated'] and limited['scanned_chunks'] == 1


def test_oversized_document_does_not_block_later_documents(indexed_dav):
    files, _, _ = indexed_dav
    files['notes/a.md'] = [b'a' * 350, '"a2"']
    files['notes/z.md'] = [b' ' * 500 + b'healthy', '"z1"']
    server.sync_index('notes')
    index = semantic(TestEncoder())
    first = index.sync('notes', max_documents=1, max_chunks=1)
    assert 'document_chunk_limit' in first['coverage_reasons']
    second = index.sync('notes', max_documents=1, max_chunks=1)
    assert second['embedded_documents'] == 1 and second['pending_documents'] == 1
    assert index.search('healthy', 'notes')['matches'][0]['path'] == 'notes/z.md'
    assert index.sync('notes', max_chunks=2)['pending_documents'] == 0
