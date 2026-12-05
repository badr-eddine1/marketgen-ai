"use client";

import { useCallback, useEffect, useState } from "react";
import { FileText, Globe, Link2, Search, Trash2, Upload } from "lucide-react";
import { api, type BrandDocument, type Profile } from "@/lib/api";

type Tab = "texte" | "url" | "pdf";
const ICONS: Record<string, typeof FileText> = { url: Globe, pdf: FileText, texte: FileText, post: FileText };

/** Identité de marque : documents indexés pour le RAG (IA-3). */
export default function BrandSection({ profile }: { profile: Profile }) {
  const [docs, setDocs] = useState<BrandDocument[]>([]);
  const [tab, setTab] = useState<Tab>("texte");
  const [text, setText] = useState("");
  const [title, setTitle] = useState("");
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<{ score: number; text: string }[] | null>(null);

  const load = useCallback(async () => setDocs(await api.brandDocs(profile.id)), [profile.id]);
  useEffect(() => { load().catch(() => setDocs([])); }, [load]);

  async function run(fn: () => Promise<BrandDocument>) {
    setBusy(true); setError(""); setMsg("");
    try {
      const doc = await fn();
      setMsg(`« ${doc.title} » indexé en ${doc.n_chunks} extrait(s).`);
      setText(""); setTitle(""); setUrl("");
      await load();
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }

  return (
    <section id="marque" className="card space-y-4">
      <div>
        <h2 className="text-lg font-semibold">Identité de marque</h2>
        <p className="text-sm text-sand-500">
          Importez vos anciens posts, votre site ou vos documents : l&apos;IA y puise votre vocabulaire, votre ton
          et vos informations (livraison, garanties, histoire) pour écrire comme vous.
        </p>
      </div>

      <div role="tablist" className="flex gap-1 rounded-lg bg-sand-100 p-1 text-sm">
        {([["texte", "Texte / anciens posts"], ["url", "Site web"], ["pdf", "PDF"]] as [Tab, string][]).map(([k, label]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
            className={`flex-1 rounded-md px-3 py-1.5 transition ${tab === k ? "bg-white font-medium shadow-sm" : "text-sand-600"}`}>
            {label}
          </button>
        ))}
      </div>

      {tab === "texte" && (
        <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); run(() => api.addBrandText(profile.id, text, title, "post")); }}>
          <input className="input" placeholder="Titre (optionnel)" value={title} onChange={(e) => setTitle(e.target.value)} />
          <textarea className="input" rows={5} required minLength={20} value={text} onChange={(e) => setText(e.target.value)}
            placeholder="Collez ici vos meilleures publications, votre page « À propos », vos conditions de livraison…" />
          <button className="btn-ghost" disabled={busy || text.trim().length < 20}><Upload className="h-4 w-4" /> Indexer le texte</button>
        </form>
      )}
      {tab === "url" && (
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); run(() => api.addBrandUrl(profile.id, url)); }}>
          <input className="input" type="url" required placeholder="https://www.votre-site.ma/a-propos" value={url}
            onChange={(e) => setUrl(e.target.value)} />
          <button className="btn-ghost shrink-0" disabled={busy}><Link2 className="h-4 w-4" /> {busy ? "Lecture…" : "Importer"}</button>
        </form>
      )}
      {tab === "pdf" && (
        <label className="btn-ghost w-full cursor-pointer border-dashed py-6">
          <Upload className="h-4 w-4" /> {busy ? "Indexation…" : "Choisir un PDF (catalogue, plaquette, charte…)"}
          <input type="file" accept="application/pdf" className="sr-only" disabled={busy}
            onChange={(e) => { const f = e.target.files?.[0]; if (f) run(() => api.addBrandPdf(profile.id, f)); e.target.value = ""; }} />
        </label>
      )}
      {msg && <p className="text-sm text-mint">{msg}</p>}
      {error && <p role="alert" className="text-sm text-rose">{error}</p>}

      {docs.length > 0 && (
        <ul className="divide-y divide-sand-100 rounded-lg border border-sand-200">
          {docs.map((d) => {
            const Icon = ICONS[d.source_type] ?? FileText;
            return (
              <li key={d.id} className="flex items-start gap-3 p-3 text-sm">
                <Icon className="mt-0.5 h-4 w-4 shrink-0 text-sand-400" />
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{d.title}</p>
                  <p className="line-clamp-2 text-xs text-sand-500">{d.preview}</p>
                  <p className="mt-0.5 text-xs text-sand-400">{d.n_chunks} extrait(s) indexé(s)</p>
                </div>
                <button aria-label={`Supprimer ${d.title}`} className="text-sand-400 hover:text-rose"
                  onClick={async () => { await api.deleteBrandDoc(profile.id, d.id); await load(); }}>
                  <Trash2 className="h-4 w-4" />
                </button>
              </li>
            );
          })}
        </ul>
      )}

      {docs.length > 0 && (
        <div className="space-y-2 rounded-lg bg-sand-50 p-3">
          <form className="flex gap-2" onSubmit={async (e) => { e.preventDefault(); setHits(await api.searchBrand(profile.id, query)); }}>
            <input className="input" placeholder="Tester la recherche : « livraison », « tapis en laine »…" value={query}
              onChange={(e) => setQuery(e.target.value)} />
            <button className="btn-ghost shrink-0" disabled={query.trim().length < 2}><Search className="h-4 w-4" /> Chercher</button>
          </form>
          {hits && (hits.length === 0 ? <p className="text-xs text-sand-500">Aucun extrait.</p> : (
            <ol className="space-y-2 text-xs">
              {hits.slice(0, 3).map((h, i) => (
                <li key={i} className="rounded border border-sand-200 bg-white p-2">
                  <span className="chip mb-1 bg-maj-50 text-maj-700">similarité {h.score.toFixed(2)}</span>
                  <p className="line-clamp-3 text-sand-700">{h.text}</p>
                </li>
              ))}
            </ol>
          ))}
        </div>
      )}
    </section>
  );
}
