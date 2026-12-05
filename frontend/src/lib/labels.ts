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
  brouillon: "bg-sand-100 text-sand-700",
  pret: "bg-maj-50 text-maj-700",
  planifie: "bg-saffron/20 text-[#7a4f00]",
  publie: "bg-mint/15 text-mint",
};

export const RTL_LANGS: Language[] = ["ar", "darija"];

export function fullText(b: { text: string; cta: string; hashtags: string[] }) {
  const parts = [b.text.trim()];
  if (b.cta && !b.text.includes(b.cta.trim())) parts.push(b.cta.trim());
  if (b.hashtags.length) parts.push(b.hashtags.join(" "));
  return parts.filter(Boolean).join("\n\n");
}

export const ENGAGEMENT: Record<string, { label: string; style: string }> = {
  faible: { label: "Engagement faible", style: "bg-rose/10 text-rose" },
  moyen: { label: "Engagement moyen", style: "bg-saffron/20 text-[#7a4f00]" },
  eleve: { label: "Engagement élevé", style: "bg-mint/15 text-mint" },
};
export const WEEKDAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"];
export const PLATFORM_DOT: Record<Platform, string> = {
  instagram: "bg-pink-500", facebook: "bg-blue-600", linkedin: "bg-sky-700", tiktok: "bg-sand-900",
};

export function scoreStyle(score: number | null | undefined) {
  if (score == null) return "bg-sand-100 text-sand-600";
  if (score >= 8) return "bg-mint/15 text-mint";
  if (score >= 6.5) return "bg-saffron/20 text-[#7a4f00]";
  return "bg-rose/10 text-rose";
}

/** Date ISO locale (YYYY-MM-DD) sans décalage de fuseau. */
export function ymd(d: Date) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** Les dates de l'API sont des heures locales sans fuseau : `new Date` les lit en heure locale. */
export function parseLocal(iso: string) {
  return new Date(iso);
}

/** Envoie une heure locale à l'API sans conversion UTC. */
export function toLocalIso(d: Date) {
  return `${ymd(d)}T${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}:00`;
}
