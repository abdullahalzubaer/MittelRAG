"""The public datasets: fixed versions, download, reading."""

import hashlib
import json

import httpx

from mittelrag import ROOT

DATA, RAW = ROOT / "data", ROOT / "data" / "raw"

# fixed versions (git commits of the Hugging Face datasets), so a rebuild gives the same data
SOURCES = {
    "enterprise": ("onyx-dot-app/EnterpriseRAG-Bench", "69916e31c68aa5963c00248fd7f0bc12d04fd235",
                   ["data/questions/test.parquet", "data/documents/test.parquet"]),
    "wix": ("Wix/WixQA", "d662dc42479c14e202eccd832f8c4b66a035c4cc",
            ["wixqa_expertwritten/test.jsonl", "wix_kb_corpus/wix_kb_corpus.jsonl"]),
    "german": ("DiscoResearch/germanrag", "dcaafc4bf5b44c96a1ced56c0a7d42da5a3a2c45", ["germanrag.jsonl"]),
}


def download(name: str) -> list:
    repo, revision, files = SOURCES[name]
    paths = []
    for file in files:
        path = RAW / name / file.replace("/", "_")
        if not path.exists():
            print(f"downloading {repo}/{file}")
            path.parent.mkdir(parents=True, exist_ok=True)
            part = path.with_suffix(".part")  # renamed only when complete, so a broken download is never used
            url = f"https://huggingface.co/datasets/{repo}/resolve/{revision}/{file}"
            with httpx.stream("GET", url, follow_redirects=True, timeout=120) as r, open(part, "wb") as f:
                r.raise_for_status()
                f.writelines(r.iter_bytes())
            part.rename(path)
        paths.append(path)
    return paths


def read_jsonl(path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def german_passages() -> tuple[dict, dict]:
    """GermanRAG: {passage id: text} and {question: correct passage id and answer} for its answerable questions."""
    rows = read_jsonl(download("german")[0])
    ids = {text: "ger_" + hashlib.sha256(text.encode()).hexdigest()[:12]
           for text in sorted({c for r in rows for c in r["contexts"]})}
    correct = {r["question"]: {"passage": ids[r["contexts"][r["positive_ctx_idx"]]], "answer": r["answer"]}
               for r in rows if r["positive_ctx_idx"] >= 0}
    return {i: text for text, i in ids.items()}, correct
