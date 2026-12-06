// Explicit isolated demo data, never current news or real performance evidence.
import { mkdir, writeFile, access } from "node:fs/promises"
import { resolve, join } from "node:path"
import process from "node:process"
import { ContentStore } from "../server/database/content"
const target = process.argv[2]
if (!target || !resolve(target).includes("research-qa")) throw new Error("Supply an explicit directory containing research-qa; never use the production data directory")
const root = resolve(target), dbPath = join(root, "data", "content.sqlite3")
let exists = false; try { await access(dbPath); exists = true } catch {}
if (exists) throw new Error("Refusing to overwrite an existing fixture database")
await mkdir(join(root, "data", "operations"), { recursive: true }); await mkdir(join(root, "config"), { recursive: true })
const stamp = "2026-12-05T00:00:00Z"
const sources = [ { id: "demo-official", name: "演示官方发布（虚构）", kind: "official_release" }, { id: "demo-media", name: "演示媒体（虚构）", kind: "tech_media" } ]
await writeFile(join(root, "config", "sources.json"), JSON.stringify({ interval_seconds: 1800, max_body_reads: 0, sources: sources.map(s => ({ ...s, adapter: "rss", url: `https://${s.id}.invalid/feed`, max_items: 12, enabled: true })) }))
await writeFile(join(root, "data", "operations", "settings.json"), JSON.stringify({ auto_collect: false, retry_seconds: 300 }))
const store = await new ContentStore(dbPath).init()
try { await store.importBatch({ schema_version: 1, batch_id: "research-qa-demo-v1", collected_at: stamp,
  source_runs: sources.map((s, sourceIndex) => ({ source_id: s.id, name: s.name, kind: s.kind, url: `https://${s.id}.invalid/`, status: "success", attempted_at: stamp, fetched_at: stamp, last_success_at: stamp, error: null, items_count: sourceIndex === 0 ? 2 : 1, rejected_count: 0 })),
  articles: [
    { source: 0, title: "虚构模型 Orion v2 新增 Agent 工具调用", body: "这是隔离演示资料。虚构开源模型 Orion v2 在2026年12月01日新增 Agent 工具调用，官方演示支持两个串行工具。发布者未公布独立测试数据。", date: "2026-12-01T08:00:00Z" },
    { source: 1, title: "媒体转述 Orion v2 工具调用进展", body: "这是隔离演示资料。媒体转述虚构模型 Orion v2 工具调用已经稳定，但报道没有给出稳定性的实验方法。此结论未获独立证据支持。", date: "2026-12-02T08:00:00Z" },
    { source: 0, title: "虚构旧模型 Agent 工具调用发布", body: "这是隔离演示旧闻。虚构模型旧版本在2025年01月01日公布工具调用，不属于过去七天的进展。", date: "2025-01-01T08:00:00Z" },
  ].map((a, i) => ({ source_id: sources[a.source].id, source_item_id: String(i), canonical_url: `https://demo-${a.source}.invalid/research/${i}`, original_url: `https://demo-${a.source}.invalid/research/${i}`, discussion_url: null, title: a.title, author: null, kind: sources[a.source].kind, published_at: a.date, publication_precision: "second" as const, published_raw: a.date, modified_at: null, crawled_at: stamp, content_status: "full_text" as const, content_text: a.body, content_provider: "synthetic_fixture", content_fetched_at: stamp, body_error: null, raw: { synthetic: true } })) })
  console.log(JSON.stringify({ fixture: root, synthetic: true, articles: (await store.status()).articles }))
} finally { await store.close() }
