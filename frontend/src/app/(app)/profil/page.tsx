"use client";

import { useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { useProfiles } from "@/components/AppShell";
import { api, type Language, type Profile, type Tone } from "@/lib/api";
import { LANGUAGES, TONES } from "@/lib/labels";

const EMPTY = {
  name: "", sector: "", description: "", values: "", location: "",
  tone: "amical" as Tone, languages: ["fr"] as Language[],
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
      location: editing.location, tone: editing.tone, languages: editing.languages,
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
          <p className="text-stone-600">Ces informations guident le ton et le contenu générés par l&apos;IA.</p>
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
                  className={`chip border ${on ? "border-clay-500 bg-clay-50 text-clay-700" : "border-stone-300 text-stone-600"}`}>
                  {LANGUAGES[l]}
                </button>
              );
            })}
          </div>
        </fieldset>
        <div className="flex items-center gap-3 md:col-span-2">
          <button className="btn-primary">{editing ? "Enregistrer" : "Créer le profil"}</button>
          {creating && profiles.length > 0 && <button type="button" className="btn-ghost" onClick={() => setCreating(false)}>Annuler</button>}
          {msg && <span className="text-sm text-emerald-700">{msg}</span>}
          {error && <span role="alert" className="text-sm text-red-700">{error}</span>}
        </div>
      </form>

      {editing && <Products profile={editing} onChange={reload} />}
      {editing && <Audiences profile={editing} onChange={reload} />}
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
        <ul className="divide-y divide-stone-100">
          {profile.products.map((p) => (
            <li key={p.id} className="flex items-start justify-between gap-3 py-3">
              <div>
                <p className="font-medium">{p.name}{p.price != null && <span className="ml-2 text-sm text-stone-500">{p.price} {p.currency}</span>}</p>
                {p.description && <p className="text-sm text-stone-600">{p.description}</p>}
                {p.features.length > 0 && <p className="text-xs text-stone-500">{p.features.join(" · ")}</p>}
              </div>
              <button aria-label={`Supprimer ${p.name}`} className="text-stone-400 hover:text-red-600"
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
        {error && <p role="alert" className="text-sm text-red-700 md:col-span-2">{error}</p>}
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
        <p className="text-sm text-stone-500">La première cible est utilisée par défaut lors de la génération.</p>
      </div>
      {profile.audiences.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {profile.audiences.map((a) => (
            <li key={a.id} className="chip gap-2 bg-stone-100 py-1 text-stone-700">
              {[a.age_range && `${a.age_range} ans`, a.region, a.interests.join(", ")].filter(Boolean).join(" · ") || a.name}
              <button aria-label="Supprimer la cible" className="text-stone-400 hover:text-red-600"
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
