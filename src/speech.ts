import type { components } from "./schema";
type Types = components["schemas"];
export type Speech = Types["Speech"];
export type Provider = Types["ProviderInfo"];
export type Language = Types["Language"];
export type Voice = Types["Voice"];
export type Status = Types["Status"];

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch("/api/v1/" + path, {
    signal: AbortSignal.timeout(path.endsWith("/exports") ? 600000 : 18000),
    ...init,
  });
  if (!res.headers.get("content-type")?.includes("application/json"))
    throw Error("Restart EchoSpeak to load the speech service.");
  const value = await res.json();
  if (!res.ok)
    throw Error(value.error?.message ?? "Request failed. Please retry.");
  return value;
}
export const list = <T>(path: string) =>
  request<{ items: T[] }>(path).then((data) => data.items);
export async function write<T>(path: string, input: unknown, method = "POST") {
  const { csrfToken } = await request<{ csrfToken: string }>("session");
  return request<T>(path, {
    method,
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": csrfToken,
      "Idempotency-Key": crypto.randomUUID(),
    },
    body: JSON.stringify(input),
  });
}
export const generate = (input: Speech) => write<Status>("generations", input);
export const job = (id: string) => request<Status>("jobs/" + id);
