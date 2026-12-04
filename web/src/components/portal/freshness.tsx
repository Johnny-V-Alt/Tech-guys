import { date, type Row } from "./data"

export function Freshness({ status, operations }: { status: Row, operations: Row }) {
  const stamp = status.data?.last_batch?.imported_at
  const parsed = typeof stamp === "string" ? Date.parse(stamp) : NaN
  const age = Date.now() - parsed
  const valid = Number.isFinite(parsed) && age >= -5 * 60000
  const stale = valid && age > Math.max(3600000, (operations.data?.interval_seconds || 1800) * 1000 * 2)
  const active = operations.data?.scheduler_active && operations.data?.auto_collect
  if (status.isPending && !status.data) return <div className="feed-freshness" role="status">正在检查内容更新时间…</div>
  if (status.isError && !status.data) return <div className="feed-freshness freshness-warning" role="status"><span>暂时无法确认更新时间。现有资讯仍可阅读。</span><button onClick={() => status.refetch()}>重试</button></div>
  return <div className={`feed-freshness ${stale || !valid ? "freshness-warning" : ""}`} role="status">
    <div><strong>{valid ? <>最近入库 <time dateTime={stamp}>{date(stamp)}</time></> : "尚无可确认的入库时间"}</strong><span>{operations.isError ? "暂时无法确认采集状态" : operations.data ? active ? "自动采集已开启" : "自动采集未运行" : "正在确认采集状态"}</span></div>
    {stale && <details><summary>内容库较长时间未更新，查看说明</summary><p>列表可能不包含最新消息。{active ? "自动采集已开启，请留意后续入库结果。" : "可在运行管理中检查采集状态。"}</p><a href="/sources">查看来源状态 →</a></details>}
    {!valid && <p>当前无法判断内容是否及时更新；入库时间不代表新闻发布时间。</p>}
    {!valid && <a href="/sources">查看来源状态 →</a>}
  </div>
}
