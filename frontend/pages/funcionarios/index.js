// Lista de funcionários cadastrados.
import { useEffect, useState } from "react";
import Link from "next/link";

import Layout from "../../components/Layout";
import { api } from "../../lib/api";
import { useRequireAuth } from "../../lib/auth";

export default function Funcionarios() {
  const { user, carregando } = useRequireAuth();
  const [lista, setLista] = useState([]);
  const [erro, setErro] = useState("");
  const [buscando, setBuscando] = useState(true);

  useEffect(() => {
    if (!user) return;
    api("/funcionarios")
      .then(setLista)
      .catch((e) => setErro(e.detail))
      .finally(() => setBuscando(false));
  }, [user]);

  if (carregando || !user) return null;

  return (
    <Layout>
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-bold">Funcionários</h1>
        <Link
          href="/funcionarios/novo"
          className="rounded bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
        >
          + Cadastrar
        </Link>
      </div>

      {erro && (
        <div className="mb-4 rounded bg-red-50 px-3 py-2 text-sm text-red-700">
          {erro}
        </div>
      )}

      <div className="overflow-hidden rounded-lg bg-white shadow">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-slate-500">
            <tr>
              <th className="px-4 py-2">Nome</th>
              <th className="px-4 py-2">CPF</th>
              <th className="px-4 py-2">Cargo</th>
              <th className="px-4 py-2">Encodings</th>
              <th className="px-4 py-2">Status</th>
            </tr>
          </thead>
          <tbody>
            {buscando ? (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-slate-400">
                  Carregando…
                </td>
              </tr>
            ) : lista.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-slate-400">
                  Nenhum funcionário cadastrado.
                </td>
              </tr>
            ) : (
              lista.map((f) => (
                <tr key={f.id} className="border-t border-slate-100">
                  <td className="px-4 py-2 font-medium">{f.nome}</td>
                  <td className="px-4 py-2">{mascararCpf(f.cpf)}</td>
                  <td className="px-4 py-2">{f.cargo || "—"}</td>
                  <td className="px-4 py-2">
                    {f.qtd_encodings > 0 ? (
                      <span className="text-green-700">{f.qtd_encodings}</span>
                    ) : (
                      <span className="text-amber-600">sem foto</span>
                    )}
                  </td>
                  <td className="px-4 py-2">
                    {f.ativo ? (
                      <span className="rounded bg-green-100 px-2 py-0.5 text-green-800">
                        ativo
                      </span>
                    ) : (
                      <span className="rounded bg-slate-200 px-2 py-0.5 text-slate-600">
                        desligado
                      </span>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </Layout>
  );
}

function mascararCpf(cpf) {
  if (!cpf || cpf.length !== 11) return cpf;
  return `${cpf.slice(0, 3)}.***.***-${cpf.slice(9)}`;
}
