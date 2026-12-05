"use client";

import Link from "next/link";
import { useState } from "react";
import { AlertTriangle, BookOpen, Check, Copy, ImageIcon, Save, ShieldAlert } from "lucide-react";
import { Khatam } from "@/components/Khatam";
import { useProfiles } from "@/components/AppShell";
import ContentPreview from "@/components/ContentPreview";
import PhotoPicker from "@/components/PhotoPicker";
import { EngagementPanel, ScorePanel } from "@/components/Insights";
import {
  api, type AnalyzedPhoto, type ContentType, type GenerateResult, type Language, type Objective, type Platform,
} from "@/lib/api";
import { CONTENT_TYPES, LANGUAGES, OBJECTIVES, PLATFORMS, fullText } from "@/lib/labels";

export default function GenererPage() {
  const { current, reload } = useProfiles();
  const [photo, setPhoto] = useState<AnalyzedPhoto | null>(null);
  const [usePhoto, setUsePhoto] = useState(true);
  const [contentType, setContentType] = useState<ContentType>("post");
  const [platform, setPlatform] = useState<Platform>("instagram");
  const [objective, setObjective] = useState<Objective>("notoriete");
  const [language, setLanguage] = useState<Language>("fr");
  const [productId, setProductId] = useState<string>("");
  const [instructions, setInstructions] = useState("");
  const [useRag, setUseRag] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<GenerateResult | null>(null);
  const [saved, setSaved] = useState<Record<number, boolean>>({});
  const [images, setImages] = useState<Record<number, string>>({});
  const [imageBusy, setImageBusy] = useState<number | null>(null);
  const [imageNote, setImageNote] = useState("");
  const [copied, setCopied] = useState<number | null>(null);

  if (!current) return null;

  async function run(e: React.FormEvent) {
    e.preventDefault();
    if (!current) return;
    setLoading(true); setError(""); setSaved({}); setImages({}); setImageNote("");
    try {
      const res = await api.generate({
        profile_id: current.id, content_type: contentType, platform, objective, language,
        product_id: productId ? Number(productId) : null, instructions, variants: 3, use_rag: useRag,
        photo: photo?.analysis ?? null,
      });
      setResult(res);
      // Avec une photo : chaque variante reçoit directement son visuel construit sur la photo
      if (photo && usePhoto) {
        const visuals = await Promise.all(res.variants.map((v) => api.visual({
          profile_id: current.id, platform: res.platform, image_prompt: v.body.image_prompt,
          headline: v.body.hook || v.body.text, base_image: photo.photo_url,
        }).then((r) => [v.index, r.path] as const).catch(() => null)));
        setImages(Object.fromEntries(visuals.filter((x): x is readonly [number, string] => x !== null)));
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  async function makeImage(index: number) {
    if (!result || !current) return;
    const v = result.variants.find((x) => x.index === index)!;
    setImageBusy(index); setImageNote("");
    try {
      const res = await api.visual({
        profile_id: current.id, platform: result.platform, image_prompt: v.body.image_prompt,
        headline: v.body.hook || v.body.text, base_image: photo && usePhoto ? photo.photo_url : null,
      });
      setImages((m) => ({ ...m, [index]: res.path }));
      if (res.warning) setImageNote(res.warning);
    } catch (err) { setError((err as Error).message); }
    finally { setImageBusy(null); }
  }

  async function save(index: number) {
    if (!result || !current) return;
    const v = result.variants.find((x) => x.index === index)!;
    try {
      await api.saveContent({
        profile_id: current.id, type: result.content_type, platform: result.platform,
        language: result.language, objective, body: v.body, image_url: images[index] ?? "",
        product_id: productId ? Number(productId) : null, log_id: result.log_id, selected_variant: index,
      });
      setSaved((s) => ({ ...s, [index]: true }));
    } catch (err) { setError((err as Error).message); }
  }

  return (
    <div className="mx-auto grid max-w-6xl gap-6 lg:grid-cols-[340px_1fr]">
      <form onSubmit={run} className="card h-fit space-y-4 lg:sticky lg:top-8">
        <h1 className="font-display text-2xl">Générer du contenu</h1>
        <PhotoPicker profile={current} photo={photo} onChange={setPhoto} usePhoto={usePhoto} onUsePhoto={setUsePhoto}
          onProductCreated={async (id) => { await reload(); setProductId(String(id)); }} />
        <Select id="type" label="Type de contenu" value={contentType} onChange={setContentType} options={CONTENT_TYPES} />
        <fieldset>
          <legend className="label">Plateforme</legend>
          <div className="grid grid-cols-2 gap-2">
            {(Object.keys(PLATFORMS) as Platform[]).map((p) => (
              <button type="button" key={p} aria-pressed={platform === p} onClick={() => setPlatform(p)}
                className={`rounded-lg border px-3 py-2 text-sm transition ${platform === p
                  ? "border-maj-500 bg-maj-50 font-medium text-maj-700" : "border-sand-300 text-sand-600 hover:bg-sand-50"}`}>
                {PLATFORMS[p]}
              </button>
            ))}
          </div>
        </fieldset>
        <Select id="objective" label="Objectif" value={objective} onChange={setObjective} options={OBJECTIVES} />
        <Select id="lang" label="Langue" value={language} onChange={setLanguage} options={LANGUAGES} />
        <div>
          <label className="label" htmlFor="product">Produit (optionnel)</label>
          <select id="product" className="input" value={productId} onChange={(e) => setProductId(e.target.value)}>
            <option value="">— Toute la marque —</option>
            {current.products.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
          {current.products.length === 0 && (
            <p className="mt-1 text-xs text-sand-500">
              <Link href="/profil" className="text-maj-600 hover:underline">Ajoutez des produits</Link> pour des contenus plus précis.
            </p>
          )}
        </div>
        <div>
          <label className="label" htmlFor="instr">Consigne libre</label>
          <textarea id="instr" rows={2} className="input" maxLength={1000}
            placeholder="Ex. offre -20 % jusqu'à dimanche, parler de la livraison gratuite"
            value={instructions} onChange={(e) => setInstructions(e.target.value)} />
        </div>
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" className="mt-0.5 accent-maj-500" checked={useRag} onChange={(e) => setUseRag(e.target.checked)} />
          <span>S&apos;inspirer de l&apos;identité de marque
            <span className="block text-xs text-sand-500">Extraits de vos documents (RAG)</span></span>
        </label>
        <button className="btn-primary w-full" disabled={loading}>
          <Khatam size={16} className="khatam-spin text-white" center="var(--color-maj-500)" /> {loading ? "Rédaction et évaluation…" : "Générer 3 variantes"}
        </button>
        {error && <p role="alert" className="rounded-[9px] border border-rose/30 bg-rose/5 px-3 py-2 text-sm text-rose">{error}</p>}
      </form>

      <section aria-live="polite" className="space-y-4">
        {!result && !loading && (
          <div className="card flex min-h-64 flex-col items-center justify-center text-center text-sand-500">
            <Khatam size={40} className="mb-4 text-maj-200" />
            Choisissez vos paramètres puis lancez la génération.<br />
            Trois variantes vous seront proposées, notées et classées par l&apos;IA.
          </div>
        )}
        {loading && [0, 1, 2].map((i) => <div key={i} className="card h-48 animate-pulse bg-sand-100" />)}

        {result && !loading && (
          <div className="flex flex-wrap gap-2 text-xs text-sand-600">
            <span className="chip gap-1 bg-white py-1 ring-1 ring-sand-200">
              <BookOpen className="h-3.5 w-3.5" />
              {result.rag_sources.length
                ? `${result.rag_sources.length} extrait(s) de marque utilisé(s)`
                : <>Aucun document de marque · <Link href="/profil#marque" className="text-maj-600 hover:underline">en ajouter</Link></>}
            </span>
            {result.preferences_used > 0 && (
              <span className="chip bg-white py-1 ring-1 ring-sand-200">
                {result.preferences_used} contenu(s) validé(s) pris comme modèle
              </span>
            )}
            <span className="chip bg-white py-1 ring-1 ring-sand-200">{result.provider} · {result.model}</span>
          </div>
        )}
        {imageNote && <p className="rounded-[9px] border border-saffron/40 bg-saffron/10 px-3 py-2 text-sm text-[#7a4f00]">{imageNote}</p>}

        {result && !loading && result.variants.map((v, rank) => (
          <article key={v.index} className={`card space-y-3 ${rank === 0 ? "border-maj-200 ring-4 ring-maj-50" : ""}`}>
            <header className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="flex items-center gap-2 text-lg font-semibold">
                Variante {rank + 1}
                {rank === 0 && <span className="chip bg-saffron text-ink">Recommandée</span>}
              </h2>
              <span className="text-xs text-sand-500">{v.char_count} caractères · {v.body.hashtags.length} hashtags</span>
            </header>
            <ContentPreview body={v.body} platform={result.platform} language={result.language}
              brand={current.name} imageUrl={images[v.index]} />
            <div className="grid gap-2">
              <ScorePanel score={v.score} compact />
              <EngagementPanel engagement={v.engagement} />
            </div>
            {v.safety.length > 0 && (
              <ul className="space-y-1 rounded-[9px] border border-rose/30 bg-rose/5 px-3 py-2 text-xs text-rose">
                {v.safety.map((w) => <li key={w} className="flex gap-1.5"><ShieldAlert className="h-3.5 w-3.5 shrink-0" /> {w}</li>)}
              </ul>
            )}
            {v.warnings.length > 0 && (
              <ul className="space-y-1 text-xs text-[#7a4f00]">
                {v.warnings.map((w) => <li key={w} className="flex gap-1"><AlertTriangle className="h-3.5 w-3.5 shrink-0" /> {w}</li>)}
              </ul>
            )}
            <div className="flex flex-wrap gap-2">
              <button className="btn-primary" disabled={saved[v.index]} onClick={() => save(v.index)}>
                {saved[v.index] ? <><Check className="h-4 w-4" /> Enregistrée</> : <><Save className="h-4 w-4" /> Enregistrer</>}
              </button>
              <button className="btn-ghost" disabled={imageBusy !== null || saved[v.index]} onClick={() => makeImage(v.index)}>
                <ImageIcon className="h-4 w-4" />
                {imageBusy === v.index ? "Création du visuel…" : images[v.index] ? "Autre visuel" : "Créer le visuel"}
              </button>
              <button className="btn-ghost" onClick={async () => {
                await navigator.clipboard.writeText(fullText(v.body));
                setCopied(v.index); setTimeout(() => setCopied(null), 1500);
              }}>
                <Copy className="h-4 w-4" /> {copied === v.index ? "Copié !" : "Copier"}
              </button>
            </div>
          </article>
        ))}
      </section>
    </div>
  );
}

function Select<T extends string>({ id, label, value, onChange, options }: {
  id: string; label: string; value: T; onChange: (v: T) => void; options: Record<T, string>;
}) {
  return (
    <div>
      <label className="label" htmlFor={id}>{label}</label>
      <select id={id} className="input" value={value} onChange={(e) => onChange(e.target.value as T)}>
        {(Object.entries(options) as [T, string][]).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select>
    </div>
  );
}
