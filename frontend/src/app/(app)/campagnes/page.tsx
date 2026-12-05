"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Bot, Check, CircleX, Loader2, Megaphone, Plus, Rocket, Trash2, X } from "lucide-react";
import { useProfiles } from "@/components/AppShell";
import {
  api, type AgentStep, type Campaign, type CampaignPlan, type ContentType, type Language, type Platform,
} from "@/lib/api";
import { CONTENT_TYPES, LANGUAGES, OBJECTIVES, PLATFORMS, PLATFORM_DOT, ymd } from "@/lib/labels";

const TOOL_LABELS: Record<string, string> = {
  create_campaign: "Création de la campagne",
  retrieve_brand_context: "Recherche dans l'identité de marque",
  generate_post: "Génération et évaluation",
  create_visual: "Création du visuel",
  schedule_post: "Planification",
};

export default function CampagnesPage() {
  const { current } = useProfiles();
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [wizard, setWizard] = useState(false);

  const load = useCallback(async () => { if (current) setCampaigns(await api.campaigns(current.id)); }, [current]);
  useEffect(() => { load().catch(() => setCampaigns([])); }, [load]);
  if (!current) return null;

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl">Campagnes</h1>
          <p className="text-sand-600">Décrivez votre objectif : l&apos;agent IA construit et remplit le calendrier pour vous.</p>
        </div>
        {!wizard && <button className="btn-primary" onClick={() => setWizard(true)}><Bot className="h-4 w-4" /> Nouvelle campagne avec l&apos;agent</button>}
      </header>

      {wizard && <AgentWizard onClose={() => setWizard(false)} onDone={load} />}

      {campaigns.length === 0 && !wizard && (
        <div className="card flex flex-col items-center py-12 text-center text-sand-500">
          <Megaphone className="mb-3 h-8 w-8 text-maj-500" />
          Aucune campagne pour l&apos;instant.
        </div>
      )}
      <ul className="grid gap-4 md:grid-cols-2">
        {campaigns.map((c) => (
          <li key={c.id} className="card space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="font-semibold">{c.name}</h2>
                <p className="text-xs text-sand-500">
                  {OBJECTIVES[c.objective]}
                  {c.start_date && ` · du ${new Date(c.start_date).toLocaleDateString("fr-FR")}`}
                  {c.end_date && ` au ${new Date(c.end_date).toLocaleDateString("fr-FR")}`}
                </p>
              </div>
              <button aria-label={`Supprimer ${c.name}`} className="text-sand-400 hover:text-rose"
                onClick={async () => {
                  if (!confirm("Supprimer cette campagne ? (OK = supprimer aussi ses contenus)")) return;
                  await api.deleteCampaign(c.id, true); await load();
                }}><Trash2 className="h-4 w-4" /></button>
            </div>
            {c.description && <p className="line-clamp-2 text-sm text-sand-600">{c.description}</p>}
            <div>
              <div className="mb-1 flex justify-between text-xs text-sand-500">
                <span>{c.stats.total} publication(s)</span><span>{Math.round(c.stats.progress * 100)} % planifié/publié</span>
              </div>
              <div className="h-2 rounded-full bg-sand-100"><div className="h-2 rounded-full bg-maj-500" style={{ width: `${c.stats.progress * 100}%` }} /></div>
            </div>
            <div className="flex flex-wrap items-center gap-2 text-sm">
              {c.stats.avg_quality != null && <span className="chip bg-sand-100 text-sand-700">Qualité moy. {c.stats.avg_quality}/10</span>}
              <Link className="text-maj-600 hover:underline" href={`/contenus?campagne=${c.id}`}>Voir les contenus</Link>
              <span className="text-sand-300">·</span>
              <button className="text-maj-600 hover:underline" onClick={() => api.exportCsv({ campaign_id: c.id })}>Exporter</button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

function AgentWizard({ onClose, onDone }: { onClose: () => void; onDone: () => Promise<void> }) {
  const { current } = useProfiles();
  const tomorrow = new Date(); tomorrow.setDate(tomorrow.getDate() + 1);
  const [goal, setGoal] = useState("");
  const [start, setStart] = useState(ymd(tomorrow));
  const [days, setDays] = useState(14);
  const [platforms, setPlatforms] = useState<Platform[]>(["instagram", "facebook"]);
  const [perWeek, setPerWeek] = useState(4);
  const [language, setLanguage] = useState<Language>("fr");
  const [productId, setProductId] = useState("");
  const [withVisuals, setWithVisuals] = useState(true);
  const [plan, setPlan] = useState<CampaignPlan | null>(null);
  const [steps, setSteps] = useState<AgentStep[] | null>(null);
  const [campaign, setCampaign] = useState<Campaign | null>(null);
  const [busy, setBusy] = useState<"" | "plan" | "apply">("");
  const [error, setError] = useState("");
  if (!current) return null;

  const request = () => ({
    profile_id: current.id, goal, start_date: start, duration_days: days, platforms,
    posts_per_week: perWeek, language, product_id: productId ? Number(productId) : null,
  });

  async function makePlan(e: React.FormEvent) {
    e.preventDefault();
    setBusy("plan"); setError("");
    try { setPlan((await api.planCampaign(request())).plan); }
    catch (err) { setError((err as Error).message); }
    finally { setBusy(""); }
  }

  async function apply() {
    if (!plan) return;
    setBusy("apply"); setError("");
    try {
      const res = await api.applyPlan({ ...request(), plan, with_visuals: withVisuals });
      setSteps(res.steps); setCampaign(res.campaign);
      await onDone();
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(""); }
  }

  const updateItem = (i: number, patch: Partial<CampaignPlan["items"][number]>) =>
    setPlan((p) => p && { ...p, items: p.items.map((it, j) => (j === i ? { ...it, ...patch } : it)) });
  const dateOf = (offset: number) => { const d = new Date(`${start}T00:00:00`); d.setDate(d.getDate() + offset); return d; };

  return (
    <section className="card space-y-5 ring-2 ring-maj-100">
      <header className="flex items-center justify-between">
        <h2 className="flex items-center gap-2 text-lg font-semibold"><Bot className="h-5 w-5 text-maj-500" /> Agent planificateur</h2>
        <button aria-label="Fermer" className="text-sand-400 hover:text-sand-700" onClick={onClose}><X className="h-5 w-5" /></button>
      </header>

      <ol className="flex gap-2 text-xs">
        {["Objectif", "Plan à valider", "Exécution"].map((label, i) => {
          const step = steps ? 2 : plan ? 1 : 0;
          return <li key={label} className={`chip ${i <= step ? "bg-maj-500 text-white" : "bg-sand-100 text-sand-500"}`}>{i + 1}. {label}</li>;
        })}
      </ol>

      {!plan && (
        <form onSubmit={makePlan} className="grid gap-4 md:grid-cols-2">
          <div className="md:col-span-2">
            <label className="label" htmlFor="goal">Objectif de la campagne *</label>
            <textarea id="goal" required minLength={5} rows={2} className="input" value={goal} onChange={(e) => setGoal(e.target.value)}
              placeholder="Ex. Lancer notre nouvelle collection de tapis pour l'Aïd, avec une offre de livraison gratuite" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div><label className="label" htmlFor="start">Début</label>
              <input id="start" type="date" className="input" value={start} onChange={(e) => setStart(e.target.value)} /></div>
            <div><label className="label" htmlFor="days">Durée (jours)</label>
              <input id="days" type="number" min={3} max={60} className="input" value={days} onChange={(e) => setDays(Number(e.target.value))} /></div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div><label className="label" htmlFor="perweek">Publications / semaine</label>
              <input id="perweek" type="number" min={1} max={10} className="input" value={perWeek} onChange={(e) => setPerWeek(Number(e.target.value))} /></div>
            <div><label className="label" htmlFor="lang">Langue</label>
              <select id="lang" className="input" value={language} onChange={(e) => setLanguage(e.target.value as Language)}>
                {Object.entries(LANGUAGES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select></div>
          </div>
          <fieldset>
            <legend className="label">Plateformes</legend>
            <div className="flex flex-wrap gap-2">
              {(Object.keys(PLATFORMS) as Platform[]).map((p) => {
                const on = platforms.includes(p);
                return <button type="button" key={p} aria-pressed={on}
                  onClick={() => setPlatforms(on ? platforms.filter((x) => x !== p) : [...platforms, p])}
                  className={`chip border py-1 ${on ? "border-maj-500 bg-maj-50 text-maj-700" : "border-sand-300 text-sand-600"}`}>{PLATFORMS[p]}</button>;
              })}
            </div>
          </fieldset>
          <div><label className="label" htmlFor="prod">Produit mis en avant</label>
            <select id="prod" className="input" value={productId} onChange={(e) => setProductId(e.target.value)}>
              <option value="">— Toute la marque —</option>
              {current.products.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select></div>
          <div className="md:col-span-2">
            <button className="btn-primary" disabled={busy !== "" || platforms.length === 0}>
              {busy === "plan" ? <><Loader2 className="h-4 w-4 animate-spin" /> L&apos;agent construit le plan…</> : <><Bot className="h-4 w-4" /> Proposer un plan</>}
            </button>
          </div>
        </form>
      )}

      {plan && !steps && (
        <div className="space-y-3">
          <div>
            <input aria-label="Nom de la campagne" className="input font-semibold" value={plan.name} onChange={(e) => setPlan({ ...plan, name: e.target.value })} />
            {plan.summary && <p className="mt-2 text-sm text-sand-600">{plan.summary}</p>}
          </div>
          <div className="overflow-x-auto rounded-lg border border-sand-200">
            <table className="w-full min-w-[720px] text-sm">
              <thead className="bg-sand-50 text-left text-xs text-sand-500">
                <tr><th className="p-2">Date</th><th className="p-2">Heure</th><th className="p-2">Plateforme</th><th className="p-2">Type</th><th className="p-2">Thème et angle</th><th /></tr>
              </thead>
              <tbody className="divide-y divide-sand-100">
                {plan.items.map((it, i) => (
                  <tr key={i} className="align-top">
                    <td className="whitespace-nowrap p-2 text-sand-700">{dateOf(it.day_offset).toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", month: "short" })}</td>
                    <td className="p-2"><input aria-label="Heure" type="time" className="input w-24 px-2 py-1" value={it.time} onChange={(e) => updateItem(i, { time: e.target.value })} /></td>
                    <td className="p-2">
                      <select aria-label="Plateforme" className="input w-32 px-2 py-1" value={it.platform} onChange={(e) => updateItem(i, { platform: e.target.value as Platform })}>
                        {Object.entries(PLATFORMS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                      </select>
                      <span className={`ml-1 inline-block h-2 w-2 rounded-full ${PLATFORM_DOT[it.platform]}`} />
                    </td>
                    <td className="p-2">
                      <select aria-label="Type" className="input w-36 px-2 py-1" value={it.content_type} onChange={(e) => updateItem(i, { content_type: e.target.value as ContentType })}>
                        {Object.entries(CONTENT_TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                      </select>
                    </td>
                    <td className="p-2">
                      <input aria-label="Thème" className="input px-2 py-1 font-medium" value={it.theme} onChange={(e) => updateItem(i, { theme: e.target.value })} />
                      <input aria-label="Angle" className="input mt-1 px-2 py-1 text-xs" value={it.angle} onChange={(e) => updateItem(i, { angle: e.target.value })} />
                    </td>
                    <td className="p-2">
                      <button aria-label="Retirer" className="text-sand-400 hover:text-rose" onClick={() => setPlan({ ...plan, items: plan.items.filter((_, j) => j !== i) })}><Trash2 className="h-4 w-4" /></button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" className="accent-maj-500" checked={withVisuals} onChange={(e) => setWithVisuals(e.target.checked)} /> Créer aussi un visuel pour chaque publication
          </label>
          <div className="flex flex-wrap gap-2">
            <button className="btn-primary" disabled={busy !== "" || plan.items.length === 0} onClick={apply}>
              {busy === "apply"
                ? <><Loader2 className="h-4 w-4 animate-spin" /> L&apos;agent génère {plan.items.length} publications…</>
                : <><Rocket className="h-4 w-4" /> Valider et lancer l&apos;agent ({plan.items.length} publications)</>}
            </button>
            <button className="btn-ghost" disabled={busy !== ""} onClick={() => setPlan(null)}>Modifier l&apos;objectif</button>
            <button className="btn-ghost" disabled={busy !== ""} onClick={() => updateDummy(setPlan, plan)}><Plus className="h-4 w-4" /> Ajouter une ligne</button>
          </div>
        </div>
      )}

      {steps && (
        <div className="space-y-3">
          <ol className="max-h-80 space-y-1 overflow-y-auto rounded-lg bg-sand-50 p-3 font-mono text-xs">
            {steps.map((s, i) => (
              <li key={i} className="flex gap-2">
                {s.ok ? <Check className="h-3.5 w-3.5 shrink-0 text-mint" /> : <CircleX className="h-3.5 w-3.5 shrink-0 text-rose" />}
                <span className="shrink-0 text-sand-500">{TOOL_LABELS[s.tool] ?? s.tool}</span>
                <span className="text-sand-800">{s.detail}</span>
                {s.ms != null && <span className="ml-auto shrink-0 text-sand-400">{(s.ms / 1000).toFixed(1)} s</span>}
              </li>
            ))}
          </ol>
          {campaign && (
            <div className="flex flex-wrap gap-2">
              <Link href="/calendrier" className="btn-primary">Voir dans le calendrier</Link>
              <Link href={`/contenus?campagne=${campaign.id}`} className="btn-ghost">Relire les contenus</Link>
              <button className="btn-ghost" onClick={onClose}>Fermer</button>
            </div>
          )}
        </div>
      )}
      {error && <p role="alert" className="rounded-[9px] border border-rose/30 bg-rose/5 px-3 py-2 text-sm text-rose">{error}</p>}
    </section>
  );
}

function updateDummy(setPlan: (p: CampaignPlan) => void, plan: CampaignPlan) {
  const last = plan.items[plan.items.length - 1];
  setPlan({ ...plan, items: [...plan.items, {
    day_offset: last ? last.day_offset + 1 : 0, time: "19:00", platform: last?.platform ?? "instagram",
    content_type: "post", objective: "engagement", theme: "Nouvelle publication", angle: "",
  }] });
}
