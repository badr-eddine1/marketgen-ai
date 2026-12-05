"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import { Download, Gauge, ImageIcon, RefreshCw, Star, Trash2 } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useProfiles } from "@/components/AppShell";
import ContentPreview from "@/components/ContentPreview";
import { EngagementPanel, ScorePanel, ScoreRing, SignalBars } from "@/components/Insights";
import { api, mediaUrl, type Content, type ContentBody, type ContentStatus, type Platform } from "@/lib/api";
import { CONTENT_TYPES, PLATFORMS, RTL_LANGS, STATUSES, STATUS_STYLE, toLocalIso, ymd } from "@/lib/labels";

export default function ContenusPage() {
  return <Suspense><ContenusList /></Suspense>;
}

function ContenusList() {
  const { current } = useProfiles();
  const params = useSearchParams();
  const campaignId = params.get("campagne") ? Number(params.get("campagne")) : undefined;
  const [items, setItems] = useState<Content[]>([]);
  const [platform, setPlatform] = useState<Platform | "">("");
  const [status, setStatus] = useState<ContentStatus | "">("");
  const [openId, setOpenId] = useState<number | null>(params.get("id") ? Number(params.get("id")) : null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    if (!current) return;
    setItems(await api.contents({ profile_id: current.id, platform, status, campaign_id: campaignId }));
    setLoading(false);
  }, [current, platform, status, campaignId]);

  useEffect(() => { load(); }, [load]);

  if (!current) return null;

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl">Mes contenus</h1>
          {campaignId && <p className="text-sm text-sand-500">Filtrés sur une campagne · <a href="/contenus" className="text-maj-600 hover:underline">tout afficher</a></p>}
        </div>
        <div className="flex flex-wrap gap-2">
          <button className="btn-ghost" onClick={() => api.exportCsv({ profile_id: current.id, campaign_id: campaignId })}>
            <Download className="h-4 w-4" /> Export CSV
          </button>
          <select aria-label="Filtrer par plateforme" className="input w-auto" value={platform}
            onChange={(e) => setPlatform(e.target.value as Platform | "")}>
            <option value="">Toutes les plateformes</option>
            {Object.entries(PLATFORMS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <select aria-label="Filtrer par statut" className="input w-auto" value={status}
            onChange={(e) => setStatus(e.target.value as ContentStatus | "")}>
            <option value="">Tous les statuts</option>
            {Object.entries(STATUSES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
      </header>

      {!loading && items.length === 0 && (
        <p className="card text-center text-sand-500">Aucun contenu pour l&apos;instant. Générez-en depuis l&apos;onglet « Générer ».</p>
      )}

      <ul className="space-y-3">
        {items.map((c) => (
          <li key={c.id} className="card p-0">
            <button className="flex w-full items-center gap-3 p-4 text-left" aria-expanded={openId === c.id}
              onClick={() => setOpenId(openId === c.id ? null : c.id)}>
              {c.image_url
                // eslint-disable-next-line @next/next/no-img-element
                ? <img src={mediaUrl(c.image_url)} alt="" className="h-12 w-12 shrink-0 rounded object-cover" />
                : <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded bg-sand-100"><ImageIcon className="h-4 w-4 text-sand-300" /></span>}
              {c.is_favorite && <Star className="h-4 w-4 shrink-0 fill-saffron text-saffron" />}
              <span className="min-w-0 flex-1">
                <span dir={RTL_LANGS.includes(c.language) ? "rtl" : "ltr"} className="block truncate font-medium">
                  {c.body.hook || c.body.text}
                </span>
                <span className="text-xs text-sand-500">
                  {CONTENT_TYPES[c.type]} · {PLATFORMS[c.platform]}
                  {c.scheduled_at && ` · ${new Date(c.scheduled_at).toLocaleString("fr-FR", { dateStyle: "medium", timeStyle: "short" })}`}
                </span>
              </span>
              <span className="hidden items-center gap-3 sm:flex">
                <SignalBars level={c.engagement_pred} />
                <ScoreRing score={c.quality_score} size={30} />
              </span>
              <span className={`chip ${STATUS_STYLE[c.status]}`}>{STATUSES[c.status]}</span>
            </button>
            {openId === c.id && <Editor content={c} brand={current.name} onChange={load} />}
          </li>
        ))}
      </ul>
    </div>
  );
}

function toLocalInput(iso: string | null) {
  if (!iso) return "";
  const d = new Date(iso);
  return `${ymd(d)}T${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

function Editor({ content, brand, onChange }: { content: Content; brand: string; onChange: () => Promise<void> }) {
  const [body, setBody] = useState<ContentBody>(content.body);
  const [tags, setTags] = useState(content.body.hashtags.join(" "));
  const [when, setWhen] = useState(toLocalInput(content.scheduled_at));
  const [instruction, setInstruction] = useState("");
  const [proposals, setProposals] = useState<ContentBody[]>([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const rtl = RTL_LANGS.includes(content.language);
  const draft: ContentBody = { ...body, hashtags: tags.split(/\s+/).filter(Boolean) };

  async function act(fn: () => Promise<unknown>, ok: string) {
    setBusy(true); setError(""); setMsg("");
    try { await fn(); setMsg(ok); await onChange(); } catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }

  async function regenerate() {
    setBusy(true); setError("");
    try { setProposals((await api.regenerate(content.id, instruction)).variants.map((v) => v.body)); }
    catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }

  return (
    <div className="grid gap-5 border-t border-sand-100 p-4 lg:grid-cols-2">
      <div className="space-y-3">
        <div>
          <label className="label" htmlFor={`text-${content.id}`}>Texte</label>
          <textarea id={`text-${content.id}`} dir={rtl ? "rtl" : "ltr"} rows={7} className="input"
            value={body.text} onChange={(e) => setBody({ ...body, text: e.target.value })} />
        </div>
        <div>
          <label className="label" htmlFor={`cta-${content.id}`}>Appel à l&apos;action</label>
          <input id={`cta-${content.id}`} dir={rtl ? "rtl" : "ltr"} className="input" value={body.cta}
            onChange={(e) => setBody({ ...body, cta: e.target.value })} />
        </div>
        <div>
          <label className="label" htmlFor={`tags-${content.id}`}>Hashtags</label>
          <input id={`tags-${content.id}`} className="input" value={tags} onChange={(e) => setTags(e.target.value)} />
        </div>
        <div className="flex flex-wrap gap-2">
          <button className="btn-primary" disabled={busy}
            onClick={() => act(() => api.updateContent(content.id, { body: draft }), "Modifications enregistrées.")}>
            Enregistrer
          </button>
          <button className="btn-ghost" disabled={busy}
            onClick={() => act(() => api.updateContent(content.id, { is_favorite: !content.is_favorite }), "")}>
            <Star className="h-4 w-4" /> {content.is_favorite ? "Retirer des favoris" : "Favori"}
          </button>
          <button className="btn-ghost" disabled={busy}
            onClick={() => act(() => api.evaluateContent(content.id), "Contenu réévalué.")}>
            <Gauge className="h-4 w-4" /> Réévaluer
          </button>
          <button className="btn-ghost" disabled={busy}
            onClick={() => act(() => api.newVisual(content.id), "Nouveau visuel créé.")}>
            <ImageIcon className="h-4 w-4" /> {content.image_url ? "Nouveau visuel" : "Créer le visuel"}
          </button>
          <button className="btn-ghost text-rose" disabled={busy}
            onClick={() => confirm("Supprimer ce contenu ?") && act(() => api.deleteContent(content.id), "")}>
            <Trash2 className="h-4 w-4" /> Supprimer
          </button>
        </div>

        <div className="grid gap-2 rounded-lg bg-sand-50 p-3 sm:grid-cols-[1fr_auto_auto]">
          <div className="sm:col-span-3 text-sm font-medium">Planification</div>
          <input type="datetime-local" aria-label="Date de publication" className="input" value={when}
            onChange={(e) => setWhen(e.target.value)} />
          <select aria-label="Statut" className="input w-auto" value={content.status}
            onChange={(e) => act(() => api.updateContent(content.id, { status: e.target.value as ContentStatus }), "Statut mis à jour.")}>
            {Object.entries(STATUSES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <button className="btn-ghost" disabled={busy || !when}
            onClick={() => act(() => api.updateContent(content.id, { scheduled_at: toLocalIso(new Date(when)) }), "Publication planifiée.")}>
            Planifier
          </button>
        </div>

        <div className="space-y-2 rounded-lg bg-maj-50 p-3">
          <label className="text-sm font-medium" htmlFor={`regen-${content.id}`}>Réécrire avec l&apos;IA</label>
          <div className="flex gap-2">
            <input id={`regen-${content.id}`} className="input" placeholder="Plus court, plus drôle, ajouter l'adresse…"
              value={instruction} onChange={(e) => setInstruction(e.target.value)} />
            <button className="btn-primary" disabled={busy || !instruction.trim()} onClick={regenerate}>
              <RefreshCw className={`h-4 w-4 ${busy ? "animate-spin" : ""}`} /> Réécrire
            </button>
          </div>
          {proposals.map((p, i) => (
            <div key={i} className="rounded-lg border border-maj-100 bg-white p-3 text-sm">
              <p dir={rtl ? "rtl" : "ltr"} className="whitespace-pre-wrap">{p.text}</p>
              <button className="mt-2 text-sm font-medium text-maj-600 hover:underline" onClick={() => {
                setBody(p); setTags(p.hashtags.join(" ")); setProposals([]);
                setMsg("Proposition chargée : vérifiez puis cliquez sur Enregistrer.");
              }}>Utiliser cette proposition</button>
            </div>
          ))}
        </div>

        {msg && <p className="text-sm text-mint">{msg}</p>}
        {error && <p role="alert" className="text-sm text-rose">{error}</p>}
      </div>
      <div className="space-y-3">
        <ContentPreview body={draft} platform={content.platform} language={content.language} brand={brand}
          imageUrl={content.image_url} />
        <ScorePanel score={content.score_details} />
        <EngagementPanel engagement={content.engagement_details} />
      </div>
    </div>
  );
}
