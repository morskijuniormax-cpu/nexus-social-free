#!/usr/bin/env bash
# Lokalen llama.cpp-Server mit einem GGUF-Modell starten oder stoppen (Modellwechsel Autor ↔ Bewerter im selben Runner).
#   nexus/studio/llm.sh start <hf-repo> <datei> [kontext]
#   nexus/studio/llm.sh stop          (beendet den Server und löscht das Modell, damit Platz für das nächste ist)
# Erwartet llama-server unter $LLM_DIR/bin (Standard: ./llm). Alle Modelle: offene Lizenzen, kostenlos von Hugging Face.
set -euo pipefail
LLM_DIR=${LLM_DIR:-$PWD/llm}
case "${1:-}" in
  stop)
    pkill -f llama-server || true
    for _ in $(seq 1 30); do pgrep -f llama-server >/dev/null || break; sleep 1; done
    rm -f "$LLM_DIR"/*.gguf
    ;;
  start)
    repo=$2; file=$3; ctx=${4:-12288}
    T0=$(date +%s)
    mkdir -p "$LLM_DIR"
    [ -f "$LLM_DIR/$file" ] || curl -fsSL --retry 3 -o "$LLM_DIR/$file" "https://huggingface.co/$repo/resolve/main/$file"
    log="llm_${file%.gguf}.log"
    LD_LIBRARY_PATH="$LLM_DIR/bin" nohup "$LLM_DIR/bin/llama-server" -m "$LLM_DIR/$file" -c "$ctx" -t "$(nproc)" \
      --host 127.0.0.1 --port 8080 > "$log" 2>&1 &
    for _ in $(seq 1 240); do curl -sf http://127.0.0.1:8080/health >/dev/null && break; sleep 2; done
    curl -sf http://127.0.0.1:8080/health >/dev/null || { tail -n 40 "$log"; exit 1; }
    echo "LLM $file bereit nach $(( $(date +%s) - T0 )) s"
    ;;
  *) echo "Aufruf: llm.sh start <repo> <datei> [kontext] | stop" >&2; exit 2 ;;
esac
