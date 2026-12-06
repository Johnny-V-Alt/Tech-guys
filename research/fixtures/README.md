# Frozen synthetic retrieval fixture v1

This fixture contains **48 invented articles and 32 AI-authored, manually curated
questions** about eight fictional events. **Zero questions have been independently
human checked.** `human_review_status` is `pending_independent_human_review`.
It does not satisfy a requirement for 30–50 human-checked real-news questions and
cannot establish real-world answer accuracy or that a semantic model is useful.

The fixed as-of time is `2026-12-05T00:00:00Z`. No URLs are fetched: source URLs
use the reserved `.invalid` domain. Prices, dates, products and measurements are
fictional. There are no borrowed news excerpts or real private keys.

| Partition | Questions | Events | Use |
| --- | ---: | ---: | --- |
| dev | 16 | Aster, Boreal, Cedar, Delta | Tune engineering behavior |
| validation | 16 | Ember, Fjord, Granite, Harbor | Evaluate after tuning |

Partitions share no event, identical nonempty body, or reprint group. They are
public in this repository, so this is an event-separated holdout, not a hidden
test set. Both partitions intentionally share a simple document template; domain
and template generalization are untested. There is no model training split.

`questions.json` labels the expected articles and exact quote spans independently
of retrieval output. Each event includes a launch, an independent laboratory
report, a conflicting later correction, an exact reprint, an older generation,
and a missing-body notice. The questions cover cross-article synthesis, source
filters, original publication dates, corrections, reprints, old news and missing
evidence. Each question's gold answer is an annotation, never a generated result.

`manifest.json` fixes SHA-256 hashes of the snapshot and questions. The loader
rejects changed bytes, invalid evidence spans, hash mismatches and split leakage.
`build_fixture.py` regenerates those exact bytes; it is a development tool and
must not be used to relabel a failed benchmark silently. A changed corpus needs a
new dataset identifier and a fresh review record.

```powershell
# From the repository root. No API key is used.
& .\.runtime\research\Scripts\python.exe -m unittest research.test_eval -q
& .\.runtime\research\Scripts\python.exe -m research.eval --demo --split validation --output data\research-eval\synthetic-validation.json
```

The benchmark runs the actual index's four retrieval modes. `--demo` explicitly
selects nonsemantic token-hash vectors and a lexical reranker. It does not run
PraisonAI or an external embedding/reranking model. Keyword-only runs may omit
`--demo` with `--modes keyword`. Results include measured search and build time;
token counts and cost stay null.

Recall/precision/MRR/nDCG use binary article relevance. Only the first K raw
chunks enter scoring; repeated chunks and reprints collapse by `dedup_key`.
Independent reports remain separate gold articles. Exact gold quote coverage is
reported separately: retrieving a reprint can satisfy article-group relevance
without satisfying the original article's provenance span.

No-answer retrieval emptiness is a diagnostic proxy. A missing-body title can
still be retrieved; that does not provide the absent fact. Generated refusal
correctness, citation validity and unsupported claims stay null without actual
answer reports. A valid quote is not proof that an entire claim follows from it.

Optional `--reports answers.json` accepts a JSON object keyed by
`"hybrid:ember-q1"`, with `claims`, `refused` and optional
`support_annotations`. Citations require `article_id`, `chunk_id`, `content_hash`,
`body_version`, `source_url`, `quote`, and `start_char`/`end_char` (or `start`/`end`)
as Python Unicode character offsets into the frozen article body. Each support
annotation needs an existing `claim_id`, a boolean `supported`, and an identified
human `reviewer`. The runner does not invent support labels, infer human review,
or use a model checker as a human ground truth. Annotation coverage is reported
as `annotated_claim_count`; unannotated claims are not scored.

Before reporting real-world quality, a human reviewer must curate and check
30–50 representative real questions, verify stored source snapshots and quotation
rights, adjudicate all relevance/answerability/support labels, confirm event-level
separation, and record reviewer/date/disagreements in a new frozen manifest.
Run tuned settings on validation only after the dev choices are fixed. Keep the
synthetic diagnostic and the human-reviewed real benchmark as separate datasets.
