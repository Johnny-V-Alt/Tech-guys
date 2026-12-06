// Liveness must not depend on collection jobs, SQLite, provider APIs or models.
export default defineEventHandler((event) => {
  setHeader(event, "Cache-Control", "no-store")
  return { service: "tech-guys", status: "ok" }
})
