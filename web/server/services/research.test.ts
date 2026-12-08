import { describe, it, expect } from "vitest"
import { createHash } from "node:crypto"
import { researchRequest, verifyResearchReport } from "./research"
const now = new Date("2026-12-05T00:00:00Z")
const text = "模型 v2 在2026年12月01日提供32 GB配置。😀 支持工具调用。"
const article = { id: "a".repeat(64), enabled: true, content_status: "full_text", content_text: text, canonical_url: "https://example.org/article", sources: [{ source_id: "source", kind: "tech_media" }] }
function report() { return { claims: [{ text: "提供32 GB配置。", kind: "vendor_claim", citations: [{ article_id: article.id, quote: "提供32 GB配置。", chunk_id: "chunk-1", source_url: article.canonical_url, source_id: "source", source_kind: "tech_media", published_at: null, modified_at: null, event_at: null, body_version: createHash("sha256").update(text).digest("hex"), content_hash: createHash("sha256").update(text).digest("hex"), start_char: Array.from(text.split("提供")[0]).length, end_char: Array.from(text.split("提供")[0]).length + Array.from("提供32 GB配置。").length }] }] } }
describe("research request and evidence trust boundary", () => {
  it("sets an original publication window of exactly seven days", () => {
    expect(researchRequest({ question: "工具调用有哪些变化" }, now)).toMatchObject({ start: "2026-11-28T00:00:00.000Z", end: "2026-12-05T00:00:00.000Z", execution: "praisonai", mode: "keyword" })
  })
  it("rejects future, reversed, timezone-free and oversized requests", () => {
    for (const value of [{ start: "2026-12-06T00:00:00Z" }, { end: "2026-12-06T00:00:00Z" }, { start: "2026-12-01" }, { sources: ["../../secret"] }, { execution: "shell" }, { question: "x".repeat(1001) }]) expect(() => researchRequest({ question: "研究工具调用", ...value }, now)).toThrow()
  })
  it("accepts a precisely located short source quote", () => {
    expect(verifyResearchReport(report(), { articles: [article] }).claims).toHaveLength(1)
  })
  it("rejects disabled, removed and revised evidence even if quote survives", () => {
    for (const articles of [[], [{ ...article, enabled: false }], [{ ...article, content_text: text + "更新" }]]) expect(() => verifyResearchReport(report(), { articles })).toThrow()
  })
  it("rejects fabricated numbers, units, dates and offsets", () => {
    for (const claim of ["提供64 GB配置。", "提供32 TB配置。", "2026年12月05日提供32 GB配置。"] ) {
      const value = report(); value.claims[0].text = claim; expect(() => verifyResearchReport(value, { articles: [article] })).toThrow()
    }
    const value = report(); value.claims[0].citations[0].end_char = 2
    expect(() => verifyResearchReport(value, { articles: [article] })).toThrow()
  })
  it("invalidates corrected publication metadata and source classification", () => {
    for (const change of [{ published_at: "2020-01-01" }, { modified_at: "2026-12-01" }, { event_at: "2026-11-30" }, { canonical_url: "https://example.org/new" }, { sources: [{ source_id: "source", kind: "official_release" }] }]) expect(() => verifyResearchReport(report(), { articles: [{ ...article, ...change }] })).toThrow()
  })
  it("rejects broad quote ranges and a mismatched body version", () => {
    const broad = report(); broad.claims[0].citations[0].start_char = 0
    expect(() => verifyResearchReport(broad, { articles: [article] })).toThrow()
    const old = report(); old.claims[0].citations[0].body_version = "old"
    expect(() => verifyResearchReport(old, { articles: [article] })).toThrow()
  })
  it("uses Unicode scalar offsets for citations after emoji", () => {
    const value = report(); value.claims[0].text = "支持工具调用。"
    Object.assign(value.claims[0].citations[0], { quote: "支持工具调用。", start_char: Array.from(text.split("支持")[0]).length, end_char: Array.from(text).length })
    expect(verifyResearchReport(value, { articles: [article] })).toBe(value)
  })
})
