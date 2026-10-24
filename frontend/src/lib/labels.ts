import type { ContentStatus, ContentType, Language, Objective, Platform, Tone } from "./api";

export const PLATFORMS: Record<Platform, string> = {
  instagram: "Instagram", facebook: "Facebook", linkedin: "LinkedIn", tiktok: "TikTok",
};
export const CONTENT_TYPES: Record<ContentType, string> = {
  post: "Publication", slogan: "Slogan", description: "Description produit",
  script: "Script vidéo", legende: "Légende photo",
};
export const OBJECTIVES: Record<Objective, string> = {
  notoriete: "Notoriété", vente: "Vente", promotion: "Promotion",
  engagement: "Engagement", lancement: "Lancement produit",
};
export const LANGUAGES: Record<Language, string> = {
  fr: "Français", ar: "Arabe", en: "Anglais", darija: "Darija (arabe)", darija_latin: "Darija (latin)",
};
export const TONES: Record<Tone, string> = {
  professionnel: "Professionnel", amical: "Amical", humoristique: "Humoristique",
  luxe: "Luxe", jeune: "Jeune", inspirant: "Inspirant",
};
export const STATUSES: Record<ContentStatus, string> = {
  brouillon: "Brouillon", pret: "Prêt", planifie: "Planifié", publie: "Publié",
};
export const STATUS_STYLE: Record<ContentStatus, string> = {
  brouillon: "bg-stone-100 text-stone-700",
  pret: "bg-sky-100 text-sky-800",
  planifie: "bg-amber-100 text-amber-800",
  publie: "bg-emerald-100 text-emerald-800",
};

export const RTL_LANGS: Language[] = ["ar", "darija"];

export function fullText(b: { text: string; cta: string; hashtags: string[] }) {
  const parts = [b.text.trim()];
  if (b.cta && !b.text.includes(b.cta.trim())) parts.push(b.cta.trim());
  if (b.hashtags.length) parts.push(b.hashtags.join(" "));
  return parts.filter(Boolean).join("\n\n");
}
