---
base_model:
  - unsloth/Qwen2.5-14B-Instruct-bnb-4bit
library_name: peft
pipeline_tag: text-generation
license: apache-2.0
tags:
  - qwen2
  - lora
  - tool-use
  - local-inference
language:
  - en
---

# Axion-14B LoRA adapter

Axion-14B is a LoRA/QLoRA fine-tune adapter for the exact base model listed above. It is not a foundation model trained from scratch and it is not a complete autonomous-agent application. Use it with the compatible base weights or through the Axion local runtime.

## Training recipe supplied with the project

The Kaggle notebook loads `unsloth/Qwen2.5-14B-Instruct-bnb-4bit` and fine-tunes with LoRA using supervised fine-tuning. The provided cell uses 800 rows from `HuggingFaceH4/ultrachat_200k`, 800 from `NousResearch/hermes-function-calling-v1`, and 45 rows formed by repeating the same three hand-written Axion samples 15 times. It runs for 150 training steps. This is an experimental small fine-tune; the reported training loss is not a capability benchmark.

The cell serializes conversations with ChatML markers and adds custom `<tool_call>...</tool_call>` examples. The repository includes a chat template that can format tool calls/results. Tool behavior and the exported runtime format should be evaluated before relying on them.

## Known limitations

- No public benchmark result is provided here. Do not infer superiority, reliable autonomous execution, or broad multilingual capability from the training loss or training sample count.
- The upstream data identified in the notebook is English-focused; a few hand-written examples do not establish multilingual quality.
- Tool calls are model-generated text. They must be parsed and checked by a separate runtime allowlist; the model alone does not execute tools.
- This adapter requires the exact compatible base model, local compute, and compatible inference software. The 14B base is resource-intensive.

## Data and base attribution

- Base: [unsloth/Qwen2.5-14B-Instruct-bnb-4bit](https://huggingface.co/unsloth/Qwen2.5-14B-Instruct-bnb-4bit), identified by the adapter metadata; its model card states Apache-2.0.
- [HuggingFaceH4/ultrachat_200k](https://huggingface.co/datasets/HuggingFaceH4/ultrachat_200k), dataset card labels MIT.
- [NousResearch/hermes-function-calling-v1](https://huggingface.co/datasets/NousResearch/hermes-function-calling-v1), dataset card labels Apache-2.0.

See the source repository's [third-party notices](../THIRD_PARTY_NOTICES.md) and [model provenance notes](../docs/MODEL_PROVENANCE.md) for additional context. License labels are attributed to their published cards and are not a legal opinion.
