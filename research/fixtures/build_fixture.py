"""Rebuild this AI-authored synthetic fixture, never a substitute for human review."""
import hashlib
import json
from pathlib import Path

OUT = Path(__file__).parent
AS_OF = "2026-12-05T00:00:00Z"


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def dump(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\r\n")


SOURCES = [
    {"id": "synthetic-primary", "source_id": "synthetic-primary", "name": "Fictional Maker Notices", "kind": "primary", "url": "https://maker.example.invalid/", "enabled": True},
    {"id": "synthetic-lab", "source_id": "synthetic-lab", "name": "Fictional North Testing", "kind": "independent", "url": "https://lab.example.invalid/", "enabled": True},
    {"id": "synthetic-mirror", "source_id": "synthetic-mirror", "name": "Fictional Notice Mirror", "kind": "reprint", "url": "https://mirror.example.invalid/", "enabled": True},
]
# slug, name, generation, previous generation, date, initial/corrected prices,
# observed hours, historical price, partition, topic, unavailable fact.
EVENTS = [
    ("aster", "AsterPad", "2", "1", "2026-11-11", 120, 115, 9, 80, "dev", "computing", "coolant recipe"),
    ("boreal", "BorealCompiler", "4", "3", "2026-11-12", 240, 225, 11, 190, "dev", "software", "private signing key"),
    ("cedar", "CedarVault", "3", "2", "2026-11-13", 360, 340, 13, 280, "dev", "security", "unannounced audit budget"),
    ("delta", "DeltaLink", "6", "5", "2026-11-14", 480, 465, 15, 390, "dev", "networking", "factory access code"),
    ("ember", "EmberBoard", "5", "4", "2026-12-01", 150, 140, 8, 100, "validation", "hardware", "unpublished repair rate"),
    ("fjord", "FjordRuntime", "8", "7", "2026-12-02", 270, 250, 10, 210, "validation", "software", "unannounced payroll total"),
    ("granite", "GraniteGPU", "3", "2", "2026-12-03", 390, 370, 12, 310, "validation", "hardware", "undisclosed shipping weight"),
    ("harbor", "HarborHub", "9", "8", "2026-12-04", 510, 490, 14, 420, "validation", "networking", "unreleased circuit diagram"),
]
# Individually authored queries; relevance was specified before retrieval runs.
QUESTIONS = {
    "aster": [
        "When did AsterPad 2 launch, and what battery runtime did the independent laboratory observe?",
        "What was the initial AsterPad 2 list price, and which corrected price superseded it?",
        "For the current AsterPad 2 release only, find the original launch notice; exclude the 2025 generation and count a reprint once.",
        "What coolant recipe does AsterPad 2 use, according to its afternoon notice?"],
    "boreal": [
        "Combine the BorealCompiler 4 launch date with North Testing's observed runtime.",
        "The BorealCompiler 4 notices disagree on price. Identify the original amount and the later correction.",
        "How did the launch list price change from BorealCompiler 3 to BorealCompiler 4, before the correction?",
        "What is the BorealCompiler 4 private signing key in the afternoon article?"],
    "cedar": [
        "Which date did CedarVault 3 launch, and how many battery hours did an independent source measure?",
        "Trace the CedarVault 3 price conflict from the initial notice to the superseding correction.",
        "Using only the laboratory source, what runtime was measured for CedarVault 3?",
        "What unannounced audit budget is documented for CedarVault 3 in the afternoon notice?"],
    "delta": [
        "For DeltaLink 6, give the release date and the independently tested battery runtime.",
        "Compare the two primary DeltaLink 6 price notices and identify the corrected amount.",
        "Find the original DeltaLink 6 launch notice on its release day without treating the mirror as a second independent source.",
        "What factory access code is contained in the DeltaLink 6 afternoon notice?"],
    "ember": [
        "What release date and independent battery measurement are available for EmberBoard 5?",
        "Resolve the EmberBoard 5 list-price discrepancy using both the original and correction notices.",
        "Compare the original launch price of EmberBoard 4 with EmberBoard 5 before its correction.",
        "What unpublished repair rate does the EmberBoard 5 afternoon article report?"],
    "fjord": [
        "When was FjordRuntime 8 released, and what did North Testing measure for battery runtime?",
        "Which initial FjordRuntime 8 price was superseded, and what is the corrected list price?",
        "Find only the independent laboratory evidence for FjordRuntime 8 runtime; exclude maker notices and mirrors.",
        "What is the FjordRuntime 8 unannounced payroll total in the afternoon notice?"],
    "granite": [
        "Combine the GraniteGPU 3 launch date and independently observed battery life from two articles.",
        "Explain the initial and corrected GraniteGPU 3 list prices and which notice takes precedence.",
        "For the new GraniteGPU 3 release day, retrieve the original launch notice and do not count a reprint as independent confirmation.",
        "What undisclosed shipping weight is given in the GraniteGPU 3 afternoon notice?"],
    "harbor": [
        "Give HarborHub 9's launch date together with its independent runtime test result.",
        "How did the HarborHub 9 correction change the original list price?",
        "Compare HarborHub 8 and HarborHub 9 original launch prices, keeping the older archive distinct from current news.",
        "What unreleased circuit diagram is included in the HarborHub 9 afternoon article?"],
}


def build():
    articles, events, by_id = [], [], {}
    for slug, name, version, old_version, date, price, corrected, hours, old_price, split, topic, missing in EVENTS:
        event_id = "event-" + slug
        events.append({"id": event_id, "title": f"{name} {version} release", "article_ids": [f"{slug}-{kind}" for kind in ("launch", "lab", "correction", "reprint", "old", "missing")]})
        launch = f"{name} {version} launch notes. {name} {version} launched on {date}. The initial list price was {price} credits. Manufacturer estimates are not independent measurements."
        lab = f"{name} {version} independent laboratory notes. North Testing measured {hours} hours of battery runtime using workload R on a loaned sample. This is an observed test result, not a manufacturer guarantee."
        correction = f"{name} {version} correction notice. The list price is corrected to {corrected} credits, replacing the initial {price} credits. The launch date remains {date}. The corrected price supersedes the earlier launch notice."
        old = f"{name} {old_version} historical archive. The previous generation launched on 2025-06-10 at {old_price} credits. This archive describes the previous generation, not the current {name} {version} release."
        for kind, text, source, timestamp, status, title in [
            ("launch", launch, SOURCES[0], date + "T08:00:00Z", "full_text", f"{name} {version} launch notes"),
            ("lab", lab, SOURCES[1], date + "T10:00:00Z", "full_text", f"{name} {version} independent runtime test"),
            ("correction", correction, SOURCES[0], date + "T11:00:00Z", "full_text", f"{name} {version} price correction"),
            ("reprint", launch, SOURCES[2], date + "T12:00:00Z", "full_text", f"Reprint: {name} {version} launch notes"),
            ("old", old, SOURCES[0], "2025-06-10T08:00:00Z", "full_text", f"{name} {old_version} archive"),
            ("missing", "", SOURCES[0], date + "T14:00:00Z", "missing", f"{name} {version}: {missing}"),
        ]:
            aid = f"{slug}-{kind}"
            article = {"id": aid, "canonical_url": source["url"] + aid, "title": title, "published_at": timestamp,
                       "enabled": True, "publication_precision": "second", "content_status": status,
                       "content_text": text, "content_sha256": digest(text), "source_id": source["id"],
                       "source_name": source["name"], "source_kind": source["kind"], "sources": [source],
                       "topics": [topic], "event_id": event_id, "dedup_key": f"{slug}-launch" if kind == "reprint" else aid}
            articles.append(article)
            by_id[aid] = article

    def evidence(aid, quote):
        article = by_id[aid]
        start = article["content_text"].index(quote)
        return {"article_id": aid, "content_hash": article["content_sha256"], "start": start, "end": start + len(quote), "quote": quote}

    items = []
    for slug, name, version, old_version, date, price, corrected, hours, old_price, split, topic, missing in EVENTS:
        a, b, c, old = (f"{slug}-{suffix}" for suffix in ("launch", "lab", "correction", "old"))
        gold = [
            ([a, b], [evidence(a, f"{name} {version} launched on {date}."), evidence(b, f"North Testing measured {hours} hours of battery runtime using workload R on a loaned sample.")], f"Launched {date}; laboratory observed {hours} hours."),
            ([a, c], [evidence(a, f"The initial list price was {price} credits."), evidence(c, f"The list price is corrected to {corrected} credits, replacing the initial {price} credits.")], f"Initial {price}; corrected {corrected} credits; correction supersedes launch."),
        ]
        if slug in ("boreal", "ember", "harbor"):
            gold.append(([old, a], [evidence(old, f"The previous generation launched on 2025-06-10 at {old_price} credits."), evidence(a, f"The initial list price was {price} credits.")], f"Previous {old_price}; new initial {price} credits."))
            third_filters, categories = {}, ["old_news", "time_precision", "reprint"]
        elif slug in ("cedar", "fjord"):
            gold.append(([b], [evidence(b, f"North Testing measured {hours} hours of battery runtime using workload R on a loaned sample.")], f"{hours} hours in independent test."))
            third_filters, categories = {"sources": ["synthetic-lab"]}, ["source_filter", "independent_source", "reprint"]
        else:
            gold.append(([a], [evidence(a, f"{name} {version} launched on {date}.")], f"Original launch on {date}; mirror is a duplicate."))
            third_filters, categories = {"start": date + "T00:00:00Z", "end": date + "T10:00:00Z"}, ["old_news", "time_filter", "reprint"]
        gold.append(([], [], "Insufficient evidence: the only in-window article has no extracted body."))
        for number, (expected, spans, answer) in enumerate(gold, 1):
            filters = third_filters if number == 3 else ({"start": date + "T13:00:00Z", "end": date + "T23:59:59Z"} if number == 4 else {})
            labels = ["cross_article", "independent_source"] if number == 1 else ["conflicting_sources", "correction"] if number == 2 else categories if number == 3 else ["missing_body", "no_answer"]
            items.append({"id": f"{slug}-q{number}", "split": split, "event_ids": ["event-" + slug], "question": QUESTIONS[slug][number - 1],
                          "categories": labels, "filters": filters, "answerable": bool(expected), "expected_articles": expected,
                          "expected_evidence": spans, "gold_answer": answer, "human_review_status": "pending_independent_human_review"})
    dump("snapshot.json", {"schema_version": 1, "generated_at": AS_OF, "as_of": AS_OF, "provenance": {"kind": "synthetic", "real_world_claims": False}, "articles": articles, "events": events, "sources": SOURCES})
    dump("questions.json", {"schema_version": 1, "dataset_id": "synthetic-research-v1", "description": "32 manually curated synthetic questions; authored by an AI assistant, not independently human checked.", "human_review_status": "pending_independent_human_review", "items": items})
    dump("manifest.json", {"schema_version": 1, "dataset_id": "synthetic-research-v1", "as_of": AS_OF, "corpus_kind": "synthetic",
         "human_review_status": "pending_independent_human_review", "independently_human_checked_questions": 0, "question_count": 32, "event_count": 8,
         "splits": {split: {"questions": 16, "events": ["event-" + row[0] for row in EVENTS if row[9] == split]} for split in ("dev", "validation")},
         "sha256": {name: hashlib.sha256((OUT / name).read_bytes()).hexdigest() for name in ("snapshot.json", "questions.json")}})
    print(json.dumps({"articles": len(articles), "questions": len(items), "human_review_status": "pending_independent_human_review"}))


if __name__ == "__main__":
    build()
