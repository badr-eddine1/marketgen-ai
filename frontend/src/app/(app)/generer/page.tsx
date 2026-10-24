"use client";

import Link from "next/link";
import { useState } from "react";
import { AlertTriangle, Check, Copy, Save, Wand2 } from "lucide-react";
import { useProfiles } from "@/components/AppShell";
import ContentPreview from "@/components/ContentPreview";
import {
  api, type ContentType, type GenerateResult, type Language, type Objective, type Platform,
} from "@/lib/api";
import { CONTENT_TYPES, LANGUAGES, OBJECTIVES, PLATFORMS, fullText } from "@/lib/labels";

export default function GenererPage() {
  const { current } = useProfiles();
  const [contentType, setContentType] = useState<ContentType>("post");
  const [platform, setPlatform] = useState<Platform>("instagram");
  const [objective, setObjective] = useState<Objective>("notoriete");
  const [language, setLanguage] = useState<Language>("fr");
  const [productId, setProductId] = useState<string>("");
  const [instructions, setInstructions] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<GenerateResult | null>(null);
  const [saved, setSaved] = useState<Record<number, boolean>>({});
  const [copied, setCopied] = useState<number | null>(null);

  if (!current) return null;

  async function run(e: React.FormEvent) {
    e.preventDefault();
    if (!current) return;
    setLoading(true); setError(""); setSaved({});
    try {
      setResult(await api.generate({
        profile_id: current.id, content_type: contentType, platform, objective, language,
        product_id: productId ? Number(productId) : null, instructions, variants: 3,
      }));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  async function save(i: number) {
    if (!result || !current) return;
    try {
      await api.saveContent({
        profile_id: current.id, type: result.content_type, platform: result.platform,
        language: result.language, objective, body: result.variants[i].body,
        product_id: productId ? Number(productId) : null, log_id: result.log_id, selected_variant: i,
      });
      setSaved((s) => ({ ...s, [i]: true }));
    } catch (err) { setError((err as Error).message); }
  }

  return (
    <div className="mx-auto grid max-w-6xl gap-6 lg:grid-cols-[340px_1fr]">
      <form onSubmit={run} className="card h-fit space-y-4 lg:sticky lg:top-8">
        <h1 className="font-display text-2xl">Générer du contenu</h1>
        <Select id="type" label="Type de contenu" value={contentType} onChange={setContentType} options={CONTENT_TYPES} />
        <fieldset>
          <legend className="label">Plateforme</legend>
          <div className="grid grid-cols-2 gap-2">
            {(Object.keys(PLATFORMS) as Platform[]).map((p) => (
              <button type="button" key={p} aria-pressed={platform === p} onClick={() => setPlatform(p)}
                className={`rounded-lg border px-3 py-2 text-sm transition ${platform === p
                  ? "border-clay-500 bg-clay-50 font-medium text-clay-700" : "border-stone-300 text-stone-600 hover:bg-stone-50"}`}>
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
            <p className="mt-1 text-xs text-stone-500">
              <Link href="/profil" className="text-clay-600 hover:underline">Ajoutez des produits</Link> pour des contenus plus précis.
            </p>
          )}
        </div>
        <div>
          <label className="label" htmlFor="instr">Consigne libre</label>
          <textarea id="instr" rows={2} className="input" maxLength={1000}
            placeholder="Ex. offre -20 % jusqu'à dimanche, parler de la livraison gratuite"
            value={instructions} onChange={(e) => setInstructions(e.target.value)} />
        </div>
        <button className="btn-primary w-full" disabled={loading}>
          <Wand2 className="h-4 w-4" /> {loading ? "Génération en cours…" : "Générer 3 variantes"}
        </button>
        {error && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
      </form>

      <section aria-live="polite" className="space-y-4">
        {!result && !loading && (
          <div className="card flex min-h-64 flex-col items-center justify-center text-center text-stone-500">
            <Wand2 className="mb-3 h-8 w-8 text-clay-500" />
            Choisissez vos paramètres puis lancez la génération.<br />Trois variantes vous seront proposées.
          </div>
        )}
        {loading && [0, 1, 2].map((i) => <div key={i} className="card h-48 animate-pulse bg-stone-100" />)}
        {result && !loading && result.variants.map((v) => (
          <article key={v.index} className="card space-y-3">
            <header className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-semibold">Variante {v.index + 1}</h2>
              <span className="text-xs text-stone-500">{v.char_count} caractères · {v.body.hashtags.length} hashtags</span>
            </header>
            <ContentPreview body={v.body} platform={result.platform} language={result.language} brand={current.name} />
            {v.warnings.length > 0 && (
              <ul className="space-y-1 text-xs text-amber-800">
                {v.warnings.map((w) => <li key={w} className="flex gap-1"><AlertTriangle className="h-3.5 w-3.5 shrink-0" /> {w}</li>)}
              </ul>
            )}
            <div className="flex gap-2">
              <button className="btn-primary" disabled={saved[v.index]} onClick={() => save(v.index)}>
                {saved[v.index] ? <><Check className="h-4 w-4" /> Enregistrée</> : <><Save className="h-4 w-4" /> Enregistrer</>}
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
        {result && !loading && (
          <p className="text-xs text-stone-500">Généré par {result.provider} · {result.model}</p>
        )}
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
