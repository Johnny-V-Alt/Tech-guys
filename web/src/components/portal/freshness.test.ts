import { createElement } from "react"
import { JSDOM } from "jsdom"
import { renderToStaticMarkup } from "react-dom/server"
import { afterEach, describe, expect, it, vi } from "vitest"
import { Freshness } from "./freshness"

describe("reader freshness communication", () => {
  afterEach(() => vi.useRealTimers())
  const render = (stamp: string | null, active = true) => renderToStaticMarkup(createElement(Freshness, {
    status: { data: { last_batch: stamp ? { imported_at: stamp } : null } },
    operations: { data: { scheduler_active: active, auto_collect: active, interval_seconds: 1800 } },
  }))
  it("warns about old data even when automatic collection is enabled", () => {
    vi.useFakeTimers(); vi.setSystemTime(new Date("2026-12-04T12:00:00+08:00"))
    const html = render("2026-11-28T14:43:00+08:00")
    expect(html).toContain("内容库较长时间未更新")
    expect(html).toContain("自动采集已开启")
    expect(new JSDOM(html).window.document.querySelector("time")?.getAttribute("datetime")).toBe("2026-11-28T14:43:00+08:00")
  })
  it("does not present recently imported data as news publication time", () => {
    vi.useFakeTimers(); vi.setSystemTime(new Date("2026-12-04T12:00:00+08:00"))
    const html = render("2026-12-04T11:50:00+08:00")
    expect(html).toContain("最近入库")
    expect(html).not.toContain("较长时间未更新")
    expect(html).not.toContain("新闻发布时间")
  })
  it("distinguishes inactive collection from stale content", () => {
    vi.useFakeTimers(); vi.setSystemTime(new Date("2026-12-04T12:00:00+08:00"))
    const html = render("2026-12-04T11:50:00+08:00", false)
    expect(html).toContain("自动采集未运行")
    expect(html).not.toContain("较长时间未更新")
  })
  it.each([null, "invalid-date", "2099-01-01T00:00:00Z"])("does not claim freshness for an unknown or future timestamp: %s", stamp => {
    expect(render(stamp)).toContain("尚无可确认的入库时间")
  })
  it("keeps a recoverable error separate from an empty library", () => {
    const html = renderToStaticMarkup(createElement(Freshness, { status: { isError: true }, operations: {} }))
    expect(html).toContain("暂时无法确认更新时间")
    expect(html).toContain("现有资讯仍可阅读")
    expect(html).toContain("重试")
    expect(html).not.toContain("尚无可确认的入库时间")
  })
})
