"""Export the public Axion PEFT adapter as a local Q4_K_M GGUF for Ollama."""

from __future__ import annotations

import argparse
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--adapter", default="muratmexe/axion-14b")
    parser.add_argument("--output", default="./dist/axion-14b-gguf")
    parser.add_argument("--quant", default="q4_k_m", choices=("q4_k_m", "q5_k_m", "q8_0", "f16"))
    args = parser.parse_args()

    try:
        from unsloth import FastLanguageModel
    except ImportError as exc:
        raise SystemExit("Install Unsloth in the export environment before converting the adapter.") from exc

    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=args.adapter,
        max_seq_length=2048,
        dtype=None,
        load_in_4bit=True,
    )
    model.save_pretrained_gguf(str(output), tokenizer, quantization_method=args.quant)
    candidate_dirs = [output, output.with_name(output.name + "_gguf")]
    candidate_dirs.extend(output.parent.glob(output.name + "*"))
    gguf_files = sorted({item.resolve() for directory in candidate_dirs if directory.exists() for item in directory.rglob("*.gguf")})
    quant_tag = args.quant.upper()
    preferred = [item for item in gguf_files if quant_tag in item.name.upper()]
    if len(preferred) == 1:
        selected = preferred[0]
    elif len(gguf_files) == 1:
        selected = gguf_files[0]
    else:
        names = ", ".join(str(item) for item in gguf_files) or "no GGUF files found"
        raise SystemExit(f"Could not identify one exported GGUF ({names}); inspect the Unsloth conversion output.")
    output.mkdir(parents=True, exist_ok=True)
    modelfile = output / "Modelfile"
    modelfile.write_text(
        f'FROM {selected}\nPARAMETER temperature 0\nPARAMETER num_ctx 2048\nPARAMETER stop "<|im_end|>"\n',
        encoding="utf-8",
    )
    print(f"GGUF export: {selected}")
    print(f"Ollama Modelfile: {modelfile.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
