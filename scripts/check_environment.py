from pathlib import Path
import argparse
import os
import sys

import django
import numpy as np
import onnxruntime as ort
from faster_whisper import WhisperModel
from tokenizers import Tokenizer


ROOT = Path(__file__).resolve().parents[1]


def check_search():
    folder = ROOT / 'models' / 'bge-small-zh-v1.5'
    tokenizer = Tokenizer.from_file(str(folder / 'tokenizer.json'))
    tokenizer.enable_truncation(max_length=512)
    tokenizer.enable_padding()
    texts = [
        '为这个句子生成表示以用于检索相关文章：以前居民去哪里买粮食？',
        '那时候大家拿着粮票去粮站领米。',
        '每年端午我们都在河边看赛龙舟。',
        '下雨天小孩子喜欢躲在屋檐下玩。',
    ]
    tokens = tokenizer.encode_batch(texts)
    inputs = {
        name: np.asarray([getattr(t, field) for t in tokens], dtype=np.int64)
        for name, field in {
            'input_ids': 'ids', 'attention_mask': 'attention_mask',
            'token_type_ids': 'type_ids',
        }.items()
    }
    settings = ort.SessionOptions()
    settings.intra_op_num_threads = 2
    session = ort.InferenceSession(
        str(folder / 'onnx' / 'model_quantized.onnx'),
        sess_options=settings, providers=['CPUExecutionProvider'],
    )
    embeddings = session.run(['last_hidden_state'], inputs)[0][:, 0, :]
    embeddings /= np.linalg.norm(embeddings, axis=1, keepdims=True)
    scores = embeddings[1:] @ embeddings[0]
    best = int(np.argmax(scores))
    if best != 0:
        raise RuntimeError(f'检索没有把预期的片段排在第一位：{scores.tolist()}')
    print(f'语义检索通过：{texts[1 + best]}（相似度 {scores[best]:.3f}）')


def check_reranker():
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    from config import reranker
    from django.conf import settings

    if not settings.SEARCH_RERANK_ENABLED or not (reranker.WEIGHTS.is_file() and reranker.TOKENIZER.is_file()):
        print('未启用可选重排模型，使用基础检索。请检查模型文件和 SEARCH_RERANK_ENABLED。')
        return
    scores = reranker.pair_scores('在哪里领米？', ['大家去粮站领米。', '小朋友在河边看龙舟。'])
    if scores[0] <= scores[1]:
        raise RuntimeError('重排自检失败，请核对模型文件。')
    print('相邻句检索所需的重排模型通过自检。')


def check_transcription(audio):
    model = WhisperModel(str(ROOT / 'models' / 'faster-whisper-base'),
                         device='cpu', compute_type='int8', local_files_only=True)
    segments, _ = model.transcribe(str(audio), language='zh', beam_size=3)
    results = list(segments)
    if not any(segment.text.strip() for segment in results):
        raise RuntimeError('未识别出文字，请检查录音。')
    print('中文转写通过：')
    for segment in results:
        print(f'  {segment.start:05.2f}–{segment.end:05.2f} 秒  {segment.text}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='检查本机的中文检索和录音转写。')
    parser.add_argument('--audio', type=Path, default=ROOT / 'samples' / 'sample-zh.wav')
    args = parser.parse_args()
    print(f'Django {django.get_version()}（此脚本仅验证 AI 模型）')
    check_search()
    check_reranker()
    check_transcription(args.audio)
