"use client";
import { useCallback, useEffect, useState } from "react";

export async function api<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  if (typeof init.body === "string") init.headers = { "Content-Type": "application/json" };
  const response = await fetch(`/api${path}`, init);
  if (response.status === 401 && path !== "/login") window.location.assign("/login");
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body?.detail;
    throw new Error(typeof detail === "string" ? detail : `Erro ${response.status}. Tente de novo.`);
  }
  return body as T;
}

export function useApi<T = any>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const reload = useCallback(() => {
    setError("");
    api<T>(path).then(setData).catch((e) => setError(e.message));
  }, [path]);
  useEffect(() => { setData(null); reload(); }, [reload]);
  return { data, error, reload };
}

export const number = (v: number | null | undefined) => (v == null ? "—" : v.toLocaleString("pt-BR"));
export const times = (v: number) => `${v.toLocaleString("pt-BR", { maximumFractionDigits: 2 })}×`;
export const percent = (v: number) => `${Math.round(v * 100)}%`;
