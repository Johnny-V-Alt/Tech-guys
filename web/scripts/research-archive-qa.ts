// Isolated browser fixture, imported through Node's real content ingestion API.
import { mkdir, writeFile, access, readFile } from "node:fs/promises"
import { resolve, join } from "node:path"
import process from "node:process"
import { ContentStore } from "../server/database/content"
const root = resolve(process.argv[2] || ""), archive = process.argv[3]
if (!root.includes("research-qa") || !archive) throw new Error("Use a new research-qa directory and an explicit frozen archive snapshot")
const dbPath = join(root, "data", "content.sqlite3")
let exists = false; try { await access(dbPath); exists = true } catch {}
if (exists) throw new Error("Refusing to overwrite existing fixture database")
const snapshot = JSON.parse(await readFile(archive, "utf8"))
await mkdir(join(root, "data", "operations"), { recursive: true })
await mkdir(join(root, "config"), { recursive: true })
const sources = [...new Map(snapshot.articles.flatMap((a: any) => a.sources).map((s: any) => [s.source_id, s])).values()] as any[]
await writeFile(join(root, "config", "sources.json"), JSON.stringify({ interval_seconds: 1800, max_body_reads: 0, sources: sources.map(s => ({ id: s.source_id, name: s.name, kind: s.kind, adapter: "rss", url: `https://${s.source_id}.invalid/feed`, enabled: true, max_items: 20 })) }))
await writeFile(join(root, "data", "operations", "settings.json"), JSON.stringify({ auto_collect: false, retry_seconds: 300 }))
const stamp = new Date().toISOString()
const store = await new ContentStore(dbPath).init()
try {
  await store.importBatch({ schema_version: 1, batch_id: "actual-archive-browser-qa", collected_at: stamp,
    source_runs: sources.map(s => ({ source_id: s.source_id, name: s.name, kind: s.kind, url: `https://${s.source_id}.invalid/feed`, status: "success", attempted_at: stamp, fetched_at: stamp, last_success_at: stamp, error: null, items_count: snapshot.articles.filter((a: any) => a.sources.some((x: any) => x.source_id === s.source_id)).length, rejected_count: 0 })),
    articles: snapshot.articles.flatMap((a: any) => a.sources.map((s: any) => ({ source_id: s.source_id, source_item_id: a.id, canonical_url: a.canonical_url, original_url: s.original_url || a.canonical_url, discussion_url: null, title: a.title, author: null, kind: s.kind, published_at: a.published_at, publication_precision: a.publication_precision, published_raw: a.published_at, modified_at: a.modified_at || null, crawled_at: stamp, content_status: a.content_status, content_text: a.content_text, content_provider: "frozen_local_archive_qa", content_fetched_at: stamp, body_error: null, raw: { copied_from_local_archive: true } })))
  })
  console.log(JSON.stringify({ fixture: root, article_count: (await store.status()).articles, models_called: 0 }))
} finally { await store.close() }
