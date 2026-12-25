"""Start, check and stop the local llama.cpp servers used by Phase 11 (embeddings and one chat model). Loopback only, standard library only.

  uv run python phase-11/local_models.py up [minilm,bge,nomic,qwen7b,qwen9b]   # default: the three embedders and qwen7b
  uv run python phase-11/local_models.py status | verify | down [names]

Nothing here downloads. Runtime: the official llama.cpp v1.2.0 (build b13368) Vulkan Windows binary in `.sim/llama/bin` (git-excluded). The
embedding GGUFs are in `.sim/llama/models`. The qwen7b chat model is a blob already in the local Ollama model store ($OLLAMA_MODELS); a blob is a
plain GGUF file, so Ollama itself is not needed. (The store's qwen3.6:27b blob does NOT load in upstream llama.cpp b13368: "key
qwen35.rope.dimension_sections has wrong array length".) qwen2.5-coder:7b does not emit tool calls this server can parse, so the tool-calling
agents use Qwen3.5-9B, kept outside the repository in ~/.cache/ai-agent-lab/models because the D: drive is nearly full. `verify` compares every file with the SHA-256 pinned below.
"""
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
HOME = os.path.join(ROOT, ".sim", "llama")
SERVER = os.path.join(HOME, "bin", "llama-server.exe" if os.name == "nt" else "llama-server")
PIDS = os.path.join(HOME, "pids.json")
_OLLAMA = os.path.join(os.environ.get("OLLAMA_MODELS", ""), "blobs")

EMBED = {
    "minilm": {"port": 8091, "file": "all-MiniLM-L6-v2-ggml-model-f16.gguf", "sha256": "797b70c4edf85907fe0a49eb85811256f65fa0f7bf52166b147fd16be2be4662",
               "model": "sentence-transformers/all-MiniLM-L6-v2", "source": "second-state/All-MiniLM-L6-v2-Embedding-GGUF@544f204f", "license": "Apache-2.0", "quant": "f16",
               "dims": 384, "pooling": "mean", "query_prefix": "", "doc_prefix": "", "ctx": 512},
    "bge": {"port": 8092, "file": "bge-small-en-v1.5-f16.gguf", "sha256": "f0b2fef971e8366438bfd2d9aefea1b0115919389448806d290237f638bae999",
            "model": "BAAI/bge-small-en-v1.5", "source": "CompendiumLabs/bge-small-en-v1.5-gguf@d32f8c04", "license": "MIT", "quant": "f16",
            "dims": 384, "pooling": "cls", "query_prefix": "Represent this sentence for searching relevant passages: ", "doc_prefix": "", "ctx": 512},
    "nomic": {"port": 8093, "file": "nomic-embed-text-v1.5.Q8_0.gguf", "sha256": "3e24342164b3d94991ba9692fdc0dd08e3fd7362e0aacc396a9a5c54a544c3b7",
              "model": "nomic-ai/nomic-embed-text-v1.5", "source": "nomic-ai/nomic-embed-text-v1.5-GGUF@0188c9bf", "license": "Apache-2.0", "quant": "Q8_0",
              "dims": 768, "pooling": "mean", "query_prefix": "search_query: ", "doc_prefix": "search_document: ", "ctx": 2048},
}
CHAT = {
    "qwen7b": {"port": 8090, "file": os.path.join(_OLLAMA, "sha256-60e05f2100071479f596b964f89f510f057ce397ea22f2833a0cfe029bfc2463"),
               "sha256": "60e05f2100071479f596b964f89f510f057ce397ea22f2833a0cfe029bfc2463", "model": "qwen2.5-coder:7b", "source": "local Ollama store", "license": "Apache-2.0",
               "quant": "Q4_K_M", "ctx": 65536, "extra": ["-np", "4"]},
    "qwen9b": {"port": 8094, "file": os.path.join(os.path.expanduser("~"), ".cache", "ai-agent-lab", "models", "Qwen3.5-9B-Q4_K_M.gguf"),
               "sha256": "03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8", "model": "Qwen3.5-9B", "source": "unsloth/Qwen3.5-9B-GGUF@3885219b", "license": "Apache-2.0",
               "quant": "Q4_K_M", "ctx": 49152, "extra": ["-np", "4", "--reasoning-budget", "0"]},
}
ALL = {**EMBED, **CHAT}


def path_of(name):
    f = ALL[name]["file"]
    return f if os.path.isabs(f) else os.path.join(HOME, "models", f)


def base_url(name):
    return f"http://127.0.0.1:{ALL[name]['port']}/v1"


def healthy(name, timeout=1.5):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{ALL[name]['port']}/health", timeout=timeout) as r:
            return json.load(r).get("status") == "ok"
    except Exception:  # noqa: BLE001
        return False


def installed(name):
    return os.path.exists(SERVER) and os.path.exists(path_of(name))


def _pids():
    return json.load(open(PIDS)) if os.path.exists(PIDS) else {}


def up(names, wait=180):
    pids = _pids()
    for n in names:
        if healthy(n):
            continue
        if not installed(n):
            raise SystemExit(f"{n}: runtime or model file missing ({path_of(n)}); see docs/phase-11/PHASE_11_ARCHITECTURE.md")
        m = ALL[n]
        cmd = [SERVER, "-m", path_of(n), "--host", "127.0.0.1", "--port", str(m["port"]), "-c", str(m["ctx"]), "--alias", m["model"], "--offline"]
        cmd += ["--embeddings", "--pooling", m["pooling"], "-ub", str(m["ctx"]), "-b", str(m["ctx"]), "-np", "1"] if n in EMBED else m["extra"]
        log = open(os.path.join(HOME, f"{n}.log"), "w")
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        pids[n] = subprocess.Popen(cmd, stdout=log, stderr=log, stdin=subprocess.DEVNULL, creationflags=flags).pid
        json.dump(pids, open(PIDS, "w"))
    t = time.time()
    while [n for n in names if not healthy(n)]:
        if time.time() - t > wait:
            raise SystemExit(f"not healthy after {wait}s: {[n for n in names if not healthy(n)]}; see .sim/llama/*.log")
        time.sleep(0.5)


def down(names=None):
    pids = _pids()
    for n, pid in {k: v for k, v in pids.items() if not names or k in names}.items():     # only a process that is still llama-server is stopped: a pid can be reused
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/FI", f"PID eq {pid}", "/FI", "IMAGENAME eq llama-server.exe"], capture_output=True)
        else:
            subprocess.run(["kill", str(pid)], capture_output=True)
        pids.pop(n)
        print("stopped", n)
    json.dump(pids, open(PIDS, "w"))


def verify():
    ok = True
    for n in ALL:
        if not os.path.exists(path_of(n)):
            print(n, "MISSING"); continue
        good = hashlib.file_digest(open(path_of(n), "rb"), "sha256").hexdigest() == ALL[n]["sha256"]
        ok &= good
        print(n, "sha256 ok" if good else "SHA-256 MISMATCH")
    return ok


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "up":
        up(sys.argv[2].split(",") if len(sys.argv) > 2 else ["minilm", "bge", "nomic", "qwen7b"])
    if cmd == "down":
        down(sys.argv[2].split(",") if len(sys.argv) > 2 else None)
    elif cmd == "verify":
        sys.exit(0 if verify() else 1)
    else:
        for n in ALL:
            print(f"{n:8} installed={installed(n)} healthy={healthy(n)} {base_url(n)} {ALL[n]['model']}")
