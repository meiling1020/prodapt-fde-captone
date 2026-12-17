# Backend settings and models

[Developer index](../DEVELOPER_GUIDE.md)

Run commands from the capstone directory unless specified.

## Run the local Qwen model

Set `LOCAL_SLM_MODEL=qwen2.5:1.5b` in the capstone `.env`. From `frontend/`, run `npm run api` as usual. The API starts the [model server](../../scripts/operations/serve_training_slm.py) in the background. When the terminal shows `http://127.0.0.1:8767`, Qwen is ready for local requests. Existing listeners are left alone. Stopping the API stops the model process it started.

The [Day 22 offline lab](../../../Week%205/Day22%20-%20SLMS%20and%20Token%20Cost/inclass/SLM/SLM_Offline_Lab.ipynb) demonstrates loading from disk with `local_files_only=True`. RideDesk uses the Qwen2.5 1.5B Instruct checkpoint in that lab’s `models/qwen2.5-1.5b/` folder. Startup never downloads weights. The repository root `.venv/bin/python` must have compatible PyTorch, Transformers, Hugging Face Hub, FastAPI, Pydantic and Uvicorn packages. The launcher also recognises optional overrides in `capstone/.runtime/qwen-deps/`. This demo uses huggingface-hub 2.7.0 there for Transformers 5.24.0.

If the checkpoint or environment is missing, the API remains usable. Check the startup terminal for model errors. If both providers are unavailable, write the rider reply manually. Clear `LOCAL_SLM_MODEL` to disable local generation. Direct Uvicorn launches require `RIDEDESK_START_SLM=1` for automatic startup.

## Backend settings

The backend runs with defaults when no file exists. To customise it, run `cp -n .env.example .env` in the capstone directory, edit [the example settings](../../.env.example) in your private copy and restart the API. The backend finds this file even when launched from `frontend/`. Process environment variables take priority. Git ignores `.env`. Keep credentials out of the example and frontend.

| Variable | Default | Effect |
| --- | --- | --- |
| `TOP_K` | 3 | Maximum ranked results per query, including fare clauses and prior incidents, 1–100 |
| `THRESHOLD` | 0.7 | Minimum policy relevance and incident and cluster cosine similarity, 0–1 inclusive |
| `SAFETY_THRESHOLD` | 0.6 | Minimum leading score for a Safety suggestion, 0–1 inclusive |
| `SAFETY_MARGIN` | 0.15 | Minimum difference between the top two severity scores, 0–1 inclusive |
| `RRF_K` | 60 | Rank fusion constant, 1–1000 |
| `VECTOR_TIMEOUT_SECONDS` | 5 | Wait for vector results before BM25 fallback, greater than 0 and at most 30 seconds |

BM25 and vector search each retrieve up to `4 × TOP_K` candidates before fusion. The default of 3 allows 12 per branch. Setting `TOP_K=2` allows eight per branch and keeps up to two results.

The Workbench displays the strongest policy match and flags low scores for review. Full-document overviews stay complete. The full verified policy still governs the calculation. Invalid numeric settings stop startup. The local MiniLM encoder stays fixed to keep existing embeddings compatible.

## Optional model assistance

The fare endpoint calculates its recommendation first. If the evidence supports a refund or no-refund decision, the backend sends the disposition and route-deviation flag to the model. The model selects a reviewed note. The backend still owns the explanation, decision, amount, policy citations and approval. Access and evidence are rechecked before the result is displayed.

| Setting | Default | Purpose |
| --- | --- | --- |
| `OPENAI_API_KEY` | Empty | Set in the backend environment or private `.env` |
| `OPENAI_MODEL` | Empty | OpenAI model that supports Chat Completions and JSON output |
| `LOCAL_SLM_MODEL` | Empty | Local Qwen model served by the capstone Python server on `127.0.0.1:8767` |
| `OPENAI_SESSION_BUDGET_USD` | 0 | USD reservation limit for the lifetime of one backend process |
| `OPENAI_MAX_USD_PER_MILLION_TOKENS` | 0 | Use the greater of the selected model's input and output rates |
| `CHAT_SESSION_BUDGET_USD` | 0 | Separate per-process allowance for chat intent classification |
| `CHAT_MAX_USD_PER_MILLION_TOKENS` | 0 | Reservation rate for chat intent classification |
| `GENERATION_TIMEOUT_SECONDS` | 4 | Shared deadline for model assistance |
| `OPENAI_TIMEOUT_SECONDS` | 2 | Limit for the primary attempt within the shared deadline |
| `GENERATION_MAX_OUTPUT_TOKENS` | 64 | Completion cap sent to either provider |

The two model names apply to every generation workflow. Replace older model overrides with these two names. Empty values disable each provider. Both budgets default to zero and reset on restart. Chat intent uses only the chat allowance. Other workflows share the general allowance. A validation rejection stops generation without retrying another provider.

Edit the [backend settings](#backend-settings) and restart the API. Set the single `OPENAI_API_KEY` in the backend environment or private `.env`. The environment takes precedence. The hosted call also requires a model, rate and positive budget. The loopback SLM uses no key. Each call reserves an estimated upper amount from a 4,096-token input allowance plus the output limit. The reservation counts timeouts, resets on process restart and is an application estimate. Use the provider's project billing controls for account-wide spend. To exercise the local path alone, configure an installed local model and leave the OpenAI model blank.

- Inspect `generation_mode` and `generation_notice` in the API or the mode label in the Workbench.
- `openai` and `local_slm` can add a reviewed `generation_note`. A provider timeout or outage allows one local attempt within the shared deadline.
- A denied, unsafe or invalid response ends assistance for the request. `rules_only` keeps the deterministic findings. The Workbench shows **Unavailable** for a missing or unrecognised mode.

The [local model server](../../scripts/operations/serve_training_slm.py) loads Qwen with Transformers and accepts requests on `POST /generate`. The backend checks generated output before using it. The primary uses [OpenAI Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create). Live model access and hardware are tracked under Q-06.
