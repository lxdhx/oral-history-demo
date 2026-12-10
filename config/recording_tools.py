from functools import lru_cache
from pathlib import Path
import re
import wave

from django.conf import settings

MAX_BYTES = 30 * 1024 * 1024
MAX_SECONDS = 300
MODEL_ROOT = Path(settings.BASE_DIR) / 'models'


class ToolError(Exception):
    pass


@lru_cache(maxsize=1)
def whisper_model():
    from faster_whisper import WhisperModel

    folder = MODEL_ROOT / 'faster-whisper-base'
    if not all((folder / name).is_file() for name in ('model.bin', 'config.json', 'tokenizer.json', 'vocabulary.txt')):
        raise ToolError('缺少本地转写模型，请按 README 的模型清单准备文件。')
    return WhisperModel(str(folder), device='cpu', compute_type='int8', local_files_only=True, cpu_threads=2)


@lru_cache(maxsize=1)
def search_model():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    folder = MODEL_ROOT / 'bge-small-zh-v1.5'
    model_path = folder / 'onnx' / 'model_quantized.onnx'
    if not (model_path.is_file() and (folder / 'tokenizer.json').is_file()):
        raise ToolError('缺少本地语义搜索模型，请按 README 的模型清单准备文件。')
    tokenizer = Tokenizer.from_file(str(folder / 'tokenizer.json'))
    tokenizer.enable_truncation(max_length=512)
    tokenizer.enable_padding()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    return tokenizer, ort.InferenceSession(str(model_path), sess_options=options, providers=['CPUExecutionProvider'])


def embed(texts):
    import numpy as np

    tokenizer, session = search_model()
    tokens = tokenizer.encode_batch(texts)
    inputs = {name: np.asarray([getattr(token, attr) for token in tokens], dtype=np.int64)
              for name, attr in (('input_ids', 'ids'), ('attention_mask', 'attention_mask'), ('token_type_ids', 'type_ids'))}
    vectors = session.run(['last_hidden_state'], inputs)[0][:, 0, :]
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True).clip(min=1e-9)


def validate_wav(path):
    try:
        with wave.open(path if hasattr(path, 'read') else str(path), 'rb') as audio:
            if audio.getnchannels() not in (1, 2) or audio.getsampwidth() != 2 or not 8000 <= audio.getframerate() <= 96000:
                raise ToolError('请选择 16 位 PCM WAV，支持单声道或双声道。')
            frames = audio.getnframes()
            duration = frames / audio.getframerate()
            if not 0 < duration <= MAX_SECONDS:
                raise ToolError('请上传不超过 5 分钟、包含声音的录音。')
            if len(audio.readframes(frames)) != frames * audio.getnchannels() * audio.getsampwidth():
                raise ToolError('录音数据不完整，请换一个 WAV 文件。')
            return duration
    except (wave.Error, EOFError) as exc:
        raise ToolError('无法读取这个文件，请上传有效的 16 位 PCM WAV。') from exc


def transcribe_parts(path, duration):
    segments, _ = whisper_model().transcribe(str(path), language='zh', beam_size=3, vad_filter=True)
    parts = []
    for segment in segments:
        text = segment.text.strip()
        start = max(0, round(segment.start * 1000))
        end = min(round(duration * 1000), round(segment.end * 1000))
        if text and start < end:
            parts.append({'start_ms': start, 'end_ms': end, 'text': text})
    if not parts:
        raise ToolError('没有识别到文字。请确认录音里有清楚的中文讲话。')
    return parts


def encode_parts(parts):
    return [vector for offset in range(0, len(parts), 32)
               for vector in embed([part['text'] for part in parts[offset:offset + 32]]).tolist()]


def transcribe(path, duration):
    parts = transcribe_parts(path, duration)
    return parts, encode_parts(parts)


def search_parts(question, parts, vectors):
    import numpy as np

    query = re.sub(r'[^\w]+', '', question.casefold())
    if not query:
        return []
    prompt = '为这个句子生成表示以用于检索相关文章：' + question
    scores = np.asarray(vectors, dtype=np.float32) @ embed([prompt])[0]
    matches = []
    for index, (part, score) in enumerate(zip(parts, scores)):
        text = re.sub(r'[^\w]+', '', part['text'].casefold())
        exact = len(query) >= 2 and query in text
        if exact or score >= 0.50:
            matches.append((float(score) + (0.15 if exact else 0), index))
    matches.sort(key=lambda match: (-match[0], match[1]))
    return [index for _, index in matches[:5]]
