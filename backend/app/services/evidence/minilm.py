"""Run the existing all-MiniLM-L6-v2 ONNX model from local files."""

from functools import lru_cache
from hashlib import file_digest
from pathlib import Path
from tarfile import open as open_tar
from tempfile import TemporaryDirectory

import httpx

MODEL_FILES = ("config.json", "model.onnx", "special_tokens_map.json",
               "tokenizer_config.json", "tokenizer.json", "vocab.txt")
MODEL_URL = "https://chroma-onnx-models.s3.amazonaws.com/all-MiniLM-L6-v2/onnx.tar.gz"
MODEL_SHA256 = "913d7300ceae3b2dbc2c50d1de4baacab4be7b9380491c27fab7418616a16ec3"


def provision(directory):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory) as temporary:
        archive = Path(temporary) / "model.tar.gz"
        with httpx.stream("GET", MODEL_URL, timeout=15) as response:
            response.raise_for_status()
            with archive.open("wb") as stream:
                for chunk in response.iter_bytes():
                    stream.write(chunk)
        with archive.open("rb") as stream:
            if file_digest(stream, "sha256").hexdigest() != MODEL_SHA256:
                raise ValueError("MiniLM archive checksum mismatch")
        with open_tar(archive) as package:
            members = [package.getmember(f"onnx/{name}") for name in MODEL_FILES]
            if not all(member.isfile() for member in members):
                raise ValueError("Invalid MiniLM archive")
            package.extractall(temporary, members=members, filter="data")
        target = directory / "onnx"
        target.mkdir(mode=0o700, exist_ok=True)
        for name in MODEL_FILES:
            (Path(temporary) / "onnx" / name).replace(target / name)


@lru_cache(maxsize=1)
def encoder(directory):
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    ort.disable_telemetry_events()
    tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=256)
    tokenizer.enable_padding(pad_id=0, pad_token="[PAD]", length=256)
    options = ort.SessionOptions()
    options.log_severity_level = 3
    options.intra_op_num_threads = 2
    session = ort.InferenceSession(str(directory / "model.onnx"), sess_options=options,
                                   providers=["CPUExecutionProvider"])

    def embed(texts):
        result = []
        for offset in range(0, len(texts), 32):
            batch = tokenizer.encode_batch(texts[offset:offset + 32])
            ids = np.asarray([row.ids for row in batch], dtype=np.int64)
            mask = np.asarray([row.attention_mask for row in batch], dtype=np.int64)
            hidden, *_ = session.run(None, {"input_ids": ids, "attention_mask": mask,
                                           "token_type_ids": np.zeros_like(ids)})
            weighted = (hidden * mask[:, :, None]).sum(axis=1)
            pooled = weighted / mask.sum(axis=1, keepdims=True).clip(min=1)
            norm = np.linalg.norm(pooled, axis=1, keepdims=True).clip(min=1e-12)
            result.extend((pooled / norm).astype(np.float32).tolist())
        return result

    return embed
