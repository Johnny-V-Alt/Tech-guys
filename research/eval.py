"""Frozen-corpus retrieval evaluation. No model calls or invented answer scores.

Run ``python -m research.eval --help``. The fixture is synthetic and has not
received independent human review; its scores are engineering diagnostics only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import statistics
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).with_name("fixtures")
MODES = ("keyword", "vector", "hybrid", "rerank")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_dataset(directory: Path = FIXTURES) -> tuple[dict, dict, dict]:
    """Verify immutable bytes, evidence labels and event-level split isolation."""
    manifest = read_json(directory / "manifest.json")
    for filename, expected in manifest["sha256"].items():
        if Path(filename).name != filename:
            raise ValueError("Manifest paths must be local filenames")
        if sha256(directory / filename) != expected:
            raise ValueError(f"Frozen fixture hash mismatch: {filename}")
    snapshot = read_json(directory / "snapshot.json")
    questions = read_json(directory / "questions.json")
    articles = {a["id"]: a for a in snapshot["articles"]}
    if len(articles) != len(snapshot["articles"]):
        raise ValueError("Duplicate article id")
    seen_questions: set[str] = set()
    event_splits: dict[str, str] = {}
    body_splits: dict[str, str] = {}
    for item in questions["items"]:
        if item["id"] in seen_questions:
            raise ValueError("Duplicate question id")
        seen_questions.add(item["id"])
        split = item["split"]
        if split not in {"dev", "validation"}:
            raise ValueError("Unknown split")
        for event in item["event_ids"]:
            if event_splits.setdefault(event, split) != split:
                raise ValueError(f"Event leakage across splits: {event}")
        if bool(item["expected_articles"]) != item["answerable"]:
            raise ValueError("Answerability disagrees with relevance labels")
        for aid in item["expected_articles"]:
            if aid not in articles or articles[aid]["event_id"] not in item["event_ids"]:
                raise ValueError("Relevance label points outside the question event")
        for evidence in item["expected_evidence"]:
            article = articles[evidence["article_id"]]
            body = article.get("content_text") or ""
            if body[evidence["start"]:evidence["end"]] != evidence["quote"]:
                raise ValueError(f"Gold evidence mismatch: {item['id']}")
            if evidence["content_hash"] != article["content_sha256"]:
                raise ValueError("Gold evidence hash mismatch")
    # Reprints and identical bodies must not cross event partitions either.
    for article in snapshot["articles"]:
        body = article.get("content_text") or ""
        if hashlib.sha256(body.encode()).hexdigest() != article["content_sha256"]:
            raise ValueError(f"Article content hash mismatch: {article['id']}")
        split = event_splits.get(article["event_id"])
        if split and body:
            for identity in ("sha:" + article["content_sha256"], "dedup:" + article["dedup_key"]):
                if body_splits.setdefault(identity, split) != split:
                    raise ValueError(f"Content leakage across splits: {article['id']}")
    if snapshot["generated_at"] != manifest["as_of"]:
        raise ValueError("Frozen snapshot timestamp mismatch")
    return manifest, snapshot, questions


def retrieval_metrics(hits: list[dict], item: dict, articles: dict[str, dict], k: int) -> dict:
    """Binary article-group relevance; only the first K raw chunks consume budget."""
    def identity(aid: str) -> str:
        article = articles.get(aid, {})
        return article.get("dedup_key") or aid

    gold = {identity(aid) for aid in item["expected_articles"]}
    groups: list[str] = []
    for hit in hits[:k]:
        group = identity(hit["article_id"])
        if group not in groups:
            groups.append(group)
    relevant = [int(group in gold) for group in groups]
    matched = len(gold.intersection(groups))
    first = next((i + 1 for i, label in enumerate(relevant) if label), None)
    dcg = sum(label / math.log2(rank + 2) for rank, label in enumerate(relevant))
    ideal = sum(1 / math.log2(rank + 2) for rank in range(min(len(gold), k)))
    evidence = item["expected_evidence"]
    covered = sum(any(
        hit["article_id"] == ev["article_id"]
        and hit.get("content_hash") == ev["content_hash"]
        and hit.get("start", -1) <= ev["start"]
        and hit.get("end", -1) >= ev["end"]
        and ev["quote"] in hit.get("text", "")
        for hit in hits[:k]
    ) for ev in evidence)
    return {
        "recall_at_k": matched / len(gold) if gold else None,
        "precision_at_k": matched / len(groups) if gold and groups else (0.0 if gold else None),
        "mrr_at_k": 1 / first if first else (0.0 if gold else None),
        "ndcg_at_k": dcg / ideal if ideal else None,
        "gold_evidence_coverage": covered / len(evidence) if evidence else None,
        "no_answer_retrieval_empty": not hits if not item["answerable"] else None,
        "retrieved_chunks": len(hits[:k]), "retrieved_unique_groups": len(groups),
        "relevant_groups": len(gold),
    }


def report_metrics(report: dict | None, hits: list[dict], item: dict, articles: dict) -> dict:
    """Validate provenance mechanically; semantic support requires human labels.

    A matching citation proves that the quote exists, not that a claim follows
    from it. Optional ``support_annotations`` are therefore a separate input.
    """
    empty = {"citation_validity": None, "citation_count": 0,
             "unsupported_claim_rate": None, "annotated_claim_count": 0,
             "refusal_correctness": None}
    if report is None:
        return empty
    chunks = {hit["chunk_id"]: hit for hit in hits}
    citations = [citation for claim in report.get("claims", []) for citation in claim.get("citations", [])]
    valid = 0
    for citation in citations:
        chunk = chunks.get(citation.get("chunk_id"))
        article = articles.get(citation.get("article_id"))
        if not chunk or not article:
            continue
        start = citation.get("start_char", citation.get("start"))
        end = citation.get("end_char", citation.get("end"))
        if not isinstance(start, int) or not isinstance(end, int) or start < 0 or end <= start:
            continue
        body = article.get("content_text") or ""
        if (chunk["article_id"] == article["id"]
                and citation.get("content_hash") == article["content_sha256"] == chunk.get("content_hash")
                and citation.get("body_version") == chunk.get("body_version")
                and citation.get("source_url") == article["canonical_url"] == chunk.get("source_url")
                and chunk["start"] <= start < end <= chunk["end"]
                and body[start:end] == citation.get("quote")):
            valid += 1
    claims = {claim["id"] for claim in report.get("claims", [])}
    annotations = report.get("support_annotations", [])
    judged = [a for a in annotations if a.get("claim_id") in claims
              and isinstance(a.get("supported"), bool) and a.get("reviewer")]
    # Reject repeated annotations rather than allowing them to inflate a score.
    if len({a["claim_id"] for a in judged}) != len(judged):
        raise ValueError("Duplicate support annotation")
    refused = report.get("refused")
    return {
        "citation_validity": valid / len(citations) if citations else None,
        "citation_count": len(citations),
        "unsupported_claim_rate": sum(not a["supported"] for a in judged) / len(judged) if judged else None,
        "annotated_claim_count": len(judged),
        "refusal_correctness": refused == (not item["answerable"]) if isinstance(refused, bool) else None,
    }


def evaluate(index: Any, *, directory: Path = FIXTURES, modes: tuple = MODES,
             split: str = "validation", k: int = 8, reports: dict | None = None) -> dict:
    if k < 1:
        raise ValueError("K must be positive")
    if split not in {"dev", "validation", "all"}:
        raise ValueError("Unknown split")
    manifest, snapshot, dataset = load_dataset(directory)
    articles = {a["id"]: a for a in snapshot["articles"]}
    items = [q for q in dataset["items"] if split == "all" or q["split"] == split]
    rows = []
    for mode in modes:
        if mode not in MODES:
            raise ValueError(f"Unknown retrieval mode: {mode}")
        for item in items:
            started = time.perf_counter()
            hits = index.search_articles(item["question"], mode=mode, limit=k, **item.get("filters", {}))
            elapsed = (time.perf_counter() - started) * 1000
            row = {"question_id": item["id"], "split": item["split"], "mode": mode,
                   "categories": item["categories"], "latency_ms": elapsed,
                   "retrieved_article_ids": [h["article_id"] for h in hits[:k]],
                   "retrieved_chunk_ids": [h["chunk_id"] for h in hits[:k]],
                   **retrieval_metrics(hits, item, articles, k),
                   **report_metrics((reports or {}).get(f"{mode}:{item['id']}"), hits, item, articles)}
            rows.append(row)
    aggregate = {}
    metric_names = ("recall_at_k", "precision_at_k", "mrr_at_k", "ndcg_at_k", "gold_evidence_coverage",
                    "no_answer_retrieval_empty", "citation_validity", "unsupported_claim_rate", "refusal_correctness")
    for mode in modes:
        chosen = [row for row in rows if row["mode"] == mode]
        aggregate[mode] = {}
        for name in metric_names:
            values = [float(row[name]) for row in chosen if row[name] is not None]
            aggregate[mode][name] = {"mean": statistics.mean(values) if values else None, "n": len(values)}
        times = sorted(row["latency_ms"] for row in chosen)
        aggregate[mode]["latency_ms"] = {"median": statistics.median(times) if times else None,
            "p95_nearest_rank": times[math.ceil(len(times) * .95) - 1] if times else None, "n": len(times)}
    return {
        "schema_version": 1, "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset_id": manifest["dataset_id"], "fixture_as_of": manifest["as_of"],
        "fixture_sha256": manifest["sha256"], "human_review_status": manifest["human_review_status"],
        "scope": "Actual archived corpus; draft labels pending human review." if manifest.get("corpus_kind")=="actual_local_archive_not_independently_verified" else "Synthetic engineering diagnostic; not real-world accuracy evidence.",
        "split": split, "k": k, "question_count": len(items),
        "embedding": getattr(getattr(index, "embedding", None), "label", None),
        "reranker": getattr(getattr(index, "reranker", None), "label", None),
        "generation_model_calls": 0, "external_sdk_run": False,
        "usage": {"input_tokens": None, "output_tokens": None, "cost": None},
        "notes": ["Latency is measured search wall time; build time is separate.",
                  "Recall/MRR/nDCG use binary relevance and collapse reprint/chunk duplicates by dedup_key.",
                  "K is the raw chunk budget, before duplicate collapse. Macro means exclude nulls; n is reported.",
                  "Citation existence does not establish semantic support.",
                  "No-answer empty retrieval is a retrieval proxy, not a generated refusal score.",
                  "Claims/refusals are null unless actual reports are supplied; support needs human annotations."],
        "aggregate": aggregate, "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, default=FIXTURES)
    parser.add_argument("--root", type=Path, help="Isolated evaluation index directory; default is temporary")
    parser.add_argument("--snapshot", type=Path, help="Must be byte-identical to the frozen fixture snapshot")
    parser.add_argument("--split", choices=("dev", "validation", "all"), default="validation")
    parser.add_argument("--modes", nargs="+", choices=MODES, default=list(MODES))
    parser.add_argument("--demo", action="store_true", help="Explicitly use nonsemantic hash embeddings and lexical reranking; no network")
    parser.add_argument("--k", type=int, default=8)
    parser.add_argument("--reports", type=Path, help="Optional actual reports keyed by mode:question_id")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not args.demo and any(mode != "keyword" for mode in args.modes) and os.environ.get("RESEARCH_LIVE") != "1":
        parser.error("Use --demo for explicit nonsemantic simulation, or configure providers and RESEARCH_LIVE=1")
    manifest, _, _ = load_dataset(args.fixtures)
    snapshot = args.snapshot or args.fixtures / "snapshot.json"
    if sha256(snapshot) != manifest["sha256"]["snapshot.json"]:
        parser.error("--snapshot must match the frozen snapshot hash")
    from .retrieval import ResearchIndex
    from .providers import HashDemoEmbedding, LexicalDemoReranker
    reports = read_json(args.reports) if args.reports else None

    def run(root: Path) -> dict:
        if args.demo:
            index = ResearchIndex(root, snapshot, embedding=HashDemoEmbedding(), reranker=LexicalDemoReranker())
        else:
            from .config import create_index
            index = create_index(root, snapshot, 'rerank' if 'rerank' in args.modes else 'hybrid' if any(m != 'keyword' for m in args.modes) else 'keyword')
        try:
            started = time.perf_counter()
            index.build()
            build_ms = (time.perf_counter() - started) * 1000
            from .config import QueryIndex
            measured = index if args.demo else QueryIndex(root, snapshot)
            result = evaluate(measured, directory=args.fixtures, modes=tuple(args.modes),
                              split=args.split, k=args.k, reports=reports)
            result["build_latency_ms"] = build_ms
            result["provider_usage"] = getattr(measured, "calls", None)
            return result
        finally:
            close = getattr(index, "close", None)
            if close:
                close()

    if args.root:
        result = run(args.root)
    else:
        with tempfile.TemporaryDirectory(prefix="research-eval-") as directory:
            result = run(Path(directory))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "questions": result["question_count"],
                      "human_review_status": result["human_review_status"]}))


if __name__ == "__main__":
    main()
