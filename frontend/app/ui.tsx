export const NOTICE = "Estimativa própria, não é dado do YouTube";

export function Notice({ demo }: { demo?: boolean }) {
  return (
    <p className="notice">
      {NOTICE}.{demo && " Modo demonstração: os números vêm de dados sintéticos e não valem para o mundo real."}
    </p>
  );
}

export function State({ error, loading, empty }: { error?: string; loading?: boolean; empty?: string }) {
  if (error) return <p className="error" role="alert">{error}</p>;
  if (loading) return <p className="muted" role="status">Carregando…</p>;
  if (empty) return <p className="muted">{empty}</p>;
  return null;
}

export function Thumb({ url, id, title }: { url: string; id: string; title: string }) {
  const image = url ? <img src={url} alt={title} className="thumb" /> : <div className="thumb placeholder">sem imagem</div>;
  return url ? <a href={`https://www.youtube.com/watch?v=${id}`} target="_blank" rel="noreferrer">{image}</a> : image;
}
