import { execFile, spawn } from "node:child_process"
import { randomBytes, createHash } from "node:crypto"
import { mkdir, writeFile, rename } from "node:fs/promises"
import { join } from "node:path"
import process from "node:process"
import { promisify } from "node:util"
import { getContentStore } from "../database/content"
import { getOperations, type Operations } from "./operations"
import { validateCitation, numericTokens, quantities, explicitDates } from "../utils/editorial-policy"

type Row = Record<string, any>
const check = (v: unknown, message: string) => { if (!v) throw new Error(message) }
export function researchRequest(input: Row, now = new Date()) {
  check(input && typeof input.question === "string" && input.question.trim().length >= 3 && input.question.length <= 1000, "研究问题须为3–1000字")
  check(["keyword", "vector", "hybrid", "rerank"].includes(input.mode || "keyword"), "检索模式无效")
  check(["praisonai", "evidence_extract"].includes(input.execution || "praisonai"), "执行方式无效")
  const end = input.end || now.toISOString(), start = input.start || new Date(now.getTime() - 7 * 86400000).toISOString()
  for (const value of [start, end]) check(typeof value === "string" && /(?:Z|[+-]\d{2}:\d{2})$/.test(value) && Number.isFinite(Date.parse(value)), "日期需要时区")
  check(Date.parse(start) <= Date.parse(end) && Date.parse(end) <= now.getTime() + 300000 && Date.parse(end) - Date.parse(start) <= 366 * 86400000, "时间范围须在过去一年内")
  check(input.sources === undefined || (Array.isArray(input.sources) && input.sources.length <= 20 && input.sources.every((s: unknown) => typeof s === "string" && /^[\w.-]{1,64}$/.test(s))), "来源筛选无效")
  check(!input.topic || /^[a-z_]{1,30}$/.test(input.topic), "主题无效")
  return { question: input.question.trim(), start, end, mode: input.mode || "keyword", execution: input.execution || "praisonai", sources: input.sources || [], topic: input.topic || null }
}

// Reuse the editorial citation/numeric/unit/date rules at the Node trust boundary.
export function verifyResearchReport(report: Row, snapshot: Row) {
  check(report && Array.isArray(report.claims) && report.claims.length <= 20, "无效研究结论")
  for (const claim of report.claims) {
    check(typeof claim.text === "string" && claim.text.length <= 600 && Array.isArray(claim.citations) && claim.citations.length > 0 && claim.citations.length <= 4, "结论需要可定位引文")
    check(["fact", "source_view", "source_report", "vendor_claim", "inference", "conflicting", "unverified"].includes(claim.kind || claim.category || claim.verification), "结论类型无效")
    for (const c of claim.citations) {
      const a = snapshot.articles.find((a: Row) => a.id === c.article_id && a.enabled)
      check(a, "来源已停用或文章已不存在")
      validateCitation(c, { articles: [a] } as any)
      const bodyHash = createHash("sha256").update(a.content_text || "").digest("hex")
      check(c.content_hash === bodyHash && c.body_version === bodyHash, "正文版本已变化")
      check(c.source_url === a.canonical_url && c.published_at === (a.published_at ?? null) && c.modified_at === (a.modified_at ?? null) && c.event_at === (a.event_at ?? null), "来源时间或地址已更正")
      check((a.sources || []).some((s: Row) => s.source_id === c.source_id && s.kind === c.source_kind), "来源归属或类型已变化")
      const start = c.start_char ?? c.start, end = c.end_char ?? c.end
      check(Number.isInteger(start) && Number.isInteger(end) && start >= 0 && end > start && end <= Array.from(a.content_text || "").length && Array.from(a.content_text || "").slice(start, end).join("") === c.quote, "引文定位无效")
      check(typeof c.chunk_id === "string" && c.chunk_id.length > 0, "缺少片段标识")
    }
    const quoted = claim.citations.map((c: Row) => c.quote).join("\n")
    check(numericTokens(claim.text).every(n => numericTokens(quoted).includes(n)), "无证据的数字")
    check(quantities(claim.text).every(n => quantities(quoted).includes(n)), "无证据的单位")
    check(explicitDates(claim.text).every(n => explicitDates(quoted).includes(n)), "无证据的日期")
  }
  return report
}

export class ResearchService {
  constructor(private ops: Operations) {}
  get state() { return join(this.ops.root, "data", "research") }
  get snapshotPath() { return join(this.state, "live-snapshot.json") }
  get python() { return process.env.RESEARCH_PYTHON || join(this.ops.root, ".runtime", "research", "Scripts", "python.exe") }
  async snapshot() {
    const store = await getContentStore(), base = await store.processing.snapshot(), config = await this.ops.sourceConfig()
    const configuredSources = new Map(config.sources.map((s: Row) => [s.id, s]))
    const enabled = new Set(config.sources.filter((s: Row) => s.enabled !== false).map((s: Row) => s.id))
    const parent = new Map(base.articles.map(a => [a.id, a.id]))
    const find = (id: string): string => { const p = parent.get(id)!; if (p === id) return id; const r = find(p); parent.set(id, r); return r }
    for (const { relation: r } of base.relation_cache) if (r.kind === "duplicate" && r.decision === "accepted" && parent.has(r.left_id) && parent.has(r.right_id)) { const [a,b] = [find(r.left_id),find(r.right_id)].sort(); parent.set(b,a) }
    const articles = base.articles.map(a => {
      const sources = (a.sources as Row[]).filter(s => enabled.has(s.source_id)).map(s => ({ ...s, kind: (configuredSources.get(s.source_id) as Row | undefined)?.kind || s.kind, url: s.original_url }))
      const label = (base.label_cache[a.id] as Row | undefined)?.label
      return { ...a, enabled: sources.length > 0, sources, topics: label?.topics || [], event_id: base.events.find(e => e.article_ids.includes(a.id))?.id || null, dedup_key: find(a.id) }
    })
    const value = { schema_version: 1, articles, events: base.events, authority: { db_path: process.env.CONTENT_DB_PATH || join(this.ops.root, "data", "content.sqlite3"), sources_path: join(this.ops.root, "config", "sources.json") } }
    await mkdir(this.state, { recursive: true })
    const temporary = `${this.snapshotPath}.${randomBytes(5).toString("hex")}.partial`
    await writeFile(temporary, JSON.stringify(value), { mode: 0o600 }); await rename(temporary, this.snapshotPath)
    return value
  }
  async command(action: string, args: string[] = []) {
    try {
      const { stdout } = await promisify(execFile)(this.python, ["-m", "research.cli", action, "--state", this.state, "--snapshot", this.snapshotPath, ...args], { cwd: this.ops.root, timeout: 20000, maxBuffer: 2 * 1024 * 1024, windowsHide: true, env: { ...process.env, PYTHONUTF8: "1", PRAISONAI_TELEMETRY_DISABLED: "true", DO_NOT_TRACK: "1" } })
      const result = JSON.parse(stdout.trim())
      if (!result.ok) throw new Error("research_command_failed")
      return result.data
    } catch { throw new Error("研究模块暂不可用。请检查独立 Python 环境、research-setup.ps1 和本机任务记录。") }
  }
  start(id: string) {
    const child = spawn(this.python, ["-m", "research.cli", "run", "--state", this.state, "--snapshot", this.snapshotPath, "--id", id], { cwd: this.ops.root, windowsHide: true, stdio: "ignore", timeout: 180000, env: { ...process.env, PYTHONUTF8: "1", PRAISONAI_TELEMETRY_DISABLED: "true", DO_NOT_TRACK: "1" } })
    child.on("error", () => { /* SQLite queued lease remains queryable and retryable. */ })
    child.unref()
  }
  async handle(method: string, query: URLSearchParams, body?: Row) {
    const snapshot = await this.snapshot()
    if (method === "GET") {
      const id = query.get("id")
      if (!id) return { tasks: await this.command("list") }
      check(/^[a-f0-9]{32,64}$/.test(id), "研究任务ID无效")
      const task = await this.command("get", ["--id", id])
      if (task.report) { try { verifyResearchReport(task.report, snapshot); for (const claim of task.report.claims) for (const c of claim.citations) c.title = snapshot.articles.find(a => a.id === c.article_id)?.title; task.evidence_current = true } catch { task.evidence_current = false; task.evidence_warning = "证据内容或来源已变化；历史报告仅供审计，请重新研究。" } }
      return task
    }
    check(method === "POST" && body && JSON.stringify(body).length <= 10000, "无效研究操作")
    return this.ops.serial(async () => {
      if (body!.action === "review") {
        check(/^[a-f0-9]{32}$/.test(body!.id), "研究任务ID无效")
        const task = await this.command("get", ["--id", body!.id])
        check(task.state === "succeeded" && task.report, "只有完整报告可以人工审核")
        verifyResearchReport(task.report, snapshot)
        const value = body!.review
        check(value && ["supported", "rejected", "needs_changes"].includes(value.decision), "审核结论无效")
        check(typeof value.claim_id === "string" && /^claim-[1-8]$/.test(value.claim_id), "主张无效")
        check(typeof value.reviewer === "string" && value.reviewer.trim().length > 0 && value.reviewer.length <= 80, "请填写审核人")
        check(typeof value.note === "string" && value.note.trim().length > 0 && value.note.length <= 1000, "请填写审核依据")
        const reviewPath = join(this.state, `review-${randomBytes(12).toString("hex")}.json`)
        await writeFile(reviewPath, JSON.stringify({ claim_id: value.claim_id, decision: value.decision, reviewer: value.reviewer, note: value.note }), { mode: 0o600 })
        const result = await this.command("review", ["--id", body!.id, "--review", reviewPath])
        await this.ops.audit("research_claim_review", { id: task.id, claim_id: value.claim_id, decision: value.decision, reviewer: value.reviewer })
        return result
      }
      const tasks = await this.command("list")
      check(!tasks.some((task: Row) => task.state === "running"), "已有研究任务执行中，请稍后重试")
      if (body!.action === "retry") {
        check(/^[a-f0-9]{32,64}$/.test(body!.id), "研究任务ID无效")
        const task = await this.command("retry", ["--id", body!.id]); this.start(task.id); await this.ops.audit("research_retry", { id: task.id }); return task
      }
      check(body!.action === "create", "未知研究操作")
      const request = researchRequest(body!.request)
      const requestPath = join(this.state, `request-${randomBytes(12).toString("hex")}.json`)
      await writeFile(requestPath, JSON.stringify(request), { mode: 0o600 })
      const task = await this.command("create", ["--request", requestPath]); this.start(task.id)
      await this.ops.audit("research_create", { id: task.id, execution: request.execution, mode: request.mode })
      return task
    })
  }
}
export const getResearchService = () => new ResearchService(getOperations())
