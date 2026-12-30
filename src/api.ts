import type { components } from "./schema";
type Health = components["schemas"]["Health"];
export async function health(): Promise<Health> {
  const r = await fetch("/api/v1/health", {
    signal: AbortSignal.timeout(5000),
  });
  const data = await r.json();
  if (!r.ok) throw new Error(data.error?.message ?? "Service unavailable");
  if (data.state !== "ready" || data.storageReady !== true)
    throw new Error("Storage unavailable");
  return data;
}
