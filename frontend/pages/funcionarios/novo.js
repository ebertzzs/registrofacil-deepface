// Cadastro de funcionário: dados + consentimento LGPD + foto -> encoding.
import { useState } from "react";
import { useRouter } from "next/router";

import Layout from "../../components/Layout";
import { api } from "../../lib/api";
import { useRequireAuth } from "../../lib/auth";

// Versão do texto de consentimento aceito (rastreabilidade LGPD).
const CONSENTIMENTO_VERSAO = "v1-2026";
const FINALIDADE =
  "Tratamento do dado biométrico (face) exclusivamente para controle " +
  "de jornada de trabalho (ponto eletrônico). Armazenamos apenas o vetor " +
  "facial — nunca a imagem — e o descartamos após o período de retenção.";

export default function NovoFuncionario() {
  const { user, carregando } = useRequireAuth();
  const router = useRouter();

  const [form, setForm] = useState({
    nome: "",
    cpf: "",
    matricula: "",
    email: "",
    cargo: "",
    data_admissao: "",
  });
  const [consentido, setConsentido] = useState(false);
  const [foto, setFoto] = useState(null);
  const [erro, setErro] = useState("");
  const [aviso, setAviso] = useState("");
  const [enviando, setEnviando] = useState(false);

  function set(campo, valor) {
    setForm((f) => ({ ...f, [campo]: valor }));
  }

  async function onSubmit(e) {
    e.preventDefault();
    setErro("");
    setAviso("");

    if (!consentido) {
      setErro("É obrigatório registrar o consentimento expresso do funcionário (LGPD).");
      return;
    }
    setEnviando(true);
    try {
      // 1) cria o funcionário
      const corpo = {
        nome: form.nome,
        cpf: form.cpf,
        matricula: form.matricula || null,
        email: form.email || null,
        cargo: form.cargo || null,
        data_admissao: form.data_admissao || null,
        consentimento_lgpd: true,
        consentimento_versao: CONSENTIMENTO_VERSAO,
      };
      const func = await api("/funcionarios", { method: "POST", body: corpo });

      // 2) se houver foto, gera o encoding
      if (foto) {
        const fd = new FormData();
        fd.append("foto", foto);
        try {
          await api(`/funcionarios/${func.id}/foto`, { method: "POST", form: fd });
        } catch (e) {
          // funcionário criado, mas a foto falhou: avisa sem perder o cadastro
          setAviso(
            `Funcionário criado, mas a foto não foi processada: ${e.detail}. ` +
              "Você pode adicionar a foto depois."
          );
          setEnviando(false);
          return;
        }
      }
      router.replace("/funcionarios");
    } catch (e) {
      setErro(e.detail || "Erro ao cadastrar.");
      setEnviando(false);
    }
  }

  if (carregando || !user) return null;

  return (
    <Layout>
      <h1 className="mb-4 text-xl font-bold">Cadastrar funcionário</h1>

      {erro && (
        <div className="mb-4 rounded bg-red-50 px-3 py-2 text-sm text-red-700">{erro}</div>
      )}
      {aviso && (
        <div className="mb-4 rounded bg-amber-50 px-3 py-2 text-sm text-amber-800">
          {aviso}
        </div>
      )}

      <form onSubmit={onSubmit} className="max-w-2xl space-y-4 rounded-lg bg-white p-6 shadow">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Campo label="Nome completo *" required value={form.nome}
            onChange={(v) => set("nome", v)} />
          <Campo label="CPF *" required value={form.cpf}
            onChange={(v) => set("cpf", v)} placeholder="somente números" />
          <Campo label="Matrícula" value={form.matricula}
            onChange={(v) => set("matricula", v)} />
          <Campo label="Cargo" value={form.cargo}
            onChange={(v) => set("cargo", v)} />
          <Campo label="E-mail" type="email" value={form.email}
            onChange={(v) => set("email", v)} />
          <Campo label="Data de admissão" type="date" value={form.data_admissao}
            onChange={(v) => set("data_admissao", v)} />
        </div>

        <div>
          <label className="mb-1 block text-sm font-medium">
            Foto do rosto (gera o encoding)
          </label>
          <input
            type="file"
            accept="image/*"
            onChange={(e) => setFoto(e.target.files?.[0] || null)}
            className="block w-full text-sm text-slate-600 file:mr-4 file:rounded file:border-0 file:bg-slate-900 file:px-4 file:py-2 file:text-white"
          />
          <p className="mt-1 text-xs text-slate-500">
            A imagem é processada no servidor para extrair o vetor facial e
            <strong> não é armazenada</strong>. Use uma foto nítida, de frente,
            com apenas o funcionário.
          </p>
        </div>

        {/* Consentimento LGPD — obrigatório */}
        <div className="rounded border border-slate-200 bg-slate-50 p-4">
          <p className="mb-2 text-xs text-slate-600">{FINALIDADE}</p>
          <label className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              checked={consentido}
              onChange={(e) => setConsentido(e.target.checked)}
              className="mt-1"
            />
            <span>
              O funcionário <strong>consente expressamente</strong> com o
              tratamento do seu dado biométrico para a finalidade acima
              (LGPD, art. 11). Versão do termo: <code>{CONSENTIMENTO_VERSAO}</code>.
            </span>
          </label>
        </div>

        <div className="flex gap-3">
          <button
            type="submit"
            disabled={enviando}
            className="rounded bg-slate-900 px-5 py-2 font-medium text-white hover:bg-slate-800 disabled:opacity-60"
          >
            {enviando ? "Salvando…" : "Cadastrar"}
          </button>
          <button
            type="button"
            onClick={() => router.back()}
            className="rounded border border-slate-300 px-5 py-2"
          >
            Cancelar
          </button>
        </div>
      </form>
    </Layout>
  );
}

function Campo({ label, value, onChange, type = "text", required, placeholder }) {
  return (
    <div>
      <label className="mb-1 block text-sm font-medium">{label}</label>
      <input
        type={type}
        required={required}
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        className="w-full rounded border border-slate-300 px-3 py-2 outline-none focus:border-slate-500"
      />
    </div>
  );
}
