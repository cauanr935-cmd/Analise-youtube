"use client";
import { useState } from "react";
import { api } from "@/lib/api";

export default function Login() {
  const [error, setError] = useState("");
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const password = new FormData(event.currentTarget).get("password");
    try {
      await api("/login", { method: "POST", body: JSON.stringify({ password }) });
      window.location.assign("/");
    } catch (e: any) { setError(e.message); }
  }
  return (
    <form onSubmit={submit} className="card" style={{ maxWidth: 360, margin: "40px auto" }}>
      <h1>Entrar</h1>
      <div className="row">
        <label>Senha<input type="password" name="password" required autoFocus /></label>
        <button className="primary">Entrar</button>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
    </form>
  );
}
