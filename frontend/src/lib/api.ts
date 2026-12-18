// Client HTTP de l'API FastAPI + types partagés.
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const TOKEN_KEY = "marketgen_token";

export type Platform = "instagram" | "facebook" | "linkedin" | "tiktok";
export type ContentType = "post" | "slogan" | "description" | "script" | "legende";
export type Objective = "notoriete" | "vente" | "promotion" | "engagement" | "lancement";
export type Language = "fr" | "ar" | "en" | "darija" | "darija_latin";
export type Tone = "professionnel" | "amical" | "humoristique" | "luxe" | "jeune" | "inspirant";
export type ContentStatus = "brouillon" | "pret" | "planifie" | "publie";
export type EngagementLabel = "faible" | "moyen" | "eleve";

export interface Product {
  id: number; profile_id: number; name: string; description: string;
  price: number | null; currency: string; features: string[]; image_url: string;
}
export interface Audience {
  id: number; profile_id: number; name: string; age_range: string;
  interests: string[]; region: string; language: Language;
}
export interface Profile {
  id: number; name: string; sector: string; description: string; values: string;
  location: string; tone: Tone; languages: Language[]; logo_url: string; colors: string[];
  products: Product[]; audiences: Audience[];
}
export interface Scene { duration_s: number; visual: string; voiceover: string }
export interface ContentBody {
  hook: string; text: string; cta: string; hashtags: string[]; image_prompt: string; scenes: Scene[];
}
export interface Criterion { label: string; score: number; source: "llm" | "regle" }
export interface Score {
  total: number; criteria: Record<string, Criterion>; suggestion: string; judge: boolean;
  judges?: string[]; judge_spread?: number | null; refined?: { before: number; after: number };
}
export interface LearnedPreferences { n_edits: number; n_choices: number; min_signals: number; rules: string[] }
export interface Factor { feature: string; description: string; impact: number; effect: "positif" | "négatif" }
export interface Engagement {
  label: EngagementLabel; label_fr: string; probabilities: Record<EngagementLabel, number>;
  factors: Factor[]; synthetic_model: boolean; validated?: boolean; model_note?: string;
  hour: number; weekday: number;
  best_slot?: { hour: number; weekday: number; proba_eleve: number };
}
export interface Variant {
  index: number; body: ContentBody; char_count: number; warnings: string[]; safety: string[];
  score: Score | null; engagement: Engagement | null;
}
export interface GenerateResult {
  log_id: number; provider: string; model: string; platform: Platform;
  content_type: ContentType; language: Language; variants: Variant[];
  rag_sources: { document_id: number; score: number; excerpt: string }[]; preferences_used: number;
}
export interface Content {
  id: number; profile_id: number; campaign_id: number | null; product_id: number | null;
  type: ContentType; platform: Platform; language: Language; objective: Objective;
  body: ContentBody; status: ContentStatus; scheduled_at: string | null; image_url: string;
  quality_score: number | null; score_details: Score | null;
  engagement_pred: EngagementLabel | null; engagement_details: Engagement | null;
  is_favorite: boolean; created_at: string; updated_at: string;
}
export interface Stats {
  total: number; generations: number; generations_today: number; daily_limit: number;
  by_status: Record<string, number>; by_platform: Record<string, number>; by_type: Record<string, number>;
  by_engagement: Record<string, number>; avg_quality: number | null; edit_rate: number;
  avg_latency_ms: number; success_rate: number | null;
}
export interface BrandDocument {
  id: number; source_type: string; title: string; source_url: string; created_at: string;
  n_chunks: number; preview: string;
}
export interface Campaign {
  id: number; profile_id: number; name: string; objective: Objective; description: string;
  status: "brouillon" | "active" | "terminee"; start_date: string | null; end_date: string | null;
  plan: { goal: string; summary: string; items: PlanItem[] } | null; created_at: string;
  stats: { total: number; by_status: Record<string, number>; progress: number; avg_quality: number | null };
}
export interface PlanItem {
  day_offset: number; time: string; platform: Platform; content_type: ContentType;
  objective: Objective; theme: string; angle: string;
}
export interface CampaignPlan { name: string; summary: string; items: PlanItem[] }
export interface PlanRequest {
  profile_id: number; goal: string; start_date: string; duration_days: number; platforms: Platform[];
  posts_per_week: number; language: Language; product_id: number | null;
}
export interface PhotoAnalysis {
  product_name: string; description: string; features: string[]; colors: string[]; style: string;
  use_cases: string[]; audience: string; photo_quality: string; photo_tip: string; image_prompt: string;
}
export interface AnalyzedPhoto { photo_url: string; analysis: PhotoAnalysis; provider: string }
export interface AgentStep { tool: string; detail: string; ok: boolean; ms?: number }
export interface Health {
  status: string; llm_provider: string; llm_model: string; embedding: string; image_provider: string;
  judge_enabled: boolean;
  engagement_model: { trained: boolean; synthetic_data: boolean | null; f1_macro: number | null; roc_auc: number | null; n_samples: number | null };
}

export const mediaUrl = (path: string) => (path.startsWith("http") ? path : `${API_URL}${path}`);

export const token = {
  get: () => (typeof window === "undefined" ? null : localStorage.getItem(TOKEN_KEY)),
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function raw(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  if (!(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const t = token.get();
  if (t) headers.set("Authorization", `Bearer ${t}`);

  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "Impossible de joindre l'API. Le backend est-il lancé ?");
  }
  if (res.status === 401 && !path.startsWith("/auth/")) {
    token.clear();
    if (typeof window !== "undefined") window.location.href = "/login";
  }
  if (!res.ok) {
    let msg = `Erreur ${res.status}`;
    try {
      const data = await res.json();
      msg = typeof data.detail === "string" ? data.detail
        : Array.isArray(data.detail) ? data.detail.map((d: { msg: string }) => d.msg).join(" · ") : msg;
    } catch { /* corps non JSON */ }
    throw new ApiError(res.status, msg);
  }
  return res;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await raw(path, init);
  return res.status === 204 ? (undefined as T) : res.json();
}

const json = (data: unknown) => JSON.stringify(data);
const qs = (params: Record<string, string | number | boolean | undefined | null>) => {
  const q = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => v !== undefined && v !== null && v !== "" && q.set(k, String(v)));
  return q.size ? `?${q}` : "";
};
const upload = (file: File) => { const f = new FormData(); f.append("file", file); return f; };

export const api = {
  register: (email: string, password: string, full_name: string) =>
    request<{ access_token: string }>("/auth/register", { method: "POST", body: json({ email, password, full_name }) }),
  login: (email: string, password: string) =>
    request<{ access_token: string }>("/auth/login", { method: "POST", body: json({ email, password }) }),
  me: () => request<{ id: number; email: string; full_name: string }>("/auth/me"),
  health: () => request<Health>("/health"),

  // Profils
  profiles: () => request<Profile[]>("/profiles"),
  createProfile: (data: Partial<Profile>) => request<Profile>("/profiles", { method: "POST", body: json(data) }),
  updateProfile: (id: number, data: Partial<Profile>) =>
    request<Profile>(`/profiles/${id}`, { method: "PATCH", body: json(data) }),
  uploadLogo: (id: number, file: File) =>
    request<Profile>(`/profiles/${id}/logo`, { method: "POST", body: upload(file) }),
  addProduct: (pid: number, data: Partial<Product>) =>
    request<Product>(`/profiles/${pid}/products`, { method: "POST", body: json(data) }),
  deleteProduct: (pid: number, id: number) => request<void>(`/profiles/${pid}/products/${id}`, { method: "DELETE" }),
  addAudience: (pid: number, data: Partial<Audience>) =>
    request<Audience>(`/profiles/${pid}/audiences`, { method: "POST", body: json(data) }),
  deleteAudience: (pid: number, id: number) => request<void>(`/profiles/${pid}/audiences/${id}`, { method: "DELETE" }),

  // Identité de marque (RAG)
  brandDocs: (pid: number) => request<BrandDocument[]>(`/profiles/${pid}/brand`),
  addBrandText: (pid: number, text: string, title = "", source_type: "texte" | "post" = "texte") =>
    request<BrandDocument>(`/profiles/${pid}/brand/text`, { method: "POST", body: json({ text, title, source_type }) }),
  addBrandUrl: (pid: number, url: string) =>
    request<BrandDocument>(`/profiles/${pid}/brand/url`, { method: "POST", body: json({ url }) }),
  addBrandPdf: (pid: number, file: File) =>
    request<BrandDocument>(`/profiles/${pid}/brand/pdf`, { method: "POST", body: upload(file) }),
  deleteBrandDoc: (pid: number, id: number) => request<void>(`/profiles/${pid}/brand/${id}`, { method: "DELETE" }),
  searchBrand: (pid: number, query: string) =>
    request<{ score: number; document_id: number; text: string }[]>(`/profiles/${pid}/brand/search`,
      { method: "POST", body: json({ query }) }),

  // Génération
  generate: (data: {
    profile_id: number; content_type: ContentType; platform: Platform; objective: Objective;
    language: Language; product_id?: number | null; instructions?: string; variants?: number; use_rag?: boolean;
    photo?: PhotoAnalysis | null;
  }) => request<GenerateResult>("/generate", { method: "POST", body: json(data) }),
  analyzePhoto: (profile_id: number, file: File) => {
    const f = upload(file);
    f.append("profile_id", String(profile_id));
    return request<AnalyzedPhoto>("/photos/analyze", { method: "POST", body: f });
  },
  regenerate: (contentId: number, instruction: string) =>
    request<GenerateResult>(`/contents/${contentId}/regenerate`, { method: "POST", body: json({ instruction }) }),
  visual: (data: { profile_id: number; platform: Platform; image_prompt: string; headline: string; provider?: string; base_image?: string | null }) =>
    request<{ path: string; provider: string; warning: string }>("/visuals", { method: "POST", body: json(data) }),

  // Contenus
  saveContent: (data: {
    profile_id: number; type: ContentType; platform: Platform; language: Language; objective: Objective;
    body: ContentBody; product_id?: number | null; log_id?: number; selected_variant?: number; image_url?: string;
  }) => request<Content>("/contents", { method: "POST", body: json(data) }),
  contents: (params: Record<string, string | number | boolean | undefined | null> = {}) =>
    request<Content[]>(`/contents${qs(params)}`),
  updateContent: (id: number, data: Partial<Pick<Content, "body" | "status" | "scheduled_at" | "is_favorite" | "image_url">>) =>
    request<Content>(`/contents/${id}`, { method: "PATCH", body: json(data) }),
  evaluateContent: (id: number) => request<Content>(`/contents/${id}/evaluate`, { method: "POST" }),
  newVisual: (id: number) => request<Content>(`/contents/${id}/visual`, { method: "POST" }),
  deleteContent: (id: number) => request<void>(`/contents/${id}`, { method: "DELETE" }),
  stats: (profile_id?: number) => request<Stats>(`/contents/stats${qs({ profile_id })}`),
  preferences: (profile_id: number) => request<LearnedPreferences>(`/profiles/${profile_id}/preferences`),
  // Étude utilisateurs (critères 8.5)
  studySetup: (profile_id: number) => request<StudySetup>(`/study/setup${qs({ profile_id })}`),
  studySessions: (profile_id: number) => request<StudySession[]>(`/study/sessions${qs({ profile_id })}`),
  studySummary: (profile_id: number) => request<StudySummary>(`/study/summary${qs({ profile_id })}`),
  saveStudySession: (data: StudySessionIn) =>
    request<StudySession>("/study/sessions", { method: "POST", body: json(data) }),
  deleteStudySession: (id: number) => request<void>(`/study/sessions/${id}`, { method: "DELETE" }),
  studyReport: async (profile_id: number) => {
    const res = await raw(`/study/report.md${qs({ profile_id })}`);
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "etude-utilisateurs.md";
    a.click();
    URL.revokeObjectURL(a.href);
  },
  exportCsv: async (params: { profile_id?: number; campaign_id?: number }) => {
    const res = await raw(`/contents/export.csv${qs(params)}`);
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "calendrier-marketgen.csv";
    a.click();
    URL.revokeObjectURL(a.href);
  },

  // Campagnes et agent
  campaigns: (profile_id: number) => request<Campaign[]>(`/campaigns${qs({ profile_id })}`),
  createCampaign: (data: { profile_id: number; name: string; objective: Objective; description?: string }) =>
    request<Campaign>("/campaigns", { method: "POST", body: json(data) }),
  updateCampaign: (id: number, data: Partial<Pick<Campaign, "name" | "status" | "description">>) =>
    request<Campaign>(`/campaigns/${id}`, { method: "PATCH", body: json(data) }),
  deleteCampaign: (id: number, deleteContents = false) =>
    request<void>(`/campaigns/${id}${qs({ delete_contents: deleteContents })}`, { method: "DELETE" }),
  planCampaign: (data: PlanRequest) =>
    request<{ start_date: string; plan: CampaignPlan }>("/campaigns/agent/plan", { method: "POST", body: json(data) }),
  applyPlan: (data: PlanRequest & { plan: CampaignPlan; with_visuals: boolean }) =>
    request<{ campaign: Campaign; steps: AgentStep[] }>("/campaigns/agent/apply", { method: "POST", body: json(data) }),
};

// ---------- Étude utilisateurs ----------
export interface StudyContent { id: number; platform: Platform; language: Language; type: ContentType; body: ContentBody }
export interface StudySetup {
  brief: string; tool_first: boolean; sus_items: string[]; contents: StudyContent[]; min_contents: number;
}
export interface StudySessionIn {
  profile_id: number; tester: string; tool_first: boolean;
  time_without_s: number | null; time_with_s: number | null; text_without: string; text_with: string;
  ratings: { content_id: number; rating: number }[]; sus: number[]; comment: string;
}
export interface StudySession {
  id: number; tester: string; tool_first: boolean; time_without_s: number | null; time_with_s: number | null;
  n_ratings: number; sus_score: number | null; comment: string; created_at: string;
}
export interface StudyObjective { target: number; value: number | null; met: boolean | null }
export interface StudySummary {
  n_sessions: number;
  quality: { mean: number | null; n_ratings: number };
  judge_correlation: { spearman: number | null; pearson: number | null; n_contents: number };
  time: { median_without_s: number | null; median_with_s: number | null; mean_reduction: number | null; n: number };
  sus: { mean: number | null; sd: number | null; min: number | null; max: number | null; n: number };
  objectives: Record<"quality" | "judge_correlation" | "time_reduction" | "sus", StudyObjective>;
}
