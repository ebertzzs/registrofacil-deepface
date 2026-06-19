// Contexto de autenticação do painel: guarda o JWT, expõe login/logout e
// um hook para proteger páginas.
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useRouter } from "next/router";

import { api, clearToken, getToken, setToken } from "./api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [carregando, setCarregando] = useState(true);

  // Ao montar, se houver token, recupera o usuário (/auth/me).
  useEffect(() => {
    const t = getToken();
    if (!t) {
      setCarregando(false);
      return;
    }
    api("/auth/me")
      .then(setUser)
      .catch(() => clearToken())
      .finally(() => setCarregando(false));
  }, []);

  const login = useCallback(async (email, senha) => {
    const dados = await api("/auth/login", {
      method: "POST",
      auth: false,
      body: { email, senha },
    });
    setToken(dados.access_token);
    const me = await api("/auth/me");
    setUser(me);
    return me;
  }, []);

  const logout = useCallback(() => {
    clearToken();
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, carregando, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth deve ser usado dentro de <AuthProvider>");
  return ctx;
}

/** Redireciona para /login se não autenticado. Retorna { user, carregando }. */
export function useRequireAuth() {
  const { user, carregando } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (!carregando && !user) router.replace("/login");
  }, [carregando, user, router]);
  return { user, carregando };
}
