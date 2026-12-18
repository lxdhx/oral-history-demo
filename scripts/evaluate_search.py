"""在已发布的演示录音上对照不同检索方式，只读数据库。"""
import os
from pathlib import Path
from statistics import median
import sys
from time import perf_counter

import django
from django.test import override_settings

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from config import fragment_search as search, reranker
from street_archive.models import Recording


def main():
    rows = (ROOT / 'docs/search_cases.tsv').read_text(encoding='utf8').splitlines()
    cases = [row.split('\t') for row in rows]
    records = list(Recording.objects.filter(is_demo=True, status='published').prefetch_related('segments'))
    parts = [part for r in records for part in r.segments.all()]
    slugs = {part.slug for part in parts}
    if len(slugs) != len(parts) or any(t != '无' and t not in slugs for _, _, t in cases):
        raise ValueError('请核对演示片段是否齐全且标识唯一。')
    print(f'{len(records)} 篇，{len(parts)} 段，{len(cases)} 题')
    search.embed(['预热'])
    reranker.pair_scores('预热', ['模型自检'])
    results = {key: [] for key in ('向量', '单段重排', '旧版', '新版')}
    timings = {'旧版': [], '新版': []}
    for _, q, target in cases:
        scores = search.semantic_scores(q, parts, search.temporary_vectors)
        top = sorted(range(len(parts)), key=scores.__getitem__, reverse=True)[:6]
        direct = reranker.pair_scores(q, [parts[i].text for i in top])
        results['向量'].append([parts[i].slug for i in top[:5] if scores[i] >= 0.5])
        results['单段重排'].append([parts[top[i]].slug for i in sorted(
            range(len(top)), key=direct.__getitem__, reverse=True)[:5] if direct[i] >= 0])
        for name in timings:
            with override_settings(SEARCH_RERANK_ENABLED=name == '新版'):
                start = perf_counter()
                hits, text_only = search.find_fragments(q, records)
                timings[name].append(1000 * (perf_counter() - start))
                if text_only:
                    raise RuntimeError('向量模型不可用')
                results[name].append([hit.fragment.slug for hit in hits])
        old, new = results['旧版'][-1], results['新版'][-1]
        if old[:1] != new[:1] or (new or ['无'])[0] != target:
            print(q, target, old, '→', new, flush=True)
    for name, predictions in results.items():
        positive = [(t, p) for (_, _, t), p in zip(cases, predictions) if t != '无']
        negatives = [p for (_, _, t), p in zip(cases, predictions) if t == '无']
        print(name, '首条', sum(t in p[:1] for t, p in positive), '前五', sum(t in p for t, p in positive),
              '/', len(positive), '误报', sum(map(bool, negatives)), '/', len(negatives))
        if name in timings:
            print('耗时中位数', round(median(timings[name]), 1), 'ms')


if __name__ == '__main__':
    main()
