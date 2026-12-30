"use client";
import { useEffect, useState } from "react";
import { api, number, percent, times, useApi } from "@/lib/api";
import { Notice, State, Thumb } from "./ui";

export default function Avaliador() {
  const status = useApi("/status");
  const channels = useApi<any[]>("/channels");
  const history = useApi<any[]>("/evaluations");
  const [files, setFiles] = useState<File[]>([]);
  const [previews, setPreviews] = useState<string[]>([]);
  const [titles, setTitles] = useState(["", "", ""]);
  const [channel, setChannel] = useState("");
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const urls = files.map((f) => URL.createObjectURL(f));
    setPreviews(urls);
    return () => urls.forEach(URL.revokeObjectURL);
  }, [files]);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    files.forEach((f) => form.append("thumbnails", f));
    titles.filter((t) => t.trim()).forEach((t) => form.append("titles", t));
    for (const key of ["typical_views", "subscribers"]) if (!form.get(key)) form.delete(key);
    const minutes = Number(form.get("minutes"));
    form.delete("minutes");
    form.set("duration_s", String(Math.round(minutes * 60)));
    setBusy(true); setError(""); setResult(null);
    try {
      setResult(await api("/evaluations", { method: "POST", body: form }));
      history.reload();
    } catch (e: any) { setError(e.message); }
    setBusy(false);
  }

  const ready = status.data?.model_ready;
  return (
    <>
      <h1>Avaliador</h1>
      <p className="muted">Envie até 3 thumbnails e 3 títulos. Você recebe uma faixa de views para cada combinação.</p>
      <State error={status.error} loading={!status.data && !status.error} />
      {status.data && <Notice demo={status.data.demo} />}
      {status.data && !ready && <p className="error">Dados insuficientes: ainda não há modelo aprovado.</p>}

      <form onSubmit={submit} className="card">
        <label>Thumbnails (JPEG, PNG ou WebP, mínimo 640×360)
          <input type="file" accept="image/jpeg,image/png,image/webp" multiple required
            onChange={(e) => setFiles(Array.from(e.target.files ?? []).slice(0, 3))} />
        </label>
        <div className="grid">{previews.map((url, i) => <figure key={url} style={{ margin: "8px 0" }}>
          <img src={url} alt={`Thumbnail ${i + 1}`} className="thumb" /><figcaption>Thumbnail {i + 1}</figcaption></figure>)}</div>
        {titles.map((title, i) => (
          <label key={i} style={{ marginTop: 8 }}>Título {i + 1}{i > 0 && " (opcional)"}
            <input value={title} maxLength={200} required={i === 0}
              onChange={(e) => setTitles(titles.map((t, j) => (j === i ? e.target.value : t)))} />
          </label>
        ))}
        <div className="row" style={{ marginTop: 12 }}>
          <label>Canal
            <select name="channel_id" value={channel} onChange={(e) => setChannel(e.target.value)}>
              <option value="">Informar minhas views típicas</option>
              {channels.data?.map((c) => <option key={c.id} value={c.id}>{c.title}</option>)}
            </select>
          </label>
          {!channel && <>
            <label>Views típicas por vídeo<input name="typical_views" type="number" min={1} required /></label>
            <label>Inscritos (opcional)<input name="subscribers" type="number" min={0} /></label>
          </>}
          <label>Duração (minutos)<input name="minutes" type="number" min={3.1} step="0.1" defaultValue={10} /></label>
          <label>Hashtags<input name="hashtags" placeholder="#startup #vlog" /></label>
          <button className="primary" disabled={busy || !ready}>{busy ? "Analisando…" : "Avaliar"}</button>
        </div>
      </form>
      <State error={error} />

      {result && <>
        <h2>Resultado, da melhor opção para a pior</h2>
        <Notice demo={result.demo} />
        {result.combinations.map((c: any, rank: number) => (
          <section className="card" key={`${c.thumbnail}-${c.title}`}>
            <h2>{rank + 1}º · Thumbnail {c.thumbnail + 1} + Título {c.title + 1}</h2>
            <div className="range">{number(c.views.low)} a {number(c.views.high)} views</div>
            <p>{c.summary} Isso é {times(c.multiplier.low)} a {times(c.multiplier.high)} o normal do canal.</p>
            <h3>Chance de cair em cada degrau</h3>
            {c.steps.map((s: any) => <div className="step" key={s.label}><span>{s.label}</span>
              <div className="bar"><span style={{ width: percent(s.chance) }} /></div><span>{percent(s.chance)}</span></div>)}
            <h3>O que mais pesou</h3>
            <ul>{c.reasons.map((r: any) => <li key={r.feature}>{r.text}</li>)}</ul>
            <h3>O que testar</h3>
            {c.suggestions.length ? <ul>{c.suggestions.map((s: any) => <li key={s.text}>{s.text}</li>)}</ul>
              : <p className="muted">Nenhuma mudança simples melhorou a estimativa.</p>}
          </section>
        ))}
        {result.similar.length > 0 && <section className="card"><h2>Vídeos parecidos</h2><div className="grid">
          {result.similar.map((v: any) => <div key={v.id}><Thumb url={v.thumbnail_url} id={v.id} title={v.title} />
            <div>{v.title}</div><div className="muted">{times(v.multiplier)} o normal do canal</div></div>)}
        </div></section>}
      </>}

      <section className="card">
        <h2>Histórico: previsão e resultado real</h2>
        <Notice demo={status.data?.demo} />
        <State error={history.error} loading={!history.data && !history.error}
          empty={history.data?.length === 0 ? "Nenhuma avaliação ainda." : undefined} />
        <div className="scroll"><table className="history"><tbody>
          {history.data?.map((e) => <HistoryRow key={e.id} item={e} onSaved={history.reload} />)}
        </tbody></table></div>
      </section>
    </>
  );
}

function HistoryRow({ item, onSaved }: { item: any; onSaved: () => void }) {
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  const best = item.result.combinations[0];
  const real = item.actual["28"]?.views;
  async function link() {
    try {
      await api(`/evaluations/${item.id}/video`, { method: "PUT", body: JSON.stringify({ url }) });
      onSaved();
    } catch (e: any) { setError(e.message); }
  }
  return (
    <tr>
      <td>{new Date(item.created_at).toLocaleDateString("pt-BR")}<br />{item.request.titles[best.title]}</td>
      <td>Previsto: {number(best.views.low)} a {number(best.views.high)}</td>
      <td>
        {item.published_video_id ? (
          real != null
            ? <>Real (28º dia): <b>{number(real)}</b> {real >= best.views.low && real <= best.views.high ? "✓ na faixa" : "✗ fora da faixa"}</>
            : <span className="muted">Vídeo ligado. A comparação aparece no 28º dia.</span>
        ) : (
          <div className="row">
            <input placeholder="Link do vídeo publicado" value={url} onChange={(e) => setUrl(e.target.value)} />
            <button type="button" onClick={link}>Ligar</button>
          </div>
        )}
        <State error={error} />
      </td>
    </tr>
  );
}
