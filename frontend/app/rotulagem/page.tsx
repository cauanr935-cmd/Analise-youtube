"use client";
import { useState } from "react";
import { api, useApi } from "@/lib/api";
import { State } from "../ui";

export default function Rotulagem() {
  const items = useApi<any[]>("/golden");
  const status = useApi("/status");
  const [error, setError] = useState("");
  const current = items.data?.find((i) => !i.label);
  const done = items.data?.filter((i) => i.label).length ?? 0;

  async function upload(event: React.ChangeEvent<HTMLInputElement>) {
    const form = new FormData();
    Array.from(event.target.files ?? []).forEach((f) => form.append("files", f));
    try { await api("/golden", { method: "POST", body: form }); setError(""); items.reload(); }
    catch (e: any) { setError(e.message); }
  }
  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const label: Record<string, number> = { face_count: Number(form.get("face_count")), has_text: form.has("has_text") ? 1 : 0 };
    for (const key of Object.keys(status.data.styles)) label[`style_${key}`] = form.has(key) ? 1 : 0;
    try { await api(`/golden/${current!.name}`, { method: "PUT", body: JSON.stringify(label) }); setError(""); items.reload(); }
    catch (e: any) { setError(e.message); }
  }
  return (
    <>
      <h1>Rotulagem do gabarito</h1>
      <p className="muted">Use só imagens suas ou criadas para o teste. Meta: 200. Feitas: {done}.</p>
      <div className="card"><label>Adicionar imagens (até 50 por vez)<input type="file" accept="image/*" multiple onChange={upload} /></label></div>
      <State error={error || items.error} loading={!items.data && !items.error}
        empty={items.data && !current ? "Nenhuma imagem pendente." : undefined} />
      {current && status.data && <form key={current.name} className="card" onSubmit={save}>
        <img src={`/api/golden/${current.name}`} alt="Imagem a rotular" style={{ maxWidth: "100%", borderRadius: 6 }} />
        <div className="row">
          <label>Rostos<input name="face_count" type="number" min={0} defaultValue={0} required /></label>
          <span><input type="checkbox" name="has_text" id="has_text" /> <label htmlFor="has_text" style={{ display: "inline" }}>tem texto</label></span>
          {Object.entries(status.data.styles as Record<string, string>).map(([key, name]) =>
            <span key={key}><input type="checkbox" name={key} id={key} /> <label htmlFor={key} style={{ display: "inline" }}>{name}</label></span>)}
          <button className="primary">Salvar e próxima</button>
        </div>
      </form>}
    </>
  );
}
