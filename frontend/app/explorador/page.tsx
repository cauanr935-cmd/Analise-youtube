"use client";
import { useState } from "react";
import { number, times, useApi } from "@/lib/api";
import { Notice, State, Thumb } from "../ui";

export default function Explorador() {
  const [source, setSource] = useState("analysis");
  const [q, setQ] = useState("");
  const [sort, setSort] = useState("published_at");
  const [page, setPage] = useState(1);
  const { data, error } = useApi(`/videos?source=${source}&q=${encodeURIComponent(q)}&sort=${sort}&page=${page}`);
  const set = (fn: (v: string) => void) => (e: { target: { value: string } }) => { fn(e.target.value); setPage(1); };
  return (
    <>
      <h1>Explorador</h1>
      <div className="row card">
        <label>Base<select value={source} onChange={set(setSource)}>
          <option value="analysis">Análise</option><option value="real">Coletados do YouTube</option></select></label>
        <label>Buscar no título<input value={q} onChange={set(setQ)} /></label>
        <label>Ordenar por<select value={sort} onChange={set(setSort)}>
          <option value="published_at">Mais recentes</option><option value="views">Views</option>
          <option value="likes">Curtidas</option><option value="comments">Comentários</option>
          <option value="multiplier">Multiplicador</option></select></label>
      </div>
      {data?.derived && <Notice demo={data.demo} />}
      <State error={error} loading={!data && !error} empty={data && !data.videos.length ? "Nenhum vídeo encontrado." : undefined} />
      {data && data.videos.length > 0 && <div className="card scroll">
        <p className="muted">{number(data.total)} vídeos</p>
        <table>
          <thead><tr><th style={{ width: 160 }}>Thumbnail</th><th>Título</th><th>Views</th><th>Curtidas</th><th>Comentários</th>
            {data.derived && <><th>Multiplicador</th><th>Atributos</th></>}</tr></thead>
          <tbody>{data.videos.map((v: any) => <tr key={v.id}>
            <td style={{ minWidth: 120 }}><Thumb url={v.thumbnail_url} id={v.id} title={v.title} /></td>
            <td style={{ minWidth: 200 }}>{v.title}<div className="muted">{v.channel} · {v.hashtags.map((h: string) => `#${h}`).join(" ")}</div></td>
            <td>{number(v.views)}</td><td>{number(v.likes)}</td><td>{number(v.comments)}</td>
            {data.derived && <><td>{v.multiplier == null ? "—" : times(v.multiplier)}</td>
              <td className="muted">{v.features ? `${v.features.face_count} rosto(s), ${v.features.text_words} palavra(s)` : "—"}</td></>}
          </tr>)}</tbody>
        </table>
        <div className="row"><button disabled={page === 1} onClick={() => setPage(page - 1)}>Anterior</button>
          <span>Página {page}</span>
          <button disabled={page * 50 >= data.total} onClick={() => setPage(page + 1)}>Próxima</button></div>
      </div>}
    </>
  );
}
