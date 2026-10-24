"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Wand2 } from "lucide-react";
import { useProfiles } from "@/components/AppShell";
import { api, type Content, type Stats } from "@/lib/api";
import { PLATFORMS, STATUSES, STATUS_STYLE } from "@/lib/labels";

export default function DashboardPage() {
  const { current } = useProfiles();
  const [stats, setStats] = useState<Stats | null>(null);
  const [upcoming, setUpcoming] = useState<Content[]>([]);

  useEffect(() => {
    if (!current) return;
    api.stats().then(setStats).catch(() => setStats(null));
    api.contents({ profile_id: current.id, status: "planifie", scheduled_from: new Date().toISOString() })
      .then((list) => setUpcoming(
        list.sort((a, b) => (a.scheduled_at ?? "").localeCompare(b.scheduled_at ?? "")).slice(0, 5)))
      .catch(() => setUpcoming([]));
  }, [current]);

  if (!current) return null;
  const s = stats?.by_status ?? {};

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-sm text-stone-500">Tableau de bord</p>
          <h1 className="font-display text-3xl">{current.name}</h1>
        </div>
        <Link href="/generer" className="btn-primary"><Wand2 className="h-4 w-4" /> Nouveau contenu</Link>
      </header>

      <section className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Tile label="Contenus créés" value={stats?.total ?? 0} />
        <Tile label="Prêts" value={s.pret ?? 0} />
        <Tile label="Planifiés" value={s.planifie ?? 0} />
        <Tile label="Générations IA" value={stats?.generations ?? 0} />
      </section>

      <div className="grid gap-6 md:grid-cols-2">
        <section className="card">
          <h2 className="mb-3 font-semibold">Prochaines publications</h2>
          {upcoming.length === 0 ? (
            <p className="text-sm text-stone-500">Rien de planifié. Planifiez un contenu depuis « Mes contenus ».</p>
          ) : (
            <ul className="divide-y divide-stone-100">
              {upcoming.map((c) => (
                <li key={c.id} className="flex items-center justify-between gap-3 py-2 text-sm">
                  <span className="truncate">{c.body.hook || c.body.text}</span>
                  <span className="shrink-0 text-stone-500">
                    {PLATFORMS[c.platform]} · {new Date(c.scheduled_at!).toLocaleDateString("fr-FR", { day: "numeric", month: "short" })}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="card">
          <h2 className="mb-3 font-semibold">Répartition</h2>
          <Bars title="Par plateforme" data={stats?.by_platform ?? {}} labels={PLATFORMS} />
          <div className="mt-4 flex flex-wrap gap-2">
            {Object.entries(STATUSES).map(([k, v]) => (
              <span key={k} className={`chip ${STATUS_STYLE[k as keyof typeof STATUS_STYLE]}`}>{v} : {s[k] ?? 0}</span>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}

function Tile({ label, value }: { label: string; value: number }) {
  return (
    <div className="card">
      <p className="text-sm text-stone-500">{label}</p>
      <p className="mt-1 text-3xl font-semibold tabular-nums">{value}</p>
    </div>
  );
}

function Bars({ title, data, labels }: { title: string; data: Record<string, number>; labels: Record<string, string> }) {
  const max = Math.max(1, ...Object.values(data));
  return (
    <div>
      <p className="mb-2 text-xs uppercase tracking-wide text-stone-500">{title}</p>
      <ul className="space-y-2">
        {Object.entries(labels).map(([k, label]) => (
          <li key={k} className="grid grid-cols-[5.5rem_1fr_2rem] items-center gap-2 text-sm">
            <span className="text-stone-600">{label}</span>
            <span className="h-2 rounded-full bg-stone-100">
              <span className="block h-2 rounded-full bg-clay-500" style={{ width: `${((data[k] ?? 0) / max) * 100}%` }} />
            </span>
            <span className="text-right tabular-nums">{data[k] ?? 0}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
