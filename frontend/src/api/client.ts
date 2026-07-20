import type { Envelope } from "../types";

async function unwrap<T>(res: Response): Promise<T> {
  const envelope = (await res.json()) as Envelope<T>;
  if (!envelope.success || envelope.data === null) {
    throw new Error(envelope.error ?? `通信に失敗しました (HTTP ${res.status})`);
  }
  return envelope.data;
}

export async function apiGet<T>(path: string): Promise<T> {
  return unwrap<T>(await fetch(path));
}

export async function apiPost<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return unwrap<T>(res);
}
