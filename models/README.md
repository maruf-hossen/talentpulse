# Model file

Place a 3B-class GGUF here named `model.gguf`. Weights are NOT committed
(too large, and licensing). Download one, e.g.:

- Llama 3.2 3B Instruct (Q4_K_M) — good general choice
- Qwen2.5 3B Instruct (Q4_K_M)   — strong at structured extraction

Example (using huggingface-cli or a direct download), then rename/symlink to
`model.gguf` in this folder:

    # inside this models/ directory
    # download your chosen *.Q4_K_M.gguf, then:
    ln -s Llama-3.2-3B-Instruct-Q4_K_M.gguf model.gguf

Sizing at Q4_K_M:
- 3B ≈ 2.0–2.5 GB RAM
- 1B ≈ 0.8–1.0 GB RAM (lighter, lower quality)

The llama.cpp server loads whatever is at /models/model.gguf (see the
`command:` in docker-compose.yml). To use a different file, change the -m path.
