// Rota raiz: encaminha para dashboard (se logado) ou login.
import { useEffect } from "react";
import { useRouter } from "next/router";

import { useAuth } from "../lib/auth";

export default function Home() {
  const { user, carregando } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (carregando) return;
    router.replace(user ? "/dashboard" : "/login");
  }, [user, carregando, router]);

  return (
    <div className="grid min-h-screen place-items-center text-slate-500">
      Carregando…
    </div>
  );
}
