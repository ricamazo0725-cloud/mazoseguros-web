"use client";

import { useCallback, useEffect, useState } from "react";
import { listReminders } from "@/lib/soat";
import { SoatCard, RtmCard } from "@/components/admin/SoatPanel";

const RANGES = [
  [7, "7 días"],
  [30, "30 días"],
  [60, "60 días"],
  [365, "Todos"],
];

function groupLabel(days) {
  if (days < 0) return "⛔ Vencidos";
  if (days === 0) return "🔥 Hoy";
  if (days === 1) return "Mañana";
  if (days <= 7) return "Esta semana";
  if (days <= 30) return "Este mes";
  return "Más adelante";
}

// Vencimientos de SOAT y tecnomecánica en orden: lo que vence hoy primero
export default function RemindersPanel({ onOpenContact }) {
  const [rows, setRows] = useState(null);
  const [range, setRange] = useState(30);
  const [overdue, setOverdue] = useState(false);
  const [error, setError] = useState("");

  const refresh = useCallback(() => {
    listReminders({ maxDays: range, overdue })
      .then((r) => {
        setRows(r);
        setError("");
      })
      .catch((e) => setError(e.message));
  }, [range, overdue]);

  useEffect(() => {
    setRows(null);
    refresh();
  }, [refresh]);

  let last = null;
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        <button
          onClick={() => setOverdue(false)}
          className={`text-sm font-mono px-4 py-2 rounded border ${!overdue ? "border-accent text-accent" : "border-border text-muted"}`}
        >
          📅 Próximos
        </button>
        <button
          onClick={() => setOverdue(true)}
          className={`text-sm font-mono px-4 py-2 rounded border ${overdue ? "border-danger text-danger" : "border-border text-muted"}`}
        >
          ⛔ Vencidos
        </button>
        {!overdue && (
          <div className="flex items-center gap-1 ml-auto">
            <span className="text-xs font-mono text-muted mr-1">Hasta</span>
            {RANGES.map(([d, l]) => (
              <button
                key={d}
                onClick={() => setRange(d)}
                className={`text-xs font-mono px-3 py-1.5 rounded-full border ${range === d ? "border-accent text-accent" : "border-border text-muted"}`}
              >
                {l}
              </button>
            ))}
          </div>
        )}
      </div>

      {error && <p className="text-xs text-danger font-mono">{error}</p>}
      {rows === null && !error && <p className="text-sm text-muted font-mono">Cargando…</p>}
      {rows?.length === 0 && <p className="text-sm text-muted font-mono">No hay vencimientos en este rango.</p>}

      {rows?.map((r) => {
        const g = groupLabel(r.days_left);
        const header = g !== last;
        last = g;
        return (
          <div key={`${r.kind}-${r.id}`} className="space-y-2">
            {header && <h3 className="pt-2 font-display font-semibold text-sm uppercase tracking-wider text-muted">{g}</h3>}
            {r.kind === "rtm" ? (
              <RtmCard r={r} onOpenContact={onOpenContact} onChanged={refresh} />
            ) : (
              <SoatCard s={r} onOpenContact={onOpenContact} onChanged={refresh} />
            )}
          </div>
        );
      })}
    </div>
  );
}
