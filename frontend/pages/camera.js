// Aba "Câmera": vídeo ao vivo com dois modos:
//  - Rostos  -> DeepFace anota rostos (verde = identificado, vermelho = desconhecido)
//  - Objetos -> YOLOX + ByteTrack anotam objetos em movimento (caixa + classe #id)
import { useEffect, useState } from "react";

import Layout from "../components/Layout";
import { useRequireAuth } from "../lib/auth";

// Portas dos servidores de stream (MJPEG) expostos via Tailscale.
const PORTAS = { rostos: 18090, objetos: 18091, ambos: 18092 };

function urlStream(porta) {
  const host = window.location.hostname;
  const proto = window.location.protocol; // http:
  return `${proto}//${host}:${porta}/stream?t=${Date.now()}`;
}

export default function Camera() {
  const { user, carregando } = useRequireAuth();
  const [modo, setModo] = useState("rostos");
  const [src, setSrc] = useState(null);
  const [erro, setErro] = useState(false);

  useEffect(() => {
    setErro(false);
    setSrc(urlStream(PORTAS[modo]));
  }, [modo]);

  function reconectar() {
    setErro(false);
    setSrc(urlStream(PORTAS[modo]));
  }

  if (carregando || !user) return null;

  const mostraRostos = modo !== "objetos";   // rostos ou ambos
  const mostraObjetos = modo !== "rostos";    // objetos ou ambos
  const TITULOS = {
    rostos: "reconhecimento facial",
    objetos: "detecção de objetos",
    ambos: "rostos + objetos",
  };
  const SERVIDORES = {
    rostos: "stream",
    objetos: "stream_deteccao",
    ambos: "stream_combinado",
  };
  const OPCOES = [
    { id: "rostos", label: "Rostos" },
    { id: "objetos", label: "Objetos" },
    { id: "ambos", label: "Ambos" },
  ];

  return (
    <Layout>
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-bold">Câmera — {TITULOS[modo]} ao vivo</h1>
        <div className="flex items-center gap-2">
          <div className="flex rounded border border-slate-300 bg-white p-0.5 text-sm">
            {OPCOES.map((o) => (
              <button
                key={o.id}
                onClick={() => setModo(o.id)}
                className={
                  "rounded px-3 py-1.5 " +
                  (modo === o.id
                    ? "bg-slate-900 text-white"
                    : "text-slate-600 hover:bg-slate-50")
                }
              >
                {o.label}
              </button>
            ))}
          </div>
          <button
            onClick={reconectar}
            className="rounded border border-slate-300 bg-white px-4 py-2 text-sm hover:bg-slate-50"
          >
            ⟳ Reconectar
          </button>
        </div>
      </div>

      <div className="overflow-hidden rounded-lg bg-black shadow">
        {erro ? (
          <div className="p-10 text-center text-slate-300">
            Não foi possível carregar o stream.
            <br />
            Verifique se o servidor de visualização ({SERVIDORES[modo]}) está
            rodando e tente
            <button onClick={reconectar} className="ml-1 underline">
              reconectar
            </button>
            .
          </div>
        ) : (
          src && (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={src}
              alt={`Câmera ao vivo — ${TITULOS[modo]}`}
              className="w-full"
              onError={() => setErro(true)}
            />
          )
        )}
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-4 text-sm text-slate-600">
        {mostraRostos && (
          <>
            <span className="flex items-center gap-2">
              <span className="inline-block h-3 w-3 rounded-sm bg-green-600" />
              identificado (nome + confiança)
            </span>
            <span className="flex items-center gap-2">
              <span className="inline-block h-3 w-3 rounded-sm bg-red-600" />
              desconhecido
            </span>
          </>
        )}
        {mostraObjetos && (
          <span>
            Objetos: caixa colorida com <strong>classe</strong> + <strong>#id</strong>{" "}
            de rastreio (ByteTrack).
          </span>
        )}
      </div>

      <p className="mt-3 text-xs text-slate-400">
        {modo === "rostos" &&
          "Vídeo processado pelo DeepFace (FaceNet) em tempo real. A imagem é efêmera — não é armazenada (LGPD). O ponto só é registrado quando a confiança ≥ limiar e respeitando o intervalo mínimo."}
        {modo === "objetos" &&
          "Vídeo processado por YOLOX + ByteTrack (open source, licença permissiva) em tempo real. A imagem é efêmera — não é armazenada (LGPD)."}
        {modo === "ambos" &&
          "Vídeo processado por DeepFace (rostos) + YOLOX/ByteTrack (objetos) em tempo real, no mesmo frame. Mais pesado na CPU. A imagem é efêmera — não é armazenada (LGPD)."}
      </p>
    </Layout>
  );
}
