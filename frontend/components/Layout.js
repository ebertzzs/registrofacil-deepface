// Casca visual das páginas autenticadas: barra superior + navegação + logout.
import Link from "next/link";
import { useRouter } from "next/router";

import { useAuth } from "../lib/auth";

const LINKS = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/camera", label: "Câmera" },
  { href: "/funcionarios", label: "Funcionários" },
  { href: "/relatorios", label: "Relatórios" },
];

export default function Layout({ children }) {
  const { user, logout } = useAuth();
  const router = useRouter();

  function sair() {
    logout();
    router.replace("/login");
  }

  return (
    <div className="min-h-screen">
      <header className="bg-slate-900 text-white">
        <div className="mx-auto max-w-6xl px-4 py-3 flex items-center gap-6">
          <span className="font-bold text-lg">🕐 Ponto-Facial</span>
          <nav className="flex gap-4 text-sm">
            {LINKS.map((l) => (
              <Link
                key={l.href}
                href={l.href}
                className={
                  "hover:text-white/100 " +
                  (router.pathname.startsWith(l.href)
                    ? "text-white font-semibold"
                    : "text-white/70")
                }
              >
                {l.label}
              </Link>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3 text-sm">
            {user && <span className="text-white/80">{user.nome}</span>}
            <button
              onClick={sair}
              className="rounded bg-slate-700 px-3 py-1 hover:bg-slate-600"
            >
              Sair
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6">{children}</main>
    </div>
  );
}
