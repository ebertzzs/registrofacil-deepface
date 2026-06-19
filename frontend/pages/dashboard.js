// Dashboard com registros de ponto em TEMPO REAL (polling do /registros).
import { useCallback, useEffect, useRef, useState } from "react";

import Layout from "../components/Layout";
import { api } from "../lib/api";
import { useRequireAuth } from "../lib/auth";
import { dataHora, pct } from "../lib/format";

const POLL_MS = 5000; // intervalo de atualização

export default function Dashboard() {
  const { user, carregando } = useRequireAuth();
  const [registros, setRegistros] = useState([]);
  const [erro, setErro] = useState("");
  const [atualizadoEm, setAtualizadoEm] = useState(null);
  const timer = useRef(null);

  const carregar = useCallback(async () => {
    try {
      const dados = await api("/registros?limite=20");
      setRegistros(dados);
      setAtualizadoEm(new Date());
      setErro("");
    } catch (e) {
      setErro(e.detail || "Falha ao carregar registros.");
    }
  }, []);

  useEffect(() => {
    if (!user) return;
    carregar();
    timer.current = setInterval(carregar, POLL_MS);
    return () => clearInterval(timer.current);
  }, [user, carregar]);

  if (carregando || !user) return null;

  return (
    <Layout>
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-bold">Registros em tempo real</h1>
        <span className="text-xs text-slate-500">
          {atualizadoEm
            ? `Atualizado às ${atualizadoEm.toLocaleTimeString("pt-BR")}`
            : "—"}{" "}
          • atualiza a cada {POLL_MS / 1000}s
        </span>
      </div>

      {erro && (
        <div className="mb-4 rounded bg-red-50 px-3 py-2 text-sm text-red-700">{erro}</div>
      )}

      <div className="overflow-hidden rounded-lg bg-white shadow">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-slate-500">
            <tr>
              <th className="px-4 py-2">NSR</th>
              <th className="px-4 py-2">Funcionário</th>
              <th className="px-4 py-2">Tipo</th>
              <th className="px-4 py-2">Momento</th>
              <th className="px-4 py-2">Confiança</th>
              <th className="px-4 py-2">Origem</th>
            </tr>
          </thead>
          <tbody>
            {registros.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-slate-400">
                  Nenhum registro ainda.
                </td>
              </tr>
            ) : (
              registros.map((r) => (
                <tr key={r.id} className="border-t border-slate-100">
                  <td className="px-4 py-2 font-mono text-xs">{r.nsr}</td>
                  <td className="px-4 py-2 font-medium">{r.funcionario_nome}</td>
                  <td className="px-4 py-2">
                    <span
                      className={
                        "rounded px-2 py-0.5 text-xs font-medium " +
                        (r.tipo === "entrada"
                          ? "bg-green-100 text-green-800"
                          : "bg-blue-100 text-blue-800")
                      }
                    >
                      {r.tipo}
                    </span>
                  </td>
                  <td className="px-4 py-2">{dataHora(r.momento)}</td>
                  <td className="px-4 py-2">{pct(r.confianca)}</td>
                  <td className="px-4 py-2 text-slate-500">{r.origem || "—"}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </Layout>
  );
}
