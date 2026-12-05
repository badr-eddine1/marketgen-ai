"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, Download, GripVertical } from "lucide-react";
import { useProfiles } from "@/components/AppShell";
import { api, type Content, type Platform } from "@/lib/api";
import { PLATFORMS, PLATFORM_DOT, STATUS_STYLE, STATUSES, toLocalIso, ymd } from "@/lib/labels";

const DAY_NAMES = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"];

/** Carte déplaçable. Définie hors du composant de page : sinon elle serait recréée à chaque
 *  survol et le navigateur perdrait l'élément en cours de glissement. */
function Card({ c, dragging, onStart, onEnd }: {
  c: Content; dragging: boolean; onStart: (id: number) => void; onEnd: () => void;
}) {
  return (
    <div draggable onDragStart={(e) => { e.dataTransfer.setData("text/plain", String(c.id)); e.dataTransfer.effectAllowed = "move"; onStart(c.id); }}
      onDragEnd={onEnd}
      className={`group flex cursor-grab items-start gap-1 rounded-md border border-sand-200 bg-white p-1.5 text-xs shadow-sm active:cursor-grabbing ${dragging ? "opacity-40" : ""}`}>
      <span className={`mt-1 h-2 w-2 shrink-0 rounded-full ${PLATFORM_DOT[c.platform]}`} title={PLATFORMS[c.platform]} />
      <Link href={`/contenus?id=${c.id}`} className="min-w-0 flex-1" draggable={false}>
        {c.scheduled_at && <span className="font-medium tabular-nums">{new Date(c.scheduled_at).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })} </span>}
        <span className="line-clamp-2 text-sand-700">{c.body.hook || c.body.text}</span>
      </Link>
    </div>
  );
}

/** Calendrier éditorial (F-30 à F-33) : vue mensuelle, glisser-déposer pour planifier. */
export default function CalendrierPage() {
  const { current } = useProfiles();
  const [month, setMonth] = useState(() => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), 1); });
  const [items, setItems] = useState<Content[]>([]);
  const [platform, setPlatform] = useState<Platform | "">("");
  const [dragId, setDragId] = useState<number | null>(null);
  const [overDay, setOverDay] = useState<string | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    if (!current) return;
    setItems(await api.contents({ profile_id: current.id, platform }));
  }, [current, platform]);
  useEffect(() => { load().catch((e) => setError(e.message)); }, [load]);

  // Grille de 6 semaines commençant un lundi
  const days = useMemo(() => {
    const first = new Date(month);
    const offset = (first.getDay() + 6) % 7;
    first.setDate(first.getDate() - offset);
    return Array.from({ length: 42 }, (_, i) => { const d = new Date(first); d.setDate(first.getDate() + i); return d; });
  }, [month]);

  const byDay = useMemo(() => {
    const map: Record<string, Content[]> = {};
    for (const c of items) {
      if (!c.scheduled_at) continue;
      const key = ymd(new Date(c.scheduled_at));
      (map[key] ??= []).push(c);
    }
    Object.values(map).forEach((l) => l.sort((a, b) => a.scheduled_at!.localeCompare(b.scheduled_at!)));
    return map;
  }, [items]);
  const unscheduled = items.filter((c) => !c.scheduled_at && c.status !== "publie");
  const today = ymd(new Date());

  async function drop(day: Date, idFromEvent?: number) {
    const content = items.find((c) => c.id === (dragId ?? idFromEvent));
    setDragId(null); setOverDay(null);
    if (!content) return;
    const prev = content.scheduled_at ? new Date(content.scheduled_at) : null;
    const target = new Date(day);
    target.setHours(prev?.getHours() ?? 19, prev?.getMinutes() ?? 0, 0, 0);
    const iso = toLocalIso(target);
    setItems((list) => list.map((c) => c.id === content.id ? { ...c, scheduled_at: iso, status: c.status === "publie" ? c.status : "planifie" } : c));
    try {
      await api.updateContent(content.id, { scheduled_at: iso, ...(content.status === "publie" ? {} : { status: "planifie" }) });
    } catch (err) { setError((err as Error).message); }
    await load();
  }

  const endDrag = () => { setDragId(null); setOverDay(null); };

  if (!current) return null;
  const monthLabel = month.toLocaleDateString("fr-FR", { month: "long", year: "numeric" });

  return (
    <div className="mx-auto max-w-7xl space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <h1 className="font-display text-3xl capitalize">{monthLabel}</h1>
          <button aria-label="Mois précédent" className="btn-ghost px-2" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))}><ChevronLeft className="h-4 w-4" /></button>
          <button aria-label="Mois suivant" className="btn-ghost px-2" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))}><ChevronRight className="h-4 w-4" /></button>
          <button className="btn-ghost" onClick={() => { const d = new Date(); setMonth(new Date(d.getFullYear(), d.getMonth(), 1)); }}>Aujourd&apos;hui</button>
        </div>
        <div className="flex flex-wrap gap-2">
          <select aria-label="Filtrer par plateforme" className="input w-auto" value={platform} onChange={(e) => setPlatform(e.target.value as Platform | "")}>
            <option value="">Toutes les plateformes</option>
            {Object.entries(PLATFORMS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <button className="btn-ghost" onClick={() => api.exportCsv({ profile_id: current.id })}><Download className="h-4 w-4" /> Export CSV</button>
        </div>
      </header>
      {error && <p role="alert" className="text-sm text-rose">{error}</p>}

      <div className="grid gap-4 xl:grid-cols-[1fr_250px]">
        <div className="overflow-x-auto">
          <div className="grid min-w-[760px] grid-cols-7 overflow-hidden rounded-xl border border-sand-200 bg-sand-200 gap-px">
            {DAY_NAMES.map((d) => <div key={d} className="bg-sand-50 px-2 py-1.5 text-xs font-medium text-sand-500">{d}</div>)}
            {days.map((d) => {
              const key = ymd(d);
              const inMonth = d.getMonth() === month.getMonth();
              const list = byDay[key] ?? [];
              return (
                <div key={key}
                  onDragOver={(e) => { e.preventDefault(); e.dataTransfer.dropEffect = "move"; if (overDay !== key) setOverDay(key); }}
                  onDragLeave={() => setOverDay((o) => (o === key ? null : o))}
                  onDrop={(e) => { e.preventDefault(); drop(d, Number(e.dataTransfer.getData("text/plain")) || undefined); }}
                  className={`min-h-28 space-y-1 p-1.5 transition ${inMonth ? "bg-white" : "bg-sand-50"} ${overDay === key ? "bg-maj-50 ring-2 ring-inset ring-maj-500" : ""}`}>
                  <div className={`text-xs ${key === today ? "inline-flex h-5 w-5 items-center justify-center rounded-full bg-maj-500 font-semibold text-white" : inMonth ? "text-sand-700" : "text-sand-400"}`}>
                    {d.getDate()}
                  </div>
                  {list.slice(0, 4).map((c) => <Card key={c.id} c={c} dragging={dragId === c.id} onStart={setDragId} onEnd={endDrag} />)}
                  {list.length > 4 && <p className="text-[11px] text-sand-500">+ {list.length - 4} autre(s)</p>}
                </div>
              );
            })}
          </div>
        </div>

        <aside className="card h-fit space-y-3 p-4">
          <div>
            <h2 className="font-semibold">À planifier</h2>
            <p className="text-xs text-sand-500">Glissez un contenu sur un jour du calendrier (19 h par défaut).</p>
          </div>
          {unscheduled.length === 0
            ? <p className="text-sm text-sand-500">Tous vos contenus sont planifiés. <Link href="/generer" className="text-maj-600 hover:underline">En créer un</Link></p>
            : <div className="max-h-[60vh] space-y-1.5 overflow-y-auto">{unscheduled.map((c) => (
              <div key={c.id} className="flex items-center gap-1"><GripVertical className="h-3.5 w-3.5 shrink-0 text-sand-300" /><div className="flex-1"><Card c={c} dragging={dragId === c.id} onStart={setDragId} onEnd={endDrag} /></div></div>
            ))}</div>}
          <div className="flex flex-wrap gap-1.5 border-t border-sand-100 pt-3">
            {(["brouillon", "pret", "planifie", "publie"] as const).map((s) => (
              <span key={s} className={`chip ${STATUS_STYLE[s]}`}>{STATUSES[s]} : {items.filter((c) => c.status === s).length}</span>
            ))}
          </div>
        </aside>
      </div>
    </div>
  );
}
