// Tela de login do RH. Consome /auth/login e guarda o JWT.
import { useState } from "react";
import { useRouter } from "next/router";

import { useAuth } from "../lib/auth";

export default function Login() {
  const { login } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [senha, setSenha] = useState("");
  const [erro, setErro] = useState("");
  const [enviando, setEnviando] = useState(false);

  async function onSubmit(e) {
    e.preventDefault();
    setErro("");
    setEnviando(true);
    try {
      await login(email, senha);
      router.replace("/dashboard");
    } catch (err) {
      setErro(err.detail || "Falha ao entrar.");
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="grid min-h-screen place-items-center">
      <form
        onSubmit={onSubmit}
        className="w-full max-w-sm rounded-xl bg-white p-8 shadow"
      >
        <h1 className="mb-1 text-center text-2xl font-bold">🕐 Ponto-Facial</h1>
        <p className="mb-6 text-center text-sm text-slate-500">
          Painel do RH
        </p>

        {erro && (
          <div className="mb-4 rounded bg-red-50 px-3 py-2 text-sm text-red-700">
            {erro}
          </div>
        )}

        <label className="mb-1 block text-sm font-medium">E-mail</label>
        <input
          type="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="mb-4 w-full rounded border border-slate-300 px-3 py-2 outline-none focus:border-slate-500"
          placeholder="rh@empresa.com"
        />

        <label className="mb-1 block text-sm font-medium">Senha</label>
        <input
          type="password"
          required
          value={senha}
          onChange={(e) => setSenha(e.target.value)}
          className="mb-6 w-full rounded border border-slate-300 px-3 py-2 outline-none focus:border-slate-500"
          placeholder="••••••••"
        />

        <button
          type="submit"
          disabled={enviando}
          className="w-full rounded bg-slate-900 py-2 font-medium text-white hover:bg-slate-800 disabled:opacity-60"
        >
          {enviando ? "Entrando…" : "Entrar"}
        </button>
      </form>
    </div>
  );
}
