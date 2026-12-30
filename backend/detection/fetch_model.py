"""Downloads the small local language model used for perplexity.

Run once per machine or in the deploy build step:
    python -m backend.detection.fetch_model

SmolLM-135M by Hugging Face, Apache-2.0. The revision and checksum are pinned.
"""
import hashlib
import os
import urllib.request
from pathlib import Path

REVISION = "1d461723eec654e65efdc40cf49301c89c0c92f4"
BASE = f"https://huggingface.co/HuggingFaceTB/SmolLM-135M/resolve/{REVISION}/"
MODEL_SHA256 = "9fc89b8ea13d2e8ee3edcc19e728af1eb556ae4945824998a61d9cbbb8029df2"


def model_dir() -> Path:
    default = Path(__file__).resolve().parents[1] / "models" / "smollm-135m"
    return Path(os.getenv("DETECTOR_MODEL_DIR") or default)


def _download(url: str, target: Path, sha256: str = "") -> None:
    partial = target.with_name(target.name + ".part")
    digest = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=60) as src, open(partial, "wb") as dst:
        while chunk := src.read(1 << 20):
            digest.update(chunk)
            dst.write(chunk)
    if sha256 and digest.hexdigest() != sha256:
        partial.unlink()
        raise RuntimeError(f"Checksum mismatch for {url}")
    partial.replace(target)


def main() -> None:
    folder = model_dir()
    folder.mkdir(parents=True, exist_ok=True)
    for remote, name, sha in (
        ("tokenizer.json", "tokenizer.json", ""),
        ("onnx/model_int8.onnx", "model_int8.onnx", MODEL_SHA256),
    ):
        target = folder / name
        if target.exists():
            print(f"ok       {name}")
            continue
        _download(BASE + remote, target, sha)
        print(f"fetched  {name} ({target.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
