"use client";
import { useState } from "react";
import { api, number, percent, useApi } from "@/lib/api";
import { State } from "../ui";

export default function Coleta() {
  const { data, error, reload } = useApi("/collection");
  const [message, setMessage] = useState("");
  async function add(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    try {
      await api("/channels", { method: "POST", body: JSON.stringify(Object.fromEntries(new FormData(form))) });
      setMessage("Canal adicionado."); form.reset(); reload();
    } catch (e: any) { setMessage(e.message); }
  }
  return (
    <>
      <h1>Coleta</h1>
      <State error={error} loading={!data && !error} />
      {data && <>
        {!data.has_key && <p className="notice">Falta a YOUTUBE_API_KEY no .env. A coleta fica parada até ela ser preenchida.</p>}
        <div className="grid">
          <div className="card"><h2>Canais</h2><div className="range">{number(data.channels)}</div></div>
          <div className="card"><h2>Vídeos</h2><div className="range">{number(data.videos)}</div></div>
          <div className="card"><h2>A vencer</h2><div className="range">{number(data.expiring)}</div></div>
        </div>
        <section className="card"><h2>Cota de hoje</h2>
          {data.quota.map((q: any) => <div className="step" key={q.bucket}><span>{q.bucket === "search" ? "Buscas" : "Unidades"}</span>
            <div className="bar"><span style={{ width: percent(q.used / q.limit) }} /></div><span>{q.used}/{q.limit}</span></div>)}
        </section>
        <form className="card row" onSubmit={add}>
          <label>ID ou @handle do canal<input name="ref" required /></label>
          <label>Nicho<input name="niche" /></label>
          <button className="primary" disabled={!data.has_key}>Adicionar</button>
          <span role="status">{message}</span>
        </form>
        <section className="card scroll"><h2>Últimos jobs</h2>
          {!data.jobs.length ? <p className="muted">Nenhum job rodou ainda.</p> : <table><tbody>
            {data.jobs.map((j: any) => <tr key={j.id}><td>{new Date(j.started_at).toLocaleString("pt-BR")}</td><td>{j.job}</td>
              <td className={j.ok ? "" : "error"}>{j.ok ? "ok" : "falhou"}</td><td>{j.detail}</td></tr>)}
          </tbody></table>}
        </section>
      </>}
    </>
  );
}
