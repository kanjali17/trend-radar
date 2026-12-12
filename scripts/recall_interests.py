"""Generate a private, reviewable Since profile using the local Recall CLI."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from datetime import datetime

# Prefer a concrete tool or task to a broad category when both qualify.
TERMS = {
    "Coding agents": ["Codex", "Claude Code", "coding agent", "GitHub Copilot"],
    "Speech recognition": ["Whisper", "speech recognition", "speech to text", "transcription"],
    "Local models": ["Ollama", "llama.cpp", "LM Studio", "local inference", "MLX"],
    "Video generation": ["text to video", "video generation"],
    "Music generation": ["music generation", "text to music"],
    "Image generation": ["image generation", "text to image"],
    "Retrieval": ["embeddings", "vector search", "semantic search"],
    "iOS": ["SwiftUI", "Xcode", "iOS"],
    "Android": ["Android"],
    "Gemini": ["Gemini"],
    "Claude": ["Claude"],
    "ChatGPT": ["ChatGPT"],
    "Qwen": ["Qwen"],
    "python": ["python", "pytorch"],
    "llm-apps": ["LLM", "Claude", "Codex", "ChatGPT", "Gemini"],
    "computer-vision": ["computer vision", "OpenCV"],
    "robotics": ["robotics", "robot"],
    "mobile": ["Android", "SwiftUI", "iOS"],
    "infra": ["Kubernetes", "Docker", "Postgres"],
    "startups": ["startup", "Y Combinator"],
    "research": ["arxiv", "NeurIPS"],
    "policy": ["AI regulation", "AI Act"],
    "React": ["ReactJS", "Next.js"],
    "TypeScript": ["TypeScript"],
    "Rust": ["Rust"],
    "OpenAI": ["OpenAI", "ChatGPT", "Codex"],
    "Anthropic": ["Anthropic", "Claude"],
    "Google": ["Gemini", "DeepMind"],
    "Nvidia": ["Nvidia", "CUDA"],
    "GitHub": ["GitHub"],
}
BROWSERS = {"Safari", "Google Chrome", "Firefox", "Arc", "Brave Browser", "Microsoft Edge", "Dia", "Comet"}


def evidence(rows):
    hits = set()
    for row in rows:
        if row["kind"] != "screen" or row.get("app") not in BROWSERS:
            continue
        title = row.get("windowTitle", "").lower()
        url = row.get("url", "").lower()
        if title.strip() == "since" or title.strip().endswith(" · since") or "trend radar" in title or "trend-radar" in url or "localhost" in url or "127.0.0.1" in url:
            continue
        when = datetime.fromisoformat(row["time"].replace("Z", "+00:00"))
        hits.add(int(when.timestamp()))
    return hits


def suggestions(search):
    cache = {}
    selected = []
    for label, words in TERMS.items():
        hits = set()
        for word in words:
            if word not in cache:
                cache[word] = evidence(search(word))
            hits.update(cache[word])
        if hits and max(hits) - min(hits) >= 30 * 60:
            selected.append(label)
    return {"version": 1, "topics": selected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", default=str(Path.home() / "Applications/Recall.app/Contents/MacOS/recall"))
    parser.add_argument("--data-dir")
    parser.add_argument("--output", default="Recall-interests.json")
    args = parser.parse_args()

    def search(word):
        cmd = [args.cli, "search", word, "--mode", "keyword", "--kind", "screen",
               "--since", "14d", "--limit", "100", "--json"]
        if args.data_dir:
            cmd.extend(["--data-dir", args.data_dir])
        result = subprocess.run(cmd, capture_output=True, timeout=25, check=True)
        return json.loads(result.stdout)

    try:
        profile = suggestions(search)
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, AttributeError):
        raise SystemExit("Recall search failed. Check your CLI version and profile using Recall. No export written.") from None
    if not profile["topics"]:
        raise SystemExit("No repeated browser topics found. No export written.")
    with os.fdopen(os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        json.dump(profile, out)
    print("Open Radar → For you → Recall to review the suggestions.")


if __name__ == "__main__":
    main()
