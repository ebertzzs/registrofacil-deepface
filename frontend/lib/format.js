// Formatação para o fuso de Brasília (timestamps vêm em UTC/ISO da API).
const TZ = "America/Sao_Paulo";

export function dataHora(iso) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("pt-BR", {
    timeZone: TZ,
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function hora(iso) {
  if (!iso) return "—";
  return new Date(iso).toLocaleTimeString("pt-BR", {
    timeZone: TZ,
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function diaBR(isoDate) {
  // isoDate = "YYYY-MM-DD" (date puro); evita shift de fuso usando split.
  if (!isoDate) return "—";
  const [a, m, d] = isoDate.split("-");
  return `${d}/${m}/${a}`;
}

export function pct(conf) {
  if (conf == null) return "—";
  return `${(conf * 100).toFixed(0)}%`;
}
