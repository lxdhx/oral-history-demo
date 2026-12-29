"""在同一份候选列表上对照开启和关闭证据验证。只读取演示库。"""
import argparse
from collections import defaultdict

from evaluate_search import ROOT, Recording, reranker, search
from django.conf import settings


def cases():
    for name in ('search_cases', 'search_quality', 'search_rewrite', 'search_rewrite_check',
                 'search_evidence', 'search_evidence_check', 'search_evidence_final'):
        for line in (ROOT / 'docs' / f'{name}.tsv').read_text(encoding='utf8').splitlines():
            group, question, target, *scope = line.split('\t')
            yield name, group, question, target, scope[0] if scope else '-'


def report(label, rows):
    positive = [(target, hits) for target, hits in rows if target != '无']
    negative = [hits for target, hits in rows if target == '无']
    print(label, '有答案', len(positive), '首条', sum(bool(h and t == h[0].lstrip('~')) for t, h in positive),
          '前五', sum(t in h or '~' + t in h for t, h in positive), '空结果', sum(not h for _, h in positive),
          '非间接首条命中', sum(t in h[:1] for t, h in positive),
          '首条为间接线索', sum(bool(h and h[0].startswith('~')) for _, h in positive),
          '无答案', len(negative), '返回任意片段', sum(map(bool, negative)),
          '返回非间接片段', sum(any(not slug.startswith('~') for slug in h) for h in negative))


def check_boolean(records):
    by_slug = {r.slug: [r] for r in records}
    groups = defaultdict(list)
    for row in (ROOT / 'docs/search_boolean.tsv').read_text(encoding='utf8').splitlines():
        group, question, target, scope = row.split('\t')
        if target != '无' and not any(p.slug == target for p in by_slug[scope][0].segments.all()):
            raise ValueError(f'请核对目标片段：{question}')
        for mode, pool in [('全库', records), ('单篇', by_slug[scope])]:
            hits, fallback = search.find_fragments(question, pool)
            if fallback:
                raise RuntimeError('向量模型不可用')
            actual = [('~' if h.indirect else '') + h.fragment.slug for h in hits]
            print(mode, group, question, target, actual, flush=True)
            for label in (group, '合计'):
                groups[mode, label].append((target, actual))
    for key, rows in groups.items():
        report(' '.join(key), rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--boolean', action='store_true', help='按现行完整检索流程复测 80 道易错题')
    args = parser.parse_args()
    if not settings.SEARCH_RERANK_ENABLED:
        raise RuntimeError('请开启重排后再运行完整对照')
    records = list(Recording.objects.filter(is_demo=True, status='published').prefetch_related('segments'))
    by_slug = {r.slug: [r] for r in records}
    if reranker.pair_scores('预热', ['测试']) is None:
        raise RuntimeError('重排模型不可用')
    if args.boolean:
        return check_boolean(records)
    groups = defaultdict(list)
    for name, group, question, target, scope in cases():
        for mode in ('全库', '单篇', '个人') if scope != '-' else ('全库',):
            pool = records if mode == '全库' else by_slug[scope]
            candidates = [(r, p) for r in pool for p in r.segments.all()]
            slugs = [p.slug for _, p in candidates]
            if len(slugs) != len(set(slugs)) or (target != '无' and target not in slugs):
                raise ValueError(f'请核对演示库：{question}')
            encode = search.temporary_vectors
            if mode == '个人':
                candidates = [(None, search.UploadFragment(i, p.text, p.vector, p.start_ms, p.end_ms))
                              for i, (_, p) in enumerate(candidates)]
                encode = search.encode_texts
            hits, fallback = search.retrieve(question, candidates, vectorize=encode)
            if fallback:
                raise RuntimeError('向量模型不可用')
            verified = search.verify_hits(question, candidates, hits)
            for version, results in [('关', hits), ('开', verified)]:
                actual = [('~' if h.indirect else '') + (h.fragment.slug if mode != '个人' else slugs[h.fragment.index])
                          for h in results]
                print(mode, name, group, question, target, version, actual, flush=True)
                labels = [name + ':' + group]
                if not name.startswith('search_evidence'):
                    labels.append('原题')
                for label in labels:
                    groups[mode, label, version].append((target, actual))
    for key, rows in groups.items():
        report(' '.join(key), rows)


if __name__ == '__main__':
    main()
