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
      <h1>Teste sua <mark>thumbnail</mark> e seu <em>título</em> antes de publicar.</h1>
      <p className="lead">Envie até 10 thumbnails e 3 títulos. Você recebe os pontos a melhorar na imagem e uma estimativa de views para cada combinação.</p>
      <State error={status.error} loading={!status.data && !status.error} />
      {ready && <Notice demo={status.data.demo} />}
      {status.data && !ready && <p className="error">Ainda não há faixa de views aprovada. Os pontos da thumbnail funcionam normalmente{status.data.ranking_ready && ", e cada combinação de thumbnail e título recebe uma estimativa em relação ao vídeo típico do canal"}.</p>}

      <form onSubmit={submit} className="card">
        <label>Thumbnails (JPEG, PNG ou WebP, mínimo 640×360)
          <input type="file" accept="image/jpeg,image/png,image/webp" multiple required
            onChange={(e) => setFiles(Array.from(e.target.files ?? []).slice(0, 10))} />
        </label>
        <p className="muted">Selecione todas de uma vez, até 10. Quanto mais imagens, mais demora a análise.</p>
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
            <label>Views típicas no 1º mês<input name="typical_views" type="number" min={1} required /></label>
            <label>Inscritos (opcional)<input name="subscribers" type="number" min={0} /></label>
          </>}
          <label>Duração (minutos)<input name="minutes" type="number" min={3.1} step="0.1" defaultValue={10} /></label>
          <label>Hashtags<input name="hashtags" placeholder="#startup #vlog" /></label>
          <button className="primary" disabled={busy || !status.data}>{busy ? "Analisando…" : "Avaliar"}</button>
        </div>
      </form>
      <State error={error} />

      {result && <>
        {result.ranking && <Ranking data={result.ranking} previews={previews} titles={titles.filter((t) => t.trim())} />}
        {result.horizons && <Horizons data={result.horizons} />}
        {result.combinations.length > 0 && <><h2>Resultado, da melhor opção para a pior</h2>
          <Notice demo={result.demo} /></>}
        {result.diagnostics?.map((d: any) => <Diagnosis key={d.thumbnail} data={d} url={previews[d.thumbnail]} />)}
        {result.combinations.map((c: any, rank: number) => (
          <section className="card" key={`${c.thumbnail}-${c.title}`}>
            <h2>{rank + 1}º · Thumbnail {c.thumbnail + 1} + Título {c.title + 1}</h2>
            <div className="range">{number(c.views.low)} a {number(c.views.high)} views</div>
            <p>{c.summary} Isso é {times(c.multiplier.low)} a {times(c.multiplier.high)} o normal do canal.</p>
            <h3>Chance de cair em cada degrau</h3>
            {c.steps.map((s: any) => <div className="step" key={s.label}><span>{s.label}</span>
              <div className="bar"><span style={{ width: percent(s.chance) }} /></div><span>{percent(s.chance)}</span></div>)}
            <details><summary>O que mais pesou na estimativa</summary>
              <ul>{c.reasons.map((r: any) => <li key={r.feature}>{r.text}</li>)}</ul></details>
            {c.suggestions.length > 0 && <><h3>O que testar no título</h3>
              <ul>{c.suggestions.map((s: any) => <li key={s.text}>{s.text}</li>)}</ul></>}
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

const WHEN: Record<number, string> = { 30: "1 mês", 90: "3 meses", 365: "1 ano" };

function Horizons({ data }: { data: any }) {
  return (
    <section className="card">
      <h2>Vídeo típico do canal</h2>
      <p className="muted">Referência sem considerar a sua thumbnail e o seu título. Os números de cada combinação estão acima.</p>
      <div className="scroll"><table><thead><tr><th>Prazo</th><th>Mais provável</th><th>Faixa</th></tr></thead>
        <tbody>{data.points.map((p: any) => <tr key={p.days}>
          <td>{WHEN[p.days]}</td>
          <td><b>{p.days === 365 && "pelo menos "}{number(p.mid)}</b></td>
          <td>{number(p.low)} a {number(p.high)}</td></tr>)}</tbody></table></div>
      <p className="muted">Estimativa própria, não é dado do YouTube. A faixa costuma conter o resultado em cerca de 7 de cada 10 vídeos
        e o número do meio erra, tipicamente, por 1,6 a 1,9 vez. O crescimento depois de 3 meses ainda não dá para medir com os dados atuais.
        {!data.own_channel_spread && " Faixa calculada com todos os canais, por falta de vídeos suficientes neste."}</p>
    </section>
  );
}

function Ranking({ data, previews, titles }: { data: any; previews: string[]; titles: string[] }) {
  return (
    <section className="card">
      <h2>Cada combinação, da melhor para a pior</h2>
      <ol>{data.order.map((o: any) => <li key={`${o.thumbnail}-${o.title}`} style={{ marginBottom: 8 }}>
        {previews[o.thumbnail] && <img src={previews[o.thumbnail]} alt="" className="thumb" style={{ maxWidth: 160 }} />}
        <div>Thumbnail {o.thumbnail + 1} + Título {o.title + 1}: {titles[o.title]}</div>
        <div><b>{times(o.factor)} o vídeo típico do canal</b></div>
        {o.views.length > 0 && <div>{o.views.map((p: any) =>
          `${WHEN[p.days]}: ${p.days === 365 ? "pelo menos " : ""}${number(p.mid)} views`).join(" · ")}</div>}
      </li>)}</ol>
      <p className="muted">É uma aposta, não uma certeza: o resultado de um vídeo costuma ficar até cerca de 2 vezes acima ou abaixo do número mostrado. Ao comparar dois vídeos já publicados do mesmo canal, o modelo
        acerta qual rendeu mais em {percent(data.accuracy)} dos casos (chute: 50%). Entre variações de um mesmo vídeo
        o acerto ainda não foi medido e pode ser menor.</p>
    </section>
  );
}

function Diagnosis({ data, url }: { data: any; url?: string }) {
  const pending = data.items.filter((i: any) => i.status !== "ok");
  const good = data.items.filter((i: any) => i.status === "ok");
  return (
    <section className="card">
      <h2>Thumbnail {data.thumbnail + 1}: {pending.length} ponto(s) para rever</h2>
      {url && <img src={url} alt="" className="thumb" style={{ maxWidth: 360 }} />}
      <p className="muted">Regras de design aplicadas à sua imagem. São boas práticas, não garantia de mais views.</p>
      <ul className="checks">{pending.map((i: any) => (
        <li key={i.name}>
          <span className={`tag ${i.status}`}>{i.status === "melhorar" ? "Melhorar" : "Vale testar"}</span>
          <b> {i.area} · {i.name}</b>
          <div>{i.found}</div>
          <div className="muted">Como: {i.how}</div>
        </li>
      ))}</ul>
      <details><summary>{good.length} ponto(s) que já estão bons</summary>
        <ul>{good.map((i: any) => <li key={i.name}>{i.name}: {i.found}</li>)}</ul></details>
    </section>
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
