#!/usr/bin/env bash
set -euo pipefail
umask 077
home="$HOME/.local/share/gbi-qwen"
mkdir -p "$home"
cd "$home"
release=b13004
archive=llama-b13004-bin-ubuntu-x64.tar.gz
model=Qwen3-4B-Q4_K_M.gguf
revision=bc640142c66e1fdd12af0bd68f40445458f3869b
hash=7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5
if [[ ! -x llama-b13004/llama-completion ]]; then
  gh release download "$release" -R ggml-org/llama.cpp -p "$archive" --clobber
  tar -xzf "$archive"
fi
if ! printf '%s  %s\n' "$hash" "$model" | sha256sum -c -; then
  curl -fL --max-time 600 --retry 0 -o "$model.part" "https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/$revision/$model"
  printf '%s  %s\n' "$hash" "$model.part" | sha256sum -c -
  mv "$model.part" "$model"
fi
./llama-b13004/llama-completion --version
