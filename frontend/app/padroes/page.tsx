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
      <Notice demo={data?.demo} />
      <State error={error} loading={!data && !error}
        empty={data && !data.patterns.length ? "Dados insuficientes para publicar um padrão neste recorte." : undefined} />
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
    </>
  );
}
