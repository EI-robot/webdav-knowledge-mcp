import pytest

from webdav_knowledge_mcp import server
from webdav_knowledge_mcp.config import Settings
from webdav_knowledge_mcp.semantic import SemanticIndex
from test_index import indexed_dav
from test_pdf import make_pdf
from test_semantic import TestEncoder


@pytest.fixture
def rag_scope(indexed_dav, monkeypatch):
    files, calls, _ = indexed_dav
    files['notes/a.md'] = ['# 接触\r\n\r\n  指尖夹持监控\r\n检测切向滑移  '.encode(), '"a2"']
    files['notes/paper.pdf'] = [make_pdf(['Introduction', '域随机化']), '"p1"']
    monkeypatch.setattr('webdav_knowledge_mcp.semantic.get_encoder', TestEncoder)
    server.sync_index('notes')
    SemanticIndex(Settings.from_env()).sync('notes')
    return files, calls


def selection(candidate, quote=None):
    from webdav_knowledge_mcp.rag import EvidenceSelection
    return EvidenceSelection(evidence_id=candidate['evidence_id'], quote=quote or candidate['snippet'])


def test_rag_cites_narrow_text_lines_and_physical_pdf_pages(rag_scope):
    _, requests = rag_scope
    requests.clear()
    context = server.retrieve_rag_context('说明夹持和虚拟条件', 'notes')
    text = next(c for c in context['candidates'] if c['snippet'].startswith('指尖'))
    paper = next(c for c in context['candidates'] if c.get('page') == 2)
    result = server.finalize_rag_answer(context['question'], 'notes/', [
        selection(text, '检测切向滑移'), selection(paper),
    ])
    assert result['status'] == 'answered'
    assert result['citations'] == [
        {'path': 'notes/a.md', 'start_line': 4, 'end_line': 4, 'quote': '检测切向滑移'},
        {'path': 'notes/paper.pdf', 'page': 2, 'quote': '域随机化'},
    ]
    assert '`notes/a.md`，第 4 行' in result['answer']
    assert '`notes/paper.pdf`，第 2 页' in result['answer']
    assert requests == []


def test_rag_refuses_with_no_selection_despite_retrieval_candidates(rag_scope):
    context = server.retrieve_rag_context('电池型号', 'notes')
    assert context['candidates']
    result = server.finalize_rag_answer('电池型号', 'notes', [])
    assert result['status'] == 'insufficient_evidence' and result['citations'] == []
    assert '证据不足' in result['answer'] and '无法回答' in result['answer']


def test_rag_rejects_fabricated_quotes_or_evidence_from_another_question(rag_scope):
    question = '指尖夹持'
    context = server.retrieve_rag_context(question, 'notes')
    source = context['candidates'][0]
    for requested_question, entries in (
        (question, [selection(source), selection(source, '凭空编造的证据')]),
        ('虚拟条件', [selection(source)]),
    ):
        result = server.finalize_rag_answer(requested_question, 'notes', entries)
        assert result['status'] == 'insufficient_evidence' and result['citations'] == []


def test_rag_rechecks_sources_after_text_index_changes(rag_scope):
    files, _ = rag_scope
    question = '夹持'
    context = server.retrieve_rag_context(question, 'notes')
    source = next(c for c in context['candidates'] if c['snippet'].startswith('指尖'))
    files['notes/a.md'] = ['新的夹持说明'.encode(), '"a3"']
    server.sync_index('notes')
    result = server.finalize_rag_answer(question, 'notes', [selection(source)])
    assert result['status'] == 'insufficient_evidence' and result['citations'] == []
    assert result['incomplete'] and 'embeddings_pending' in result['coverage_reasons']
