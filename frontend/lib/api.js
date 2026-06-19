// Cliente HTTP central do painel. Centraliza a base URL, o Bearer token e o
// tratamento de erro, para os componentes não repetirem fetch boilerplate.

export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

const TOKEN_KEY = "ponto_token";

export function getToken() {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token) {
  if (typeof window !== "undefined") window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  if (typeof window !== "undefined") window.localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  constructor(status, detail) {
    super(detail || `Erro ${status}`);
    this.status = status;
    this.detail = detail;
  }
}

/**
 * Faz uma requisição à API.
 * @param {string} path  ex.: "/funcionarios"
 * @param {object} opts  { method, body, form, auth }
 *   - body: objeto -> JSON; form: FormData -> multipart
 *   - auth: true (padrão) injeta o Bearer token
 */
export async function api(path, opts = {}) {
  const { method = "GET", body, form, auth = true } = opts;
  const headers = {};
  if (auth) {
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
  }

  let payload;
  if (form) {
    payload = form; // o browser define o Content-Type/boundary
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }

  const resp = await fetch(`${API_BASE}${path}`, { method, headers, body: payload });

  if (resp.status === 401) {
    // token inválido/expirado: limpa e sinaliza
    clearToken();
    throw new ApiError(401, "Sessão expirada. Faça login novamente.");
  }

  const texto = await resp.text();
  const dados = texto ? safeJson(texto) : null;

  if (!resp.ok) {
    const detail =
      (dados && (dados.detail || dados.message)) || `Erro ${resp.status}`;
    throw new ApiError(resp.status, formatDetail(detail));
  }
  return dados;
}

/**
 * Baixa um arquivo de um endpoint autenticado (ex.: CSV) preservando o Bearer
 * token — não dá para usar <a href> direto porque o token vai no header.
 */
export async function apiDownload(path, filenameFallback = "download") {
  const headers = {};
  const t = getToken();
  if (t) headers["Authorization"] = `Bearer ${t}`;

  const resp = await fetch(`${API_BASE}${path}`, { headers });
  if (!resp.ok) throw new ApiError(resp.status, `Falha no download (${resp.status})`);

  // Tenta extrair o nome do arquivo do Content-Disposition.
  const cd = resp.headers.get("Content-Disposition") || "";
  const m = cd.match(/filename="?([^"]+)"?/);
  const filename = m ? m[1] : filenameFallback;

  const blob = await resp.blob();
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(url);
}

function safeJson(texto) {
  try {
    return JSON.parse(texto);
  } catch {
    return texto;
  }
}

// FastAPI/Pydantic às vezes retorna detail como lista de erros de validação.
function formatDetail(detail) {
  if (Array.isArray(detail)) {
    return detail.map((e) => e.msg || JSON.stringify(e)).join("; ");
  }
  return detail;
}
