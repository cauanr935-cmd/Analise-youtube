"use client";
import { useState } from "react";
import { api, percent, times, useApi } from "@/lib/api";
import { Notice, State, Thumb } from "../ui";

const BANDS = ["até 10 mil", "10 a 100 mil", "100 mil a 1 milhão", "acima de 1 milhão"];

export default function Padroes() {
  const [niche, setNiche] = useState("");
  const [band, setBand] = useState("");
  const { data, error, reload } = useApi(`/patterns?niche=${encodeURIComponent(niche)}&size_band=${encodeURIComponent(band)}`);
  const [niches, setNiches] = useState<string[]>([]);
  if (data && data.niches.join() !== niches.join()) setNiches(data.niches);

  async function rename(p: any) {
    const name = window.prompt("Novo nome (vazio volta ao automático)", p.custom_name ?? p.name);
    if (name === null) return;
    await api("/patterns", { method: "PATCH", body: JSON.stringify({ signature: p.signature, name }) });
    reload();
  }

  return (
    <>
      <h1>Padrões</h1>
      <p className="muted">Vídeos com estas características tendem a render mais (ou menos) que o normal do próprio canal. É associação, não causa.</p>
      <div className="row card">
        <label>Nicho<select value={niche} onChange={(e) => { setNiche(e.target.value); setBand(""); }}>
          <option value="">Todos</option>{niches.map((n) => <option key={n}>{n}</option>)}</select></label>
        <label>Tamanho do canal<select value={band} onChange={(e) => { setBand(e.target.value); setNiche(""); }}>
          <option value="">Todos</option>{BANDS.map((b) => <option key={b}>{b}</option>)}</select></label>
      </div>
      {data && data.patterns.length > 0 && <Notice demo={data.demo} />}
      <State error={error} loading={!data && !error}
        empty={data && !data.patterns.length ? (data.demo
          ? "Os padrões sobre vídeos reais ficam desligados até o YouTube aprovar o uso de métricas próprias."
          : "Dados insuficientes para publicar um padrão neste recorte.") : undefined} />
      {data?.patterns.map((p: any) => (
        <section className="card" key={p.signature}>
          <h2>{p.custom_name ?? p.name} <button onClick={() => rename(p)}>Renomear</button></h2>
          <p>Multiplicador mediano <b>{times(p.median_multiplier)}</b> · comparado com vídeos do mesmo canal sem isso:{" "}
            <b>{p.lift >= 1 ? "+" : "−"}{percent(Math.abs(p.lift - 1))}</b> (IC 95%: {times(p.ci_low)} a {times(p.ci_high)}) ·{" "}
            {p.n_videos} vídeos de {p.n_channels} canais</p>
          <div className="grid">{p.examples.map((v: any) =>
            <div key={v.id}><Thumb url={v.thumbnail_url} id={v.id} title={v.title} /><div>{v.title}</div></div>)}</div>
        </section>
      ))}
      <Factors />
    </>
  );
}

function Factors() {
  const { data, error } = useApi("/factors");
  const pct = (v: number) => `${v >= 0 ? "+" : "−"}${percent(Math.abs(v))}`;
  return (
    <section className="card">
      <h2>Além da thumbnail e do título</h2>
      <p className="muted">Quanto cada grupo rende frente ao normal do próprio canal, comparando vídeos de mesma idade. Todos os nichos juntos.
        É associação, não causa, e somar estes aspectos quase não melhorou a previsão.</p>
      <State error={error} loading={!data && !error} />
      {data && data.factors.length > 0 && <div className="scroll"><table>
        <thead><tr><th>Aspecto</th><th>Diferença</th><th>Intervalo de 95%</th><th>Base</th><th>Sinal</th></tr></thead>
        <tbody>{data.factors.map((f: any) => <tr key={f.aspect + f.level}>
          <td>{f.aspect}{f.level !== "sim" && `: ${f.level}`}</td><td><b>{pct(f.effect)}</b></td>
          <td>{pct(f.low)} a {pct(f.high)}</td><td>{f.videos} vídeos, {f.channels} canais</td>
          <td>{f.reliable ? "consistente" : <span className="muted">incerto</span>}</td></tr>)}</tbody>
      </table></div>}
    </section>
  );
}
