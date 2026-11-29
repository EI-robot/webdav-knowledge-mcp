"""Compare the existing literal keyword baseline, character bigram BM25 and embeddings."""
import argparse
import hashlib
import json
import math
import re
import tempfile
from collections import Counter
from pathlib import Path

from webdav_knowledge_mcp.config import Settings
from webdav_knowledge_mcp.index import INDEX_VERSION, DocumentIndex


def lexical_terms(text):
    words = re.findall(r'[a-z0-9]+|[\u3400-\u9fff]+', text.casefold())
    return [
        term for word in words
        for term in ([word] if word.isascii() or len(word) == 1 else
                     [word[i:i + 2] for i in range(len(word) - 1)])
    ]


def bm25(corpus, query, limit=3):
    counts = {path: Counter(lexical_terms(body)) for path, body in corpus.items()}
    avg = sum(c.total() for c in counts.values()) / len(counts)
    scores = Counter()
    for term in sorted(set(lexical_terms(query))):
        frequency = sum(term in c for c in counts.values())
        if not frequency:
            continue
        idf = math.log(1 + (len(counts) - frequency + .5) / (frequency + .5))
        for path, terms in counts.items():
            tf = terms[term]
            if tf:
                normalizer = 1.2 * (.25 + .75 * terms.total() / avg)
                scores[path] += idf * tf * 2.2 / (tf + normalizer)
    return sorted(scores, key=lambda path: (-scores[path], path))[:limit]


def metrics(cases, ranked):
    relevant = [q for q in cases if q['relevant']]
    absent = [q for q in cases if not q['relevant']]
    return {
        **{
            f'hit@{k}': sum(bool(set(q['relevant']) & set(ranked[q['id']][:k])) for q in relevant)
            for k in (1, 3)
        },
        'answerable': len(relevant),
        'source_recall@3': round(
            sum(len(set(q['relevant']) & set(ranked[q['id']][:3])) for q in relevant)
            / sum(len(q['relevant']) for q in relevant), 3,
        ),
        'no_evidence_empty': sum(not ranked[q['id']] for q in absent),
        'no_evidence': len(absent),
    }


def run(baseline_only=False):
    source = Path(__file__).with_name('semantic_cases.json').read_text(encoding='utf-8')
    data = json.loads(source)
    corpus, cases = data['corpus'], data['questions']
    rankings = {'literal': {}, 'bm25': {}}
    metadata = {
        'dataset_sha256': hashlib.sha256(source.encode()).hexdigest(),
        'documents': len(corpus), 'questions': len(cases),
    }
    with tempfile.TemporaryDirectory(prefix='nutstore-retrieval-bench-') as root:
        settings = Settings('http://localhost/dav/', 'synthetic', 'synthetic', index_dir=Path(root))
        index = DocumentIndex(settings)
        with index._connect(write=True) as connection:
            connection.execute(
                'INSERT INTO sync_state VALUES (?, ?, ?, ?, ?, ?)',
                ('', 1, 'fixture', 'fixture', '[]', INDEX_VERSION),
            )
            connection.executemany(
                'INSERT INTO documents (scope, path, digest, text, state) VALUES (?, ?, ?, ?, ?)',
                (('', path, path, body, 'ready') for path, body in corpus.items()),
            )
        if not baseline_only:
            from webdav_knowledge_mcp.semantic import SemanticIndex
            semantic = SemanticIndex(settings)
            report = semantic.sync('')
            if report['incomplete']:
                raise RuntimeError(f'Synthetic corpus was not fully embedded: {report}')
            metadata.update({key: report[key] for key in ('model', 'model_revision', 'dimension', 'chunk_version')})
            rankings['semantic'] = {}
        for case in cases:
            qid, query = case['id'], case['query']
            matches = index.search(query, '', max_results=100)['matches']
            rankings['literal'][qid] = list(dict.fromkeys(hit['path'] for hit in matches))[:3]
            rankings['bm25'][qid] = bm25(corpus, query)
            if not baseline_only:
                matches = semantic.search(query, '', max_results=20)['matches']
                rankings['semantic'][qid] = list(dict.fromkeys(hit['path'] for hit in matches))[:3]
    return {
        'metadata': metadata,
        'metrics': {name: metrics(cases, ranks) for name, ranks in rankings.items()},
        'rankings': rankings,
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-only', action='store_true')
    args = parser.parse_args()
    print(json.dumps(run(args.baseline_only), ensure_ascii=True, indent=2))
