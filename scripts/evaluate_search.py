"""在已发布的演示录音上对照不同检索方式，只读数据库。"""
import argparse
from collections import defaultdict
import os
from pathlib import Path
from statistics import median
import sys
from time import perf_counter
from unittest.mock import patch

import django
from django.test import override_settings

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from config import fragment_search as search, reranker
from street_archive.models import Recording


def check_quality(records, cases, compare_rewrites=False):
    from django.conf import settings

    if not settings.SEARCH_RERANK_ENABLED:
        raise RuntimeError('请打开 SEARCH_RERANK_ENABLED 后复测完整检索。')
    rows = (ROOT / 'docs/search_quality.tsv').read_text(encoding='utf8').splitlines()
    questions = [row.split('\t') for row in rows]
    questions.extend(('早期67题', q, target, '-') for _, q, target in cases)
    if compare_rewrites:
        for name in ('search_rewrite.tsv', 'search_rewrite_check.tsv'):
            new_rows = (ROOT / 'docs' / name).read_text(encoding='utf8').splitlines()
            questions.extend(('预留' + group, q, target, scope)
                             for group, q, target, scope in (row.split('\t') for row in new_rows))
    by_slug = {row.slug: [row] for row in records}
    groups = defaultdict(list)
    for group, question, target, scope in questions:
        for mode in ('全库', '单篇') if scope != '-' else ('全库',):
            pool = records if mode == '全库' else by_slug[scope]
            if target != '无' and not any(p.slug == target for r in pool for p in r.segments.all()):
                raise ValueError(f'{question} 的目标片段不在搜索范围内：{target}')
            if compare_rewrites:
                forms = search.query_rewrite.variants(search.normalize_query(question))
                if forms:
                    with patch.object(search.query_rewrite, 'variants', return_value=()):
                        original, fallback = search.find_fragments(question, pool)
                    if fallback:
                        raise RuntimeError('向量模型不可用')
                    before = [hit.fragment.slug for hit in original]
            start = perf_counter()
            hits, text_only = search.find_fragments(question, pool)
            elapsed = (perf_counter() - start) * 1000
            if text_only:
                raise RuntimeError('向量模型不可用')
            actual = [hit.fragment.slug for hit in hits]
            if compare_rewrites:
                if not forms:
                    before = actual
                groups[mode, group + '关闭改写'].append((target, before, None))
                if before != actual or group.startswith('预留'):
                    print(mode, group, question, '预期', target, before, '→', actual, forms, flush=True)
            else:
                print(mode, group, question, '预期', target, '实际', actual, flush=True)
            groups[mode, group].append((target, actual, elapsed))
    for (mode, group), rows in groups.items():
        positive = [(t, p) for t, p, _ in rows if t != '无']
        negatives = [p for t, p, _ in rows if t == '无']
        print(mode, group, '首条', sum(t in p[:1] for t, p in positive),
              '列表', sum(t in p for t, p in positive), '/', len(positive),
              '误报', sum(map(bool, negatives)), '/', len(negatives),
              '' if compare_rewrites else f'中位耗时 {median(ms for _, _, ms in rows):.1f} ms')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--quality', action='store_true', help='运行 54 题双范围、24 道新题和早期 67 题')
    modes.add_argument('--rewrite', action='store_true', help='对照开关问句改写的结果，含两批预留题')
    args = parser.parse_args()
    rows = (ROOT / 'docs/search_cases.tsv').read_text(encoding='utf8').splitlines()
    cases = [row.split('\t') for row in rows]
    records = list(Recording.objects.filter(is_demo=True, status='published').prefetch_related('segments'))
    parts = [part for r in records for part in r.segments.all()]
    slugs = {part.slug for part in parts}
    if len(slugs) != len(parts) or any(t != '无' and t not in slugs for _, _, t in cases):
        raise ValueError('请核对演示片段是否齐全且标识唯一。')
    print(f'{len(records)} 篇，{len(parts)} 段')
    search.embed(['预热'])
    reranker.pair_scores('预热', ['模型自检'])
    if args.quality or args.rewrite:
        return check_quality(records, cases, args.rewrite)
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
