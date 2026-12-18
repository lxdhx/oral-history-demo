from functools import lru_cache
from threading import Lock

from .recording_tools import MODEL_ROOT, ToolError

FOLDER = MODEL_ROOT / 'bge-reranker-base'
WEIGHTS = FOLDER / 'onnx' / 'model_quantized.onnx'
TOKENIZER = FOLDER / 'tokenizer.json'
_inference = Lock()


@lru_cache(maxsize=1)
def load_model():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(str(TOKENIZER))
    tokenizer.enable_truncation(max_length=512)
    tokenizer.enable_padding(pad_id=tokenizer.token_to_id('<pad>'), pad_token='<pad>')
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    session = ort.InferenceSession(str(WEIGHTS), sess_options=options, providers=['CPUExecutionProvider'])
    return tokenizer, session


def pair_scores(question, passages):
    try:
        return _predict(question, passages)
    except Exception as exc:
        # ONNX 和分词器抛出的异常类型不同，统一交给调用方回退。
        raise ToolError('重排模型运行失败') from exc


def _predict(question, passages):
    import numpy as np

    with _inference:
        tokenizer, session = load_model()
        tokens = tokenizer.encode_batch([(question, text) for text in passages])
        fields = {'input_ids': 'ids', 'attention_mask': 'attention_mask', 'token_type_ids': 'type_ids'}
        inputs = {item.name: np.asarray([getattr(t, fields[item.name]) for t in tokens], dtype=np.int64)
                  for item in session.get_inputs()}
        scores = session.run(None, inputs)[0].reshape(-1)
        if len(scores) != len(passages) or not np.isfinite(scores).all():
            raise ValueError('Invalid reranker output')
        return scores.tolist()
