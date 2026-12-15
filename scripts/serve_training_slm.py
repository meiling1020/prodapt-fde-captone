"""Serve the Day 22 Qwen checkpoint via the capstone's loopback model interface."""

import argparse
from pathlib import Path
from threading import Lock
from typing import Literal

import torch
import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from transformers import AutoModelForCausalLM, AutoTokenizer

MODEL = "qwen2.5:1.5b"
TRAINING_MODEL = (Path(__file__).resolve().parents[2] / "Week 5" / "Day22 - SLMS and Token Cost"
                  / "inclass" / "SLM" / "models" / "qwen2.5-1.5b")


class Message(BaseModel):
    role: Literal["system", "user"]
    content: str = Field(max_length=4096)


class Completion(BaseModel):
    model: Literal["qwen2.5:1.5b"]
    messages: list[Message] = Field(min_length=2, max_length=2)
    max_tokens: int = Field(ge=1, le=256)
    temperature: float = Field(default=0, ge=0, le=1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-path", type=Path, default=TRAINING_MODEL,
                        help="Path to the local Day 22 Qwen2.5 1.5B Instruct checkpoint")
    model_path = parser.parse_args().model_path
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    dtype = torch.float16 if device == "mps" else torch.float32
    tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(model_path, dtype=dtype, local_files_only=True).to(device).eval()
    lock = Lock()
    app = FastAPI()

    @app.post("/v1/chat/completions")
    def complete(body: Completion):
        if not lock.acquire(blocking=False):
            raise HTTPException(503, "Local model is busy")
        try:
            inputs = tokenizer.apply_chat_template(
                [message.model_dump() for message in body.messages], add_generation_prompt=True,
                tokenize=True, return_tensors="pt", return_dict=True,
            ).to(device)
            prompt_tokens = inputs["input_ids"].shape[-1]
            if prompt_tokens > 2048:
                raise HTTPException(422, "Local model input is too long")
            sampling = {"do_sample": True, "temperature": body.temperature} if body.temperature else {"do_sample": False}
            with torch.inference_mode():
                result = model.generate(**inputs, max_new_tokens=body.max_tokens, **sampling)
            tokens = result[0, prompt_tokens:].tolist()
            stop = tokens[-1] in model.generation_config.eos_token_id
            return {"choices": [{"message": {"content": tokenizer.decode(tokens, skip_special_tokens=True)},
                                 "finish_reason": "stop" if stop else "length"}],
                    "usage": {"total_tokens": prompt_tokens + len(tokens)}}
        finally:
            lock.release()

    warmup = tokenizer("Hello", return_tensors="pt").to(device)
    with torch.inference_mode():
        model.generate(**warmup, max_new_tokens=1, do_sample=False)
    uvicorn.run(app, host="127.0.0.1", port=11434, access_log=False)


if __name__ == "__main__":
    main()
