"""Tests of benchmark integrity and scoring, independent of provider quality."""
import copy
import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from research.eval import FIXTURES, evaluate, load_dataset, report_metrics, retrieval_metrics


class EvalTests(unittest.TestCase):
    def setUp(self):
        self.manifest, self.snapshot, self.questions = load_dataset()
        self.articles = {article["id"]: article for article in self.snapshot["articles"]}
        self.item = self.questions["items"][0]

    def hit(self, aid):
        article = self.articles[aid]
        return {"article_id": aid, "chunk_id": aid + ":0", "content_hash": article["content_sha256"],
                "body_version": article["content_sha256"], "source_url": article["canonical_url"],
                "start": 0, "end": len(article["content_text"]), "text": article["content_text"], "score": 1}

    def test_frozen_dataset_has_32_questions_and_disjoint_events(self):
        self.assertEqual(len(self.questions["items"]), 32)
        partitions = {split: {event for q in self.questions["items"] if q["split"] == split for event in q["event_ids"]}
                      for split in ("dev", "validation")}
        self.assertFalse(partitions["dev"] & partitions["validation"])
        self.assertEqual(len(partitions["dev"]), 4)
        self.assertEqual(len(partitions["validation"]), 4)
        self.assertEqual(self.manifest["independently_human_checked_questions"], 0)
        categories = {category for q in self.questions["items"] for category in q["categories"]}
        self.assertTrue({"cross_article", "old_news", "conflicting_sources", "reprint", "missing_body", "no_answer"} <= categories)

    def test_fixture_rebuild_is_byte_reproducible(self):
        spec = importlib.util.spec_from_file_location("fixture_builder", FIXTURES / "build_fixture.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as directory:
            module.OUT = Path(directory)
            module.build()
            for name in ("snapshot.json", "questions.json", "manifest.json"):
                self.assertEqual((FIXTURES / name).read_bytes(), (module.OUT / name).read_bytes())

    def copy_fixture(self, directory):
        root = Path(directory)
        for name in ("snapshot.json", "questions.json", "manifest.json"):
            (root / name).write_bytes((FIXTURES / name).read_bytes())
        return root

    def test_modified_bytes_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = self.copy_fixture(directory)
            with (root / "snapshot.json").open("a", encoding="utf-8") as target:
                target.write(" ")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                load_dataset(root)

    def test_event_leakage_is_rejected_even_after_manifest_rehash(self):
        with tempfile.TemporaryDirectory() as directory:
            root = self.copy_fixture(directory)
            changed = copy.deepcopy(self.questions)
            validation_negative = next(q for q in changed["items"] if q["split"] == "validation" and not q["answerable"])
            validation_negative["event_ids"] = self.item["event_ids"]
            (root / "questions.json").write_text(json.dumps(changed), encoding="utf-8")
            manifest = copy.deepcopy(self.manifest)
            manifest["sha256"]["questions.json"] = hashlib.sha256((root / "questions.json").read_bytes()).hexdigest()
            (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Event leakage"):
                load_dataset(root)

    def test_reprints_and_repeated_chunks_cannot_inflate_recall(self):
        hits = [self.hit("aster-launch"), self.hit("aster-reprint"), self.hit("aster-launch")]
        result = retrieval_metrics(hits, self.item, self.articles, 8)
        self.assertEqual(result["recall_at_k"], .5)
        self.assertEqual(result["retrieved_unique_groups"], 1)
        complete = retrieval_metrics(hits + [self.hit("aster-lab")], self.item, self.articles, 8)
        self.assertEqual(complete["recall_at_k"], 1)
        self.assertEqual(complete["ndcg_at_k"], 1)

    def test_k_is_raw_chunk_budget_and_independent_article_is_separate(self):
        hits = [self.hit("aster-launch"), self.hit("aster-reprint"), self.hit("aster-lab")]
        result = retrieval_metrics(hits, self.item, self.articles, 2)
        self.assertEqual(result["recall_at_k"], .5)
        result = retrieval_metrics(hits, self.item, self.articles, 3)
        self.assertEqual(result["relevant_groups"], 2)
        self.assertEqual(result["gold_evidence_coverage"], 1)

    def test_missing_results_are_zero_recall_and_do_not_invent_answer_scores(self):
        result = retrieval_metrics([], self.item, self.articles, 8)
        self.assertEqual(result["recall_at_k"], 0)
        self.assertEqual(result["mrr_at_k"], 0)
        self.assertIsNone(report_metrics(None, [], self.item, self.articles)["unsupported_claim_rate"])
        negative = next(q for q in self.questions["items"] if not q["answerable"])
        result = retrieval_metrics([], negative, self.articles, 8)
        self.assertTrue(result["no_answer_retrieval_empty"])
        self.assertIsNone(report_metrics(None, [], negative, self.articles)["refusal_correctness"])

    def test_citation_validity_checks_exact_span_version_hash_and_url(self):
        hit = self.hit("aster-launch")
        ev = self.item["expected_evidence"][0]
        citation = {**ev, "chunk_id": hit["chunk_id"], "body_version": hit["body_version"], "source_url": hit["source_url"]}
        report = {"claims": [{"id": "claim-1", "text": "A claimed launch date.", "citations": [citation]}], "refused": False}
        result = report_metrics(report, [hit], self.item, self.articles)
        self.assertEqual(result["citation_validity"], 1)
        self.assertIsNone(result["unsupported_claim_rate"])
        for field, bad_value in (("start", ev["start"] + 1), ("content_hash", "wrong"), ("body_version", "old"), ("source_url", "https://wrong.invalid")):
            changed = copy.deepcopy(report)
            changed["claims"][0]["citations"][0][field] = bad_value
            self.assertEqual(report_metrics(changed, [hit], self.item, self.articles)["citation_validity"], 0)

    def test_unsupported_claim_score_requires_identified_human_annotations(self):
        report = {"claims": [{"id": "one", "citations": []}, {"id": "two", "citations": []}],
                  "support_annotations": [{"claim_id": "one", "supported": True, "reviewer": "reviewer-example"},
                                          {"claim_id": "two", "supported": False, "reviewer": "reviewer-example"}]}
        self.assertEqual(report_metrics(report, [], self.item, self.articles)["unsupported_claim_rate"], .5)
        report["support_annotations"].append(report["support_annotations"][0])
        with self.assertRaisesRegex(ValueError, "Duplicate support"):
            report_metrics(report, [], self.item, self.articles)

    def test_runner_dispatches_every_mode_and_keeps_null_usage(self):
        # A dispatch test double, not a benchmark result or provider-quality test.
        class RecordingIndex:
            def __init__(self):
                self.calls = []

            def search_articles(self, query, **kwargs):
                self.calls.append((query, kwargs))
                return []

        index = RecordingIndex()
        result = evaluate(index, split="validation")
        self.assertEqual(len(index.calls), 16 * 4)
        self.assertEqual({call[1]["mode"] for call in index.calls}, {"keyword", "vector", "hybrid", "rerank"})
        self.assertEqual(result["question_count"], 16)
        self.assertEqual(result["usage"], {"input_tokens": None, "output_tokens": None, "cost": None})
        self.assertFalse(result["external_sdk_run"])
        self.assertTrue(all(row["latency_ms"] >= 0 for row in result["rows"]))
        self.assertIsNone(result["aggregate"]["hybrid"]["citation_validity"]["mean"])


if __name__ == "__main__":
    unittest.main()
