import { describe, it, expect } from "vitest"
import { createHash } from "node:crypto"
import { researchRequest, verifyResearchReport } from "./research"
const now = new Date("2026-12-05T00:00:00Z")
const text = "模型 v2 在2026年12月01日提供32 GB配置。😀 支持工具调用。"
const article = { id: "a".repeat(64), enabled: true, content_status: "full_text", content_text: text }
function report() { return { claims: [{ text: "提供32 GB配置。", kind: "vendor_claim", citations: [{ article_id: article.id, quote: "提供32 GB配置。", chunk_id: "chunk-1", content_hash: createHash("sha256").update(text).digest("hex"), start_char: 0, end_char: Array.from(text).length }] }] } }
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
  it("uses Unicode scalar offsets for citations after emoji", () => {
    const value = report(); value.claims[0].text = "支持工具调用。"
    Object.assign(value.claims[0].citations[0], { quote: "支持工具调用。", start_char: Array.from(text.split("支持")[0]).length, end_char: Array.from(text).length })
    expect(verifyResearchReport(value, { articles: [article] })).toBe(value)
  })
})
