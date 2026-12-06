import { useEffect, useState, type FormEvent } from "react"
import { request, topics, date, useData, type Row } from "./data"
import "./research.css"

const labels: Row = { queued: "等待研究", running: "研究中", succeeded: "已完成", failed: "失败", interrupted: "已中断", needs_configuration: "等待模型配置" }
export function Research() {
  const [authenticated, setAuthenticated] = useState(false), [key, setKey] = useState("")
  const [error, setError] = useState(""), [tasks, setTasks] = useState<Row[]>([]), [task, setTask] = useState<Row | null>(null)
  const [busy, setBusy] = useState(false), [question, setQuestion] = useState("过去七天，开源模型在 Agent 工具调用方面有哪些进展？哪些结论有官方材料支持，哪些只是媒体转述？")
  const [days, setDays] = useState("7"), [topic, setTopic] = useState(""), [mode, setMode] = useState("keyword"), [execution, setExecution] = useState("praisonai")
  const sourceData = useData<Row[]>("/api/content/sources"), [source, setSource] = useState("")
  const [selected, setSelected] = useState(new URLSearchParams(window.location.search).get("task") || "")
  useEffect(() => { request("/api/admin/session").then(s => setAuthenticated(s.authenticated)).catch(e => setError(e.message)) }, [])
  useEffect(() => {
    if (!authenticated) return
    let live = true
    const load = async () => { try {
      const history = await request("/api/admin/research")
      if (live) setTasks(Array.isArray(history.tasks) ? history.tasks : history.tasks?.tasks || [])
      if (selected) { const result = await request(`/api/admin/research?id=${selected}`); if (live) setTask(result) }
    } catch (e: any) { if (live) setError(e.message) } }
    void load(); const timer = setInterval(load, 3000)
    return () => { live = false; clearInterval(timer) }
  }, [authenticated, selected])
  async function post(body: Row) {
    setBusy(true); setError("")
    try {
      const result = await request("/api/admin/research", { method: "POST", headers: { "content-type": "application/json", "x-tech-action": "1" }, body: JSON.stringify(body) })
      setTask(result); setSelected(result.id); window.history.replaceState(null, "", `/research?task=${result.id}`)
    } catch (e: any) { setError(e.message) } finally { setBusy(false) }
  }
  async function submit(e: FormEvent) {
    e.preventDefault(); const end = new Date(), start = new Date(end.getTime() - Number(days) * 86400000)
    await post({ action: "create", request: { question, start: start.toISOString(), end: end.toISOString(), topic, mode, execution, sources: source ? [source] : [] } })
  }
  const report = task?.report, claims: Row[] = report?.claims || []
  const citations: Row[] = claims.flatMap(c => c.citations || [])
  return <div className="research-page">
    <div className="page-head"><h1>科技情报研究</h1><p>围绕已有资料检索、阅读与比较，每项结论回到具体证据。</p></div>
    {error && <div role="alert" className="notice">{error}</div>}
    {!authenticated ? <section className="panel"><h2>本机研究工作区</h2><p>研究任务、历史与模型调用使用现有管理权限。管理码保存在本机，勿填写模型密钥。</p><form className="inline-form" onSubmit={async e => { e.preventDefault(); setError(""); try { await request("/api/admin/session", { method: "POST", headers: { "content-type": "application/json", "x-tech-action": "1" }, body: JSON.stringify({ key }) }); setKey(""); setAuthenticated(true) } catch (e: any) { setError(e.message) } }}><label>本机管理码<input type="password" value={key} onChange={e => setKey(e.target.value)} autoComplete="off" required /></label><button className="button primary">解锁研究工作区</button></form><a href="/admin" className="text-link">打开运行与管理</a></section> : <>
      <section className="panel"><form onSubmit={submit}><label htmlFor="research-question">研究问题</label><textarea id="research-question" required minLength={3} maxLength={1000} value={question} onChange={e => setQuestion(e.target.value)} rows={3} />
        <div className="inline-form"><label>原始发布时间<select value={days} onChange={e => setDays(e.target.value)}><option value="7">过去七天</option><option value="1">过去一天</option><option value="30">过去30天</option></select></label><label>领域<select value={topic} onChange={e => setTopic(e.target.value)}><option value="">所有领域</option>{Object.entries(topics).map(([id,name]) => <option key={id} value={id}>{name}</option>)}</select></label><label>信息来源<select value={source} onChange={e => setSource(e.target.value)}><option value="">所有来源</option>{sourceData.data?.map(s => <option key={s.source_id} value={s.source_id}>{s.name}</option>)}</select></label><label>检索策略<select value={mode} onChange={e => setMode(e.target.value)}><option value="keyword">关键词</option><option value="vector">向量（需要配置）</option><option value="hybrid">混合（需要配置）</option><option value="rerank">混合与重排（需要配置）</option></select></label><label>执行方式<select value={execution} onChange={e => setExecution(e.target.value)}><option value="praisonai">PraisonAI 多 Agent</option><option value="evidence_extract">确定性证据摘录（非模型 Agent）</option></select></label><button className="button primary" disabled={busy}>{busy ? "正在提交…" : "开始研究"}</button></div></form><p className="small-note">不联网扩展搜索；外部内容仅作为证据。缺少模型配置会保留实际失败状态，不生成模拟成功报告。</p></section>
      <div className="research-grid"><aside className="panel"><h2>研究历史</h2>{!tasks.length && <p>尚无研究记录。</p>}<div className="research-history">{tasks.map(t => <button key={t.id} type="button" onClick={() => { setSelected(t.id); window.history.replaceState(null, "", `/research?task=${t.id}`) }} aria-pressed={selected === t.id}><strong>{t.question || t.request?.question || t.id}</strong><span>{labels[t.state] || t.state} · {date(t.created_at)}</span></button>)}</div></aside>
      <section className="panel" aria-label="研究记录">{!task ? <p>选择历史任务，或发起一次研究。</p> : <><div className="section-heading"><h2>{labels[task.state] || task.state}</h2>{["failed", "interrupted", "needs_configuration", "queued"].includes(task.state) && <button className="button" disabled={busy} onClick={() => post({ action: "retry", id: task.id })}>恢复或重试</button>}</div><p>{task.question || task.request?.question}</p><p className="small-note">执行方式：{task.request?.execution === "evidence_extract" ? "确定性证据摘录（非模型 Agent）" : "PraisonAI 三 Agent 研究"}</p><div className="research-stages" aria-label="实际 Agent 阶段">{[["retrieval","资料检索"],["verification","证据核查"],["writing","报告撰写"]].map(([id,label]) => { const started=(task.events || []).filter((e: Row) => e.type === "agent_started" && e.data?.agent === id).length, completed=(task.events || []).filter((e: Row) => e.type === "agent_completed" && e.data?.agent === id).length; return <span key={id} className="research-stage" data-agent={id} data-state={completed && completed === started ? "done" : started ? "active" : "pending"}>{label} · {started ? completed === started ? "已交接" : "执行中" : "未执行"}</span> })}</div>{(task.error || task.failure_reason) && <p role="alert">{typeof task.error === "object" ? task.error.code : task.error || task.failure_reason}</p>}
        <details open={!report}><summary>实际工具与阶段事件</summary><ol className="research-trace">{(task.events || []).map((event: Row, i: number) => <li key={event.sequence || i}><strong>{event.tool || event.type || event.stage}</strong><span>{event.type} · {event.level || "info"}</span><pre>{JSON.stringify(event.data || event.detail || {}, null, 2)}</pre></li>)}</ol></details>
        {task.evidence_current === false && <p role="alert" className="notice">{task.evidence_warning}</p>}
        {report && <><h3>{report.title}</h3>{report.limitations?.length > 0 && <ul className="small-note">{report.limitations.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>}<p className="small-note">{report.mode || report.execution || task.request?.execution} · 研究记录不自动发布或进入精选</p>{report.answer && <p>{report.answer}</p>}{report.refusal && <p className="notice">{typeof report.refusal === "string" ? report.refusal : "资料不足，仅回答有依据的部分。"}</p>}{claims.map((claim, i) => <article className="research-claim" key={i}><span className="badge">{({ source_report: "来源报道", vendor_claim: "厂商主张", inference: "推论", conflicting: "存在冲突", unverified: "未确认" } as Row)[claim.kind || claim.category || claim.verification] || "未确认"}</span><p>{claim.text}</p>{(claim.citations || []).map((c: Row, j: number) => <a key={j} className="text-link" href={`#evidence-${citations.indexOf(c)}`}>证据 [{citations.indexOf(c) + 1}] </a>)}</article>)}
        <h3>证据与定位</h3>{citations.map((c, i) => <article key={i} id={`evidence-${i}`} className="research-evidence" tabIndex={-1}><strong>[{i + 1}] {c.title || "来源文章"}</strong><blockquote>{c.quote}</blockquote><p className="small-note">来源类型：{({ official_release: "发布者官方材料", tech_media: "媒体报道", research: "研究材料", developer_blog: "开发者博客" } as Row)[c.source_kind] || "待确认"} · 原始发布 {date(c.published_at)}</p><details><summary>片段与版本定位</summary><code>chunk: {c.chunk_id} · body: {c.body_version} · chars: {c.start_char ?? c.start}–{c.end_char ?? c.end}</code></details><a className="text-link" href={`/articles/${c.article_id}#:~:text=${encodeURIComponent(c.quote)}`}>打开文章并定位引文 ↗</a> <a className="text-link" href={`/admin?article=${c.article_id}`}>进入现有人工复核流程 →</a></article>)}
        <details><summary>预算与模型用量</summary><pre>{JSON.stringify(task.usage || report.usage || task.metrics || report.metrics || { actual_usage: null, note: "未返回供应商 token 数据，不推测真实计费" }, null, 2)}</pre></details></>}
      </>}</section></div>
    </>}
  </div>
}
