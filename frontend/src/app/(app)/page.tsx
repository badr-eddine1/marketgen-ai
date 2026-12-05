"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Bot } from "lucide-react";
import { useProfiles } from "@/components/AppShell";
import { ScoreRing, SignalBars } from "@/components/Insights";
import { Khatam, ZelligePattern } from "@/components/Khatam";
import { api, mediaUrl, type Campaign, type Content, type Stats } from "@/lib/api";
import { PLATFORMS, PLATFORM_DOT, STATUSES, STATUS_STYLE, ymd } from "@/lib/labels";

const DAY = ["dim", "lun", "mar", "mer", "jeu", "ven", "sam"];

export default function DashboardPage() {
  const { current } = useProfiles();
  const [stats, setStats] = useState<Stats | null>(null);
  const [scheduled, setScheduled] = useState<Content[]>([]);
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);

  useEffect(() => {
    if (!current) return;
    api.stats(current.id).then(setStats).catch(() => setStats(null));
    api.campaigns(current.id).then(setCampaigns).catch(() => setCampaigns([]));
    api.contents({ profile_id: current.id, status: "planifie", scheduled_from: `${ymd(new Date())}T00:00:00` })
      .then((list) => setScheduled(list.sort((a, b) => (a.scheduled_at ?? "").localeCompare(b.scheduled_at ?? ""))))
      .catch(() => setScheduled([]));
  }, [current]);

  // Les 7 prochains jours, avec leurs publications
  const week = useMemo(() => Array.from({ length: 7 }, (_, i) => {
    const d = new Date(); d.setDate(d.getDate() + i);
    const key = ymd(d);
    return { d, key, items: scheduled.filter((c) => c.scheduled_at && ymd(new Date(c.scheduled_at)) === key) };
  }), [scheduled]);

  if (!current) return null;
  const s = stats?.by_status ?? {};
  const weekCount = week.reduce((n, w) => n + w.items.length, 0);
  const active = campaigns.filter((c) => c.status !== "terminee").slice(0, 3);

  return (
    <div className="mx-auto max-w-6xl space-y-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[2.4rem] font-semibold leading-none">{current.name}</h1>
          <p className="mt-2 text-sand-600">
            {weekCount === 0
              ? "Rien n'est prévu dans les 7 prochains jours."
              : `${weekCount} publication${weekCount > 1 ? "s" : ""} prévue${weekCount > 1 ? "s" : ""} dans les 7 prochains jours.`}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link href="/campagnes" className="btn-ghost"><Bot className="h-4 w-4" /> Campagne avec l&apos;agent</Link>
          <Link href="/generer" className="btn-primary">
            <Khatam size={16} className="khatam-spin text-white" center="var(--color-maj-500)" /> Nouveau contenu
          </Link>
        </div>
      </header>

      {/* Frise de la semaine : l'élément central du tableau de bord */}
      <section aria-label="Les 7 prochains jours" className="relative overflow-hidden rounded-[18px] bg-ink p-3 text-white sm:p-5">
        <ZelligePattern id="week-zellige" className="pointer-events-none absolute inset-0 text-maj-500 opacity-25" />
        <div className="relative grid grid-cols-7 gap-1.5 sm:gap-2.5">
          {week.map(({ d, key, items }, i) => (
            <Link key={key} href="/calendrier"
              className={`flex min-h-36 min-w-0 flex-col rounded-[11px] p-1.5 transition-colors sm:p-2.5 ${i === 0 ? "bg-white text-ink" : "bg-ink/70 ring-1 ring-white/10 hover:bg-ink/50"}`}>
              <span className={`truncate text-xs ${i === 0 ? "text-maj-500" : "text-maj-200"}`}>{i === 0 ? "aujourd'hui" : DAY[d.getDay()]}</span>
              <span className="font-display text-2xl font-semibold leading-tight">{d.getDate()}</span>
              <span className="mt-auto space-y-1">
                {items.slice(0, 3).map((c) => (
                  <span key={c.id} className={`flex items-center gap-1.5 rounded-md px-1.5 py-1 text-[11px] ${i === 0 ? "bg-sand-100" : "bg-white/10"}`}>
                    <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${PLATFORM_DOT[c.platform]} ring-1 ring-white/60`} />
                    <span className="truncate">{new Date(c.scheduled_at!).getHours()} h<span className="hidden lg:inline">, {PLATFORMS[c.platform]}</span></span>
                  </span>
                ))}
                {items.length > 3 && <span className="block text-[11px] opacity-70">+{items.length - 3}</span>}
              </span>
            </Link>
          ))}
        </div>
      </section>

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-[1.6fr_1fr] [&>*]:min-w-0">
        <section>
          <div className="mb-3 flex items-baseline justify-between">
            <h2 className="text-xl font-semibold">À publier ensuite</h2>
            <Link href="/calendrier" className="text-sm text-maj-500 hover:underline">Ouvrir le calendrier</Link>
          </div>
          {scheduled.length === 0 ? (
            <p className="rounded-[14px] border border-dashed border-sand-300 p-6 text-sm text-sand-600">
              Planifiez un contenu depuis le calendrier ou laissez l&apos;agent préparer une campagne.
            </p>
          ) : (
            <ul className="divide-y divide-sand-200 rounded-[14px] border border-sand-200 bg-white">
              {scheduled.slice(0, 6).map((c) => (
                <li key={c.id}>
                  <Link href={`/contenus?id=${c.id}`} className="flex items-center gap-3 px-3 py-2.5 text-sm transition-colors hover:bg-sand-50">
                    {c.image_url
                      // eslint-disable-next-line @next/next/no-img-element
                      ? <img src={mediaUrl(c.image_url)} alt="" className="h-11 w-11 shrink-0 rounded-[8px] object-cover" />
                      : <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-[8px] bg-sand-100"><span className={`h-2.5 w-2.5 rounded-full ${PLATFORM_DOT[c.platform]}`} /></span>}
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-medium">{c.body.hook || c.body.text}</span>
                      <span className="text-xs text-sand-500">
                        {PLATFORMS[c.platform]}, {new Date(c.scheduled_at!).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" })}
                      </span>
                    </span>
                    <SignalBars level={c.engagement_pred} className="hidden sm:inline-flex" />
                    <ScoreRing score={c.quality_score} size={30} />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="space-y-4">
          <h2 className="text-xl font-semibold">Campagnes en cours</h2>
          {active.length === 0 ? (
            <p className="text-sm text-sand-600">Aucune pour l&apos;instant. <Link href="/campagnes" className="text-maj-500 hover:underline">Lancer l&apos;agent</Link></p>
          ) : (
            <ul className="space-y-4">
              {active.map((c) => (
                <li key={c.id}>
                  <div className="mb-1.5 flex items-baseline justify-between gap-2 text-sm">
                    <Link href={`/contenus?campagne=${c.id}`} className="truncate font-medium hover:text-maj-500">{c.name}</Link>
                    <span className="shrink-0 tabular-nums text-sand-500">{c.stats.total} posts</span>
                  </div>
                  <Progress value={c.stats.progress} />
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {/* Chiffres clés : une seule bande à cellules, pas de cartes identiques */}
      <section aria-label="Chiffres clés" className="grid gap-px overflow-hidden rounded-[14px] border border-sand-200 bg-sand-200 sm:grid-cols-2 lg:grid-cols-4">
        <Figure label="Contenus créés" value={stats?.total ?? 0}>
          <div className="mt-3 flex flex-wrap gap-1.5">
            {(["brouillon", "pret", "planifie", "publie"] as const).map((k) => (
              <span key={k} className={`chip ${STATUS_STYLE[k]}`}>{STATUSES[k]} {s[k] ?? 0}</span>
            ))}
          </div>
        </Figure>
        <Figure label="Qualité moyenne" value={stats?.avg_quality != null ? stats.avg_quality.toFixed(1) : "—"} unit=" /10">
          <Bars data={stats?.by_platform ?? {}} labels={PLATFORMS} />
        </Figure>
        <Figure label="Engagement prédit élevé" value={stats?.by_engagement?.eleve ?? 0} unit={` sur ${stats?.total ?? 0}`}>
          <Bars data={stats?.by_engagement ?? {}} labels={{ eleve: "Élevé", moyen: "Moyen", faible: "Faible" }} />
        </Figure>
        <Figure label="Générations aujourd'hui" value={stats?.generations_today ?? 0} unit={` / ${stats?.daily_limit ?? "—"}`}>
          <dl className="mt-3 space-y-1 text-xs">
            <Row label="Réussite" value={stats?.success_rate != null ? `${Math.round(stats.success_rate * 100)} %` : "—"} />
            <Row label="Temps moyen" value={stats?.avg_latency_ms ? `${(stats.avg_latency_ms / 1000).toFixed(1)} s` : "—"} />
            <Row label="Retouchés par vous" value={stats ? `${Math.round(stats.edit_rate * 100)} %` : "—"} />
          </dl>
        </Figure>
      </section>
    </div>
  );
}

function Figure({ label, value, unit, children }: { label: string; value: number | string; unit?: string; children?: React.ReactNode }) {
  return (
    <div className="bg-white p-5">
      <p className="text-sm text-sand-600">{label}</p>
      <p className="mt-1 font-display text-3xl font-semibold tabular-nums">
        {value}{unit && <span className="text-base font-normal text-sand-500">{unit}</span>}
      </p>
      {children}
    </div>
  );
}

function Progress({ value }: { value: number }) {
  return (
    <div className="flex items-center gap-2">
      <div className="h-2 flex-1 overflow-hidden rounded-full bg-sand-200">
        <div className="h-2 rounded-full bg-maj-500" style={{ width: `${value * 100}%` }} />
      </div>
      <span className="w-9 text-right text-xs tabular-nums text-sand-600">{Math.round(value * 100)} %</span>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return <div className="flex justify-between gap-2"><dt className="text-sand-600">{label}</dt><dd className="font-medium tabular-nums">{value}</dd></div>;
}

function Bars({ data, labels }: { data: Record<string, number>; labels: Record<string, string> }) {
  const max = Math.max(1, ...Object.values(data));
  return (
    <ul className="mt-3 space-y-1.5">
      {Object.entries(labels).map(([k, label]) => (
        <li key={k} className="grid grid-cols-[4.5rem_1fr_1.5rem] items-center gap-2 text-xs">
          <span className="text-sand-600">{label}</span>
          <span className="h-1.5 rounded-full bg-sand-100">
            <span className="block h-1.5 rounded-full bg-maj-500" style={{ width: `${((data[k] ?? 0) / max) * 100}%` }} />
          </span>
          <span className="text-right tabular-nums">{data[k] ?? 0}</span>
        </li>
      ))}
    </ul>
  );
}
