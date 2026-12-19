"use client";

import { useState } from "react";
import { Camera, Lightbulb, Loader2, PackagePlus, X } from "lucide-react";
import { api, mediaUrl, type AnalyzedPhoto, type Profile } from "@/lib/api";

/** « Partir d'une photo » : import, analyse par un modèle de vision, ajout au catalogue. */
export default function PhotoPicker({ profile, photo, onChange, usePhoto, onUsePhoto, onProductCreated }: {
  profile: Profile;
  photo: AnalyzedPhoto | null;
  onChange: (p: AnalyzedPhoto | null) => void;
  usePhoto: boolean;
  onUsePhoto: (v: boolean) => void;
  onProductCreated: (productId: number) => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [added, setAdded] = useState(false);

  async function pick(file: File | undefined) {
    if (!file) return;
    setBusy(true); setError(""); setAdded(false);
    try { onChange(await api.analyzePhoto(profile.id, file)); }
    catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }

  async function addToCatalog() {
    if (!photo) return;
    const a = photo.analysis;
    try {
      const product = await api.addProduct(profile.id, {
        name: a.product_name, description: a.description, features: a.features, image_url: photo.photo_url,
      });
      setAdded(true);
      await onProductCreated(product.id);
    } catch (err) { setError((err as Error).message); }
  }

  if (!photo) {
    return (
      <div>
        <span className="label">Partir d&apos;une photo <span className="font-normal text-sand-500">(optionnel)</span></span>
        <label className={`flex cursor-pointer items-center gap-3 rounded-[11px] border border-dashed px-3 py-3 text-sm transition-colors ${busy ? "border-maj-500 bg-maj-50" : "border-sand-300 hover:border-maj-500 hover:bg-maj-50"}`}>
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[9px] bg-white ring-1 ring-sand-200">
            {busy ? <Loader2 className="h-4 w-4 animate-spin text-maj-500" /> : <Camera className="h-4 w-4 text-maj-500" />}
          </span>
          <span>
            <span className="block font-medium">{busy ? "L'IA regarde votre photo…" : "Importer une photo produit"}</span>
            <span className="block text-xs text-sand-500">L&apos;IA la décrit et écrit le post à partir de ce qu&apos;elle voit</span>
          </span>
          <input type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" disabled={busy}
            onChange={(e) => { pick(e.target.files?.[0]); e.target.value = ""; }} />
        </label>
        {error && <p role="alert" className="mt-1.5 text-xs text-rose">{error}</p>}
      </div>
    );
  }

  const a = photo.analysis;
  return (
    <div className="space-y-2.5 rounded-[11px] border border-maj-200 bg-maj-50/60 p-2.5">
      <div className="flex gap-3">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={mediaUrl(photo.photo_url)} alt={a.product_name} className="h-20 w-20 shrink-0 rounded-[8px] object-cover" />
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <p className="font-medium leading-snug">{a.product_name}</p>
            <button type="button" aria-label="Retirer la photo" className="text-sand-400 hover:text-rose" onClick={() => onChange(null)}>
              <X className="h-4 w-4" />
            </button>
          </div>
          <p className="mt-0.5 line-clamp-2 text-xs text-sand-600">{a.description}</p>
        </div>
      </div>
      {a.features.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {[...a.features, ...a.colors].slice(0, 7).map((f) => <span key={f} className="chip max-w-full whitespace-normal! rounded-xl! bg-white text-sand-700 ring-1 ring-sand-200">{f}</span>)}
        </div>
      )}
      {a.photo_tip && (
        <p className="flex gap-1.5 text-xs text-sand-600"><Lightbulb className="h-3.5 w-3.5 shrink-0 text-saffron" /> {a.photo_tip}</p>
      )}
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" className="accent-maj-500" checked={usePhoto} onChange={(e) => onUsePhoto(e.target.checked)} />
        Utiliser cette photo comme visuel
      </label>
      <button type="button" className="btn-ghost w-full py-1.5 text-xs" disabled={added} onClick={addToCatalog}>
        <PackagePlus className="h-3.5 w-3.5" /> {added ? "Ajouté au catalogue" : "Ajouter ce produit au catalogue"}
      </button>
      {error && <p role="alert" className="text-xs text-rose">{error}</p>}
    </div>
  );
}
