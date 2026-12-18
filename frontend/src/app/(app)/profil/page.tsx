"use client";

import { useEffect, useState } from "react";
import { Plus, Trash2, Upload } from "lucide-react";
import BrandSection from "@/components/BrandSection";
import { useProfiles } from "@/components/AppShell";
import { api, mediaUrl, type Language, type LearnedPreferences, type Profile, type Tone } from "@/lib/api";
import { LANGUAGES, TONES } from "@/lib/labels";

const EMPTY = {
  name: "", sector: "", description: "", values: "", location: "",
  tone: "amical" as Tone, languages: ["fr"] as Language[], colors: [] as string[],
};
const splitList = (s: string) => s.split(",").map((x) => x.trim()).filter(Boolean);

export default function ProfilPage() {
  const { current, profiles, reload, setCurrentId } = useProfiles();
  const [creating, setCreating] = useState(profiles.length === 0);
  const [form, setForm] = useState(EMPTY);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const editing: Profile | null = creating ? null : current;

  useEffect(() => {
    setForm(editing ? {
      name: editing.name, sector: editing.sector, description: editing.description, values: editing.values,
      location: editing.location, tone: editing.tone, languages: editing.languages, colors: editing.colors,
    } : EMPTY);
  }, [editing?.id, creating]); // eslint-disable-line react-hooks/exhaustive-deps

  const set = <K extends keyof typeof EMPTY>(k: K, v: (typeof EMPTY)[K]) => setForm((f) => ({ ...f, [k]: v }));

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setError(""); setMsg("");
    try {
      if (editing) {
        await api.updateProfile(editing.id, form);
      } else {
        const p = await api.createProfile(form);
        setCurrentId(p.id);
        setCreating(false);
      }
      await reload();
      setMsg("Profil enregistré.");
    } catch (err) { setError((err as Error).message); }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl">{editing ? editing.name : "Nouvelle entreprise"}</h1>
          <p className="text-sand-600">Ces informations guident le ton et le contenu générés par l&apos;IA.</p>
        </div>
        {!creating && <button className="btn-ghost" onClick={() => setCreating(true)}><Plus className="h-4 w-4" /> Autre entreprise</button>}
      </header>

      <form onSubmit={save} className="card grid gap-4 md:grid-cols-2">
        <div>
          <label className="label" htmlFor="name">Nom de l&apos;entreprise *</label>
          <input id="name" required className="input" value={form.name} onChange={(e) => set("name", e.target.value)} />
        </div>
        <div>
          <label className="label" htmlFor="sector">Secteur d&apos;activité</label>
          <input id="sector" className="input" placeholder="Décoration, restauration, mode…" value={form.sector}
            onChange={(e) => set("sector", e.target.value)} />
        </div>
        <div className="md:col-span-2">
          <label className="label" htmlFor="desc">Description de l&apos;activité</label>
          <textarea id="desc" rows={3} className="input" value={form.description}
            onChange={(e) => set("description", e.target.value)} />
        </div>
        <div>
          <label className="label" htmlFor="values">Valeurs de la marque</label>
          <input id="values" className="input" placeholder="Artisanat, qualité, proximité" value={form.values}
            onChange={(e) => set("values", e.target.value)} />
        </div>
        <div>
          <label className="label" htmlFor="loc">Localisation</label>
          <input id="loc" className="input" placeholder="Marrakech" value={form.location}
            onChange={(e) => set("location", e.target.value)} />
        </div>
        <div>
          <label className="label" htmlFor="tone">Ton de communication</label>
          <select id="tone" className="input" value={form.tone} onChange={(e) => set("tone", e.target.value as Tone)}>
            {Object.entries(TONES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
        <fieldset>
          <legend className="label">Langues utilisées</legend>
          <div className="flex flex-wrap gap-2">
            {(Object.keys(LANGUAGES) as Language[]).map((l) => {
              const on = form.languages.includes(l);
              return (
                <button type="button" key={l} aria-pressed={on}
                  onClick={() => set("languages", on ? form.languages.filter((x) => x !== l) : [...form.languages, l])}
                  className={`chip border ${on ? "border-maj-500 bg-maj-50 text-maj-700" : "border-sand-300 text-sand-600"}`}>
                  {LANGUAGES[l]}
                </button>
              );
            })}
          </div>
        </fieldset>
        <div>
          <span className="label">Couleurs de la marque</span>
          <div className="flex flex-wrap items-center gap-2">
            {[0, 1, 2].map((i) => (
              <input key={i} type="color" aria-label={`Couleur ${i + 1}`}
                className="h-9 w-12 cursor-pointer rounded border border-sand-300 bg-white p-0.5"
                value={form.colors[i] ?? ["#4a3fd0", "#1b1846", "#f0ae2e"][i]}
                onChange={(e) => {
                  const colors = [...(form.colors.length ? form.colors : ["#4a3fd0", "#1b1846", "#f0ae2e"])];
                  colors[i] = e.target.value;
                  set("colors", colors);
                }} />
            ))}
            <span className="text-xs text-sand-500">Utilisées pour les visuels</span>
          </div>
        </div>
        {editing && <LogoField profile={editing} onChange={reload} />}
        <div className="flex items-center gap-3 md:col-span-2">
          <button className="btn-primary">{editing ? "Enregistrer" : "Créer le profil"}</button>
          {creating && profiles.length > 0 && <button type="button" className="btn-ghost" onClick={() => setCreating(false)}>Annuler</button>}
          {msg && <span className="text-sm text-mint">{msg}</span>}
          {error && <span role="alert" className="text-sm text-rose">{error}</span>}
        </div>
      </form>

      {editing && <Products profile={editing} onChange={reload} />}
      {editing && <Audiences profile={editing} onChange={reload} />}
      {editing && <BrandSection profile={editing} />}
      {editing && <LearnedSection profile={editing} />}
    </div>
  );
}

function LogoField({ profile, onChange }: { profile: Profile; onChange: () => Promise<void> }) {
  const [error, setError] = useState("");
  return (
    <div>
      <span className="label">Logo</span>
      <div className="flex items-center gap-3">
        {profile.logo_url
          // eslint-disable-next-line @next/next/no-img-element
          ? <img src={mediaUrl(profile.logo_url)} alt="Logo" className="h-10 w-10 rounded border border-sand-200 object-contain" />
          : <span className="h-10 w-10 rounded border border-dashed border-sand-300" />}
        <label className="btn-ghost cursor-pointer">
          <Upload className="h-4 w-4" /> {profile.logo_url ? "Changer" : "Importer"}
          <input type="file" accept="image/png,image/jpeg,image/webp" className="sr-only" onChange={async (e) => {
            const file = e.target.files?.[0];
            if (!file) return;
            setError("");
            try { await api.uploadLogo(profile.id, file); await onChange(); }
            catch (err) { setError((err as Error).message); }
          }} />
        </label>
      </div>
      {error && <p className="mt-1 text-xs text-rose">{error}</p>}
    </div>
  );
}

function Products({ profile, onChange }: { profile: Profile; onChange: () => Promise<void> }) {
  const [name, setName] = useState("");
  const [price, setPrice] = useState("");
  const [description, setDescription] = useState("");
  const [features, setFeatures] = useState("");
  const [error, setError] = useState("");

  async function add(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await api.addProduct(profile.id, {
        name, description, price: price ? Number(price) : null, features: splitList(features),
      });
      setName(""); setPrice(""); setDescription(""); setFeatures("");
      await onChange();
    } catch (err) { setError((err as Error).message); }
  }

  return (
    <section className="card space-y-4">
      <h2 className="text-lg font-semibold">Produits et services</h2>
      {profile.products.length > 0 && (
        <ul className="divide-y divide-sand-100">
          {profile.products.map((p) => (
            <li key={p.id} className="flex items-start justify-between gap-3 py-3">
              <div>
                <p className="font-medium">{p.name}{p.price != null && <span className="ml-2 text-sm text-sand-500">{p.price} {p.currency}</span>}</p>
                {p.description && <p className="text-sm text-sand-600">{p.description}</p>}
                {p.features.length > 0 && <p className="text-xs text-sand-500">{p.features.join(" · ")}</p>}
              </div>
              <button aria-label={`Supprimer ${p.name}`} className="text-sand-400 hover:text-rose"
                onClick={async () => { await api.deleteProduct(profile.id, p.id); await onChange(); }}>
                <Trash2 className="h-4 w-4" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={add} className="grid gap-3 md:grid-cols-[2fr_1fr]">
        <input className="input" required placeholder="Nom du produit *" value={name} onChange={(e) => setName(e.target.value)} />
        <input className="input" type="number" min="0" step="0.01" placeholder="Prix (MAD)" value={price} onChange={(e) => setPrice(e.target.value)} />
        <input className="input md:col-span-2" placeholder="Description courte" value={description} onChange={(e) => setDescription(e.target.value)} />
        <input className="input" placeholder="Caractéristiques, séparées par des virgules" value={features} onChange={(e) => setFeatures(e.target.value)} />
        <button className="btn-ghost"><Plus className="h-4 w-4" /> Ajouter le produit</button>
        {error && <p role="alert" className="text-sm text-rose md:col-span-2">{error}</p>}
      </form>
    </section>
  );
}

function Audiences({ profile, onChange }: { profile: Profile; onChange: () => Promise<void> }) {
  const [age, setAge] = useState("");
  const [interests, setInterests] = useState("");
  const [region, setRegion] = useState("");

  async function add(e: React.FormEvent) {
    e.preventDefault();
    await api.addAudience(profile.id, { age_range: age, interests: splitList(interests), region });
    setAge(""); setInterests(""); setRegion("");
    await onChange();
  }

  return (
    <section className="card space-y-4">
      <div>
        <h2 className="text-lg font-semibold">Public cible</h2>
        <p className="text-sm text-sand-500">La première cible est utilisée par défaut lors de la génération.</p>
      </div>
      {profile.audiences.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {profile.audiences.map((a) => (
            <li key={a.id} className="chip gap-2 bg-sand-100 py-1 text-sand-700">
              {[a.age_range && `${a.age_range} ans`, a.region, a.interests.join(", ")].filter(Boolean).join(" · ") || a.name}
              <button aria-label="Supprimer la cible" className="text-sand-400 hover:text-rose"
                onClick={async () => { await api.deleteAudience(profile.id, a.id); await onChange(); }}>
                <Trash2 className="h-3 w-3" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={add} className="grid gap-3 md:grid-cols-4">
        <input className="input" placeholder="Âge (ex. 25-40)" value={age} onChange={(e) => setAge(e.target.value)} />
        <input className="input" placeholder="Région" value={region} onChange={(e) => setRegion(e.target.value)} />
        <input className="input" placeholder="Centres d'intérêt (virgules)" value={interests} onChange={(e) => setInterests(e.target.value)} />
        <button className="btn-ghost"><Plus className="h-4 w-4" /> Ajouter la cible</button>
      </form>
    </section>
  );
}

/** Préférences apprises des retouches et des choix de l'utilisateur (IA-6). */
function LearnedSection({ profile }: { profile: Profile }) {
  const [prefs, setPrefs] = useState<LearnedPreferences | null>(null);
  useEffect(() => { api.preferences(profile.id).then(setPrefs).catch(() => setPrefs(null)); }, [profile.id]);
  if (!prefs) return null;
  const signals = prefs.n_edits + prefs.n_choices;
  return (
    <section className="card space-y-3">
      <div>
        <h2 className="text-lg font-semibold">Ce que l&apos;IA a appris de vous</h2>
        <p className="text-sm text-sand-600">
          D&apos;après vos retouches ({prefs.n_edits}) et les variantes que vous choisissez ({prefs.n_choices}).
          Ces règles sont ajoutées automatiquement à chaque nouvelle génération.
        </p>
      </div>
      {signals < prefs.min_signals ? (
        <p className="text-sm text-sand-500">
          Encore {prefs.min_signals - signals} enregistrement{prefs.min_signals - signals > 1 ? "s" : ""} ou
          retouche{prefs.min_signals - signals > 1 ? "s" : ""} avant les premières déductions.
        </p>
      ) : prefs.rules.length ? (
        <ul className="list-disc space-y-1 pl-5 text-sm">
          {prefs.rules.map((r) => <li key={r}>{r}</li>)}
        </ul>
      ) : (
        <p className="text-sm text-sand-500">Aucune préférence marquée pour l&apos;instant : vos retouches restent proches des propositions.</p>
      )}
    </section>
  );
}
