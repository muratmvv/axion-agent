# Third-party notices

The Axion source package does not include third-party model weights or training datasets. Model use/download is controlled by the selected backend and model repository terms.

## Model and training material

- The Kaggle training cell names [unsloth/Qwen2.5-14B-Instruct-bnb-4bit](https://huggingface.co/unsloth/Qwen2.5-14B-Instruct-bnb-4bit); its model page states Apache-2.0. The Axion adapter's exact base revision still needs to be confirmed from its `adapter_config.json`.
- [HuggingFaceH4/ultrachat_200k](https://huggingface.co/datasets/HuggingFaceH4/ultrachat_200k) is labeled MIT by its dataset card.
- [NousResearch/hermes-function-calling-v1](https://huggingface.co/datasets/NousResearch/hermes-function-calling-v1) is labeled Apache-2.0 by its dataset card.

These are attribution records from the referenced cards, not a legal opinion or a declaration that Axion can be redistributed under one combined license. Review the exact model and data revisions and publish model-specific terms before release.

## Runtime packages

The optional `local-model` extra installs PyTorch, Transformers, PEFT, bitsandbytes, and Hugging Face Hub packages. They are dependencies installed by the user, not copied into this source repository. Each dependency retains its own license and notices.

## Axion source license

No source-code license has been selected for this repository yet. Do not assume the adapter's model license also licenses the Axion runtime source.
