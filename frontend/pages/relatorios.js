// Relatório de jornada por funcionário e período, com exportação CSV/PDF.
import { useEffect, useState } from "react";

import Layout from "../components/Layout";
import { api, apiDownload } from "../lib/api";
import { useRequireAuth } from "../lib/auth";
import { diaBR, hora } from "../lib/format";

function isoHoje() {
  return new Date().toISOString().slice(0, 10);
}
function isoInicioMes() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-01`;
}

export default function Relatorios() {
  const { user, carregando } = useRequireAuth();
  const [funcionarios, setFuncionarios] = useState([]);
  const [funcId, setFuncId] = useState("");
  const [inicio, setInicio] = useState(isoInicioMes());
  const [fim, setFim] = useState(isoHoje());
  const [relatorio, setRelatorio] = useState(null);
  const [erro, setErro] = useState("");
  const [gerando, setGerando] = useState(false);

  useEffect(() => {
    if (!user) return;
    api("/funcionarios")
      .then(setFuncionarios)
      .catch((e) => setErro(e.detail));
  }, [user]);

  async function gerar(e) {
    e.preventDefault();
    setErro("");
    setRelatorio(null);
    if (!funcId) {
      setErro("Selecione um funcionário.");
      return;
    }
    setGerando(true);
    try {
      const qs = `funcionario_id=${funcId}&inicio=${inicio}&fim=${fim}`;
      setRelatorio(await api(`/relatorios/jornada?${qs}`));
    } catch (e) {
      setErro(e.detail || "Falha ao gerar relatório.");
    } finally {
      setGerando(false);
    }
  }

  async function baixarCsv() {
    try {
      const qs = `funcionario_id=${funcId}&inicio=${inicio}&fim=${fim}`;
      await apiDownload(`/relatorios/jornada.csv?${qs}`, "jornada.csv");
    } catch (e) {
      setErro(e.detail || "Falha ao baixar CSV.");
    }
  }

  if (carregando || !user) return null;

  return (
    <Layout>
      <h1 className="mb-4 text-xl font-bold">Relatório de jornada</h1>

      {erro && (
        <div className="mb-4 rounded bg-red-50 px-3 py-2 text-sm text-red-700">{erro}</div>
      )}

      {/* Filtros (não saem no PDF) */}
      <form
        onSubmit={gerar}
        className="no-print mb-6 flex flex-wrap items-end gap-4 rounded-lg bg-white p-4 shadow"
      >
        <div>
          <label className="mb-1 block text-sm font-medium">Funcionário</label>
          <select
            value={funcId}
            onChange={(e) => setFuncId(e.target.value)}
            className="rounded border border-slate-300 px-3 py-2"
          >
            <option value="">Selecione…</option>
            {funcionarios.map((f) => (
              <option key={f.id} value={f.id}>
                {f.nome}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="mb-1 block text-sm font-medium">Início</label>
          <input
            type="date"
            value={inicio}
            onChange={(e) => setInicio(e.target.value)}
            className="rounded border border-slate-300 px-3 py-2"
          />
        </div>
        <div>
          <label className="mb-1 block text-sm font-medium">Fim</label>
          <input
            type="date"
            value={fim}
            onChange={(e) => setFim(e.target.value)}
            className="rounded border border-slate-300 px-3 py-2"
          />
        </div>
        <button
          type="submit"
          disabled={gerando}
          className="rounded bg-slate-900 px-5 py-2 font-medium text-white hover:bg-slate-800 disabled:opacity-60"
        >
          {gerando ? "Gerando…" : "Gerar"}
        </button>
      </form>

      {relatorio && (
        <div className="rounded-lg bg-white p-6 shadow">
          <div className="mb-4 flex items-start justify-between">
            <div>
              <h2 className="text-lg font-bold">{relatorio.funcionario_nome}</h2>
              <p className="text-sm text-slate-500">
                Período: {diaBR(relatorio.inicio)} a {diaBR(relatorio.fim)}
              </p>
              <p className="mt-1 text-sm">
                Total no período:{" "}
                <span className="font-semibold">{relatorio.total_periodo}</span>
              </p>
            </div>
            <div className="no-print flex gap-2">
              <button
                onClick={baixarCsv}
                className="rounded border border-slate-300 px-4 py-2 text-sm hover:bg-slate-50"
              >
                Exportar CSV
              </button>
              <button
                onClick={() => window.print()}
                className="rounded border border-slate-300 px-4 py-2 text-sm hover:bg-slate-50"
              >
                Exportar PDF
              </button>
            </div>
          </div>

          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-slate-500">
              <tr>
                <th className="px-3 py-2">Dia</th>
                <th className="px-3 py-2">Marcações</th>
                <th className="px-3 py-2">Horas</th>
                <th className="px-3 py-2"></th>
              </tr>
            </thead>
            <tbody>
              {relatorio.dias.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-3 py-6 text-center text-slate-400">
                    Sem marcações no período.
                  </td>
                </tr>
              ) : (
                relatorio.dias.map((d) => (
                  <tr key={d.dia} className="border-t border-slate-100 align-top">
                    <td className="px-3 py-2 whitespace-nowrap">{diaBR(d.dia)}</td>
                    <td className="px-3 py-2">
                      <div className="flex flex-wrap gap-1">
                        {d.marcacoes.map((m) => (
                          <span
                            key={m.nsr}
                            className={
                              "rounded px-2 py-0.5 text-xs " +
                              (m.tipo === "entrada"
                                ? "bg-green-100 text-green-800"
                                : "bg-blue-100 text-blue-800")
                            }
                            title={`NSR ${m.nsr}`}
                          >
                            {m.tipo[0].toUpperCase()} {hora(m.momento)}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="px-3 py-2 font-medium">{d.horas_trabalhadas}</td>
                    <td className="px-3 py-2">
                      {d.inconsistente && (
                        <span className="rounded bg-amber-100 px-2 py-0.5 text-xs text-amber-800">
                          inconsistente
                        </span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>

          <p className="mt-4 text-xs text-slate-400">
            Registros inalteráveis (MTE 671/2021). "Inconsistente" = nº ímpar de
            marcações no dia (ex.: entrada sem saída correspondente).
          </p>
        </div>
      )}
    </Layout>
  );
}
