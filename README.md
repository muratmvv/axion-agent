## Quick start (Local Ollama + Web UI)

```sh
pip install -e .
axion --web
```

# Axion

**Source code:** [github.com/muratmvv/axion-agent](https://github.com/muratmvv/axion-agent) · **Model adapter:** [huggingface.co/muratmexe/axion-14b](https://huggingface.co/muratmexe/axion-14b) · **License:** MIT

**Axion is an autonomous AI agent designed to run on the user's own computer.** The long-term goal is a downloadable agent for coding, research, deep research, files, data analysis, browser and desktop work, and connected applications. Users prompt Axion; its runtime plans, calls tools, checks results, and reports what it did.

Axion is not a hosted API wrapper. The model inference path is local, so prompts and workspace files are not sent to a model API. There is no required per-token API bill. Hardware, storage, and electricity are still required. Online research and connected services make network requests only when the user approves them; those requests go to the selected service.

## Current implementation status

This repository is an early runtime milestone, not the finished universal agent. The current code provides:

- A local Transformers/PEFT path that loads the published Axion adapter over the base named in its adapter metadata.
- An optional Ollama loopback backend for a locally exported Axion GGUF model.
- A bounded tool loop with nested JSON tool-call parsing and a multi-turn CLI chat.
- An optional Turkish/English browser chat served only on `127.0.0.1`.
- File listing and reading plus review-before-write code/text edits inside a configured workspace.
- Safe arithmetic plus optional isolated Python execution.
- Optional Python execution only in a disposable Docker container with networking disabled, no host folders mounted, resource limits, and explicit code review/approval. Users can choose up to five workspace files; Axion shows their paths, sizes, and hashes, then copies the reviewed files into the isolated local container.
- Local report writing with an explicit confirmation.
- Optional web search and HTTPS page reading with explicit, exact-content approval before network requests.
- Bounded multi-source research that reads up to four distinct public HTTPS pages, with separate consent for the search query and every page request.
- Hugging Face telemetry opt-out in the runtime.
- Optional local task traces; persistence is off by default and can be enabled explicitly.

Still to build before calling this a release-ready, general-purpose agent: robust browser and desktop control, more integrations, persistent task/session management, polished desktop installers, hardware-aware model setup, and broad task evaluations. The loopback browser chat is an early local interface, not full browser automation. The agent must not claim capabilities until they exist and pass evaluation.

## The Axion model

The Kaggle training notebook fine-tunes `unsloth/Qwen2.5-14B-Instruct-bnb-4bit` with LoRA/QLoRA. The public adapter's `adapter_config.json` confirms that exact base ID. Axion is therefore a fine-tuned adapter, not a 14B model pretrained from scratch. Users need both the adapter and its compatible base, unless they download a merged export.

The Hugging Face model card now names the base verified in the adapter metadata and Kaggle training cell. The adapter was loaded with its base in Kaggle and returned `4` for a short arithmetic smoke test. This verifies basic loading and generation only; tool-use quality, GGUF export, and broad task performance remain unverified.

## Quick start (Transformers backend)

Use Python 3.10+ with a compatible NVIDIA GPU and CUDA-enabled PyTorch. The `local-model` extra requires PyTorch 2.6+, Transformers 5.20.2+, and bitsandbytes 0.46.1+. A 14B model is large; 4-bit quantization reduces memory needs but does not make it suitable for every computer.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[local-model]'
export AXION_WORKSPACE="$PWD/axion_workspace"
axion "Summarize the Markdown files in my workspace and cite their names."
```

To use the optional local browser interface, run `axion --web` and open `http://127.0.0.1:8765` on the same computer. It does not expose a public network listener.

The first model load downloads public model files from Hugging Face if they are not cached. This transfers model artifacts to the computer; Axion prompts are not sent with that download. To require an offline load after all files are cached, set `AXION_OFFLINE=1`.

## Optional Ollama backend

On a compatible Unsloth export environment, create an Axion GGUF and matching Ollama Modelfile:

```sh
python scripts/export_gguf.py --quant q4_k_m
ollama create axion-14b -f dist/axion-14b-gguf/Modelfile
```

Then select the local model with:

```sh
export AXION_BACKEND=ollama
export AXION_OLLAMA_MODEL=axion-14b:latest
axion "Plan a research task and explain each verified step."
```

The runtime calls Ollama only at `127.0.0.1:11434`. It does not fall back to a cloud model.

## Privacy behavior

- The model prompt is sent to the configured local inference runtime only.
- The runtime contains no analytics or prompt-upload code.
- Hugging Face model files may be downloaded on first run; this is an inbound model download.
- `web_search` prompts before sending the search query to DuckDuckGo. Declining cancels that tool call.
- `read_webpage` prompts before requesting the exact HTTPS URL, refuses private IP targets, pins the request to a checked public address, and does not follow redirects automatically.
- `deep_research` searches once, then reads up to four distinct HTTPS results. It asks before the exact search query and each URL; the model receives source titles, URLs, and extracted text for a cited synthesis.
- `write_report` prompts before writing a new file inside the Axion workspace.
- `write_file` displays the full proposed diff and requires approval before creating or replacing a small text/code file in the workspace.
- `run_python` uses the locally installed `python:3.12-alpine` Docker image with no network or host directory mounts. Axion never pulls this image automatically; install Docker and fetch the image separately. If Docker or its daemon is unavailable, code execution stays disabled. Up to five explicitly selected workspace files can be copied into the disposable container after their names, sizes, and hashes are shown.
- The optional browser chat binds to loopback, uses same-origin and per-process token checks for actions, and keeps task state in the local process.
- File tools are confined to that workspace. Host-shell execution and unrestricted host Python execution are not enabled.
- Conversation history stays in memory for the current CLI session. Persistent run traces are off by default; if `AXION_SAVE_RUNS=1`, the task text and tool inputs/results are stored locally under the workspace's `axion_runs/` directory. Review or delete these files as needed.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `AXION_ADAPTER` | `muratmexe/axion-14b` | Hugging Face adapter repository or local adapter directory |
| `AXION_BASE_MODEL` | Adapter metadata | Explicit compatible base override |
| `AXION_BACKEND` | `transformers` | `transformers` or `ollama` |
| `AXION_OLLAMA_MODEL` | `axion-14b:latest` | Model name already installed in local Ollama |
| `AXION_WORKSPACE` | `./axion_workspace` | Local file-tool boundary |
| `AXION_MAX_STEPS` | `8` | Maximum model/tool turns per task (hard capped at 20) |
| `AXION_OFFLINE` | `0` | Set to `1` after model files are cached to prohibit Hub downloads |
| `AXION_SAVE_RUNS` | `0` | Set to `1` to store prompts, model replies, and tool results in local `axion_runs/` JSONL files |

## Roadmap

1. Confirm the adapter's exact base and chat template; export a tested GGUF for local desktop use.
2. Add resumable runs and a richer task ledger; opt-in JSONL traces are available now.
3. Strengthen browser research and add browser actions with visible permissions and source provenance.
4. Test and harden the Docker-based code runner on supported platforms; never enable unrestricted host execution.
5. Extend the loopback chat into a polished desktop UI; add memory controls, connector permissions, and installers for macOS, Windows, and Linux.
6. Evaluate coding, research, browser, multilingual, privacy, and recovery tasks against fixed baselines before making performance claims.

## Development

Source code is under `src/axion_agent` and is licensed under MIT. See [the product brief](../axion_product_brief.md) for the product direction. A broad model/data redistribution review, real task benchmarks, and tested GGUF export remain release follow-ups.

Run the local runtime checks with `PYTHONPATH=src python -m unittest discover -s tests -v`. These checks use a fake model and do not establish Axion model quality or verify the Hugging Face weights.

Run the small local tool-choice benchmark with `PYTHONPATH=src python scripts/evaluate_tool_use.py`. It writes prompts and outputs to a local JSON file. Its six cases are a smoke benchmark, not a broad capability, safety, or model-comparison claim.
