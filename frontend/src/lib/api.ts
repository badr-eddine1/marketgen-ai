// Client HTTP de l'API FastAPI + types partagés.
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const TOKEN_KEY = "marketgen_token";

export type Platform = "instagram" | "facebook" | "linkedin" | "tiktok";
export type ContentType = "post" | "slogan" | "description" | "script" | "legende";
export type Objective = "notoriete" | "vente" | "promotion" | "engagement" | "lancement";
export type Language = "fr" | "ar" | "en" | "darija" | "darija_latin";
export type Tone = "professionnel" | "amical" | "humoristique" | "luxe" | "jeune" | "inspirant";
export type ContentStatus = "brouillon" | "pret" | "planifie" | "publie";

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
export interface Variant { index: number; body: ContentBody; char_count: number; warnings: string[] }
export interface GenerateResult {
  log_id: number; provider: string; model: string; platform: Platform;
  content_type: ContentType; language: Language; variants: Variant[];
}
export interface Content {
  id: number; profile_id: number; campaign_id: number | null; product_id: number | null;
  type: ContentType; platform: Platform; language: Language; objective: Objective;
  body: ContentBody; status: ContentStatus; scheduled_at: string | null;
  quality_score: number | null; engagement_pred: string | null; is_favorite: boolean;
  created_at: string; updated_at: string;
}
export interface Stats {
  total: number; generations: number;
  by_status: Record<string, number>; by_platform: Record<string, number>; by_type: Record<string, number>;
}

export const token = {
  get: () => (typeof window === "undefined" ? null : localStorage.getItem(TOKEN_KEY)),
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json");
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
  return res.status === 204 ? (undefined as T) : res.json();
}

const body = (data: unknown) => JSON.stringify(data);

export const api = {
  register: (email: string, password: string, full_name: string) =>
    request<{ access_token: string }>("/auth/register", { method: "POST", body: body({ email, password, full_name }) }),
  login: (email: string, password: string) =>
    request<{ access_token: string }>("/auth/login", { method: "POST", body: body({ email, password }) }),
  me: () => request<{ id: number; email: string; full_name: string }>("/auth/me"),

  profiles: () => request<Profile[]>("/profiles"),
  createProfile: (data: Partial<Profile>) => request<Profile>("/profiles", { method: "POST", body: body(data) }),
  updateProfile: (id: number, data: Partial<Profile>) =>
    request<Profile>(`/profiles/${id}`, { method: "PATCH", body: body(data) }),
  addProduct: (pid: number, data: Partial<Product>) =>
    request<Product>(`/profiles/${pid}/products`, { method: "POST", body: body(data) }),
  deleteProduct: (pid: number, id: number) =>
    request<void>(`/profiles/${pid}/products/${id}`, { method: "DELETE" }),
  addAudience: (pid: number, data: Partial<Audience>) =>
    request<Audience>(`/profiles/${pid}/audiences`, { method: "POST", body: body(data) }),
  deleteAudience: (pid: number, id: number) =>
    request<void>(`/profiles/${pid}/audiences/${id}`, { method: "DELETE" }),

  generate: (data: {
    profile_id: number; content_type: ContentType; platform: Platform; objective: Objective;
    language: Language; product_id?: number | null; instructions?: string; variants?: number;
  }) => request<GenerateResult>("/generate", { method: "POST", body: body(data) }),
  regenerate: (contentId: number, instruction: string) =>
    request<GenerateResult>(`/contents/${contentId}/regenerate`, { method: "POST", body: body({ instruction }) }),

  saveContent: (data: {
    profile_id: number; type: ContentType; platform: Platform; language: Language; objective: Objective;
    body: ContentBody; product_id?: number | null; log_id?: number; selected_variant?: number;
  }) => request<Content>("/contents", { method: "POST", body: body(data) }),
  contents: (params: Record<string, string | number | boolean | undefined> = {}) => {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => v !== undefined && v !== "" && q.set(k, String(v)));
    return request<Content[]>(`/contents${q.size ? `?${q}` : ""}`);
  },
  updateContent: (id: number, data: Partial<Pick<Content, "body" | "status" | "scheduled_at" | "is_favorite">>) =>
    request<Content>(`/contents/${id}`, { method: "PATCH", body: body(data) }),
  deleteContent: (id: number) => request<void>(`/contents/${id}`, { method: "DELETE" }),
  stats: () => request<Stats>("/contents/stats"),
  health: () => request<{ status: string; llm_provider: string; llm_model: string }>("/health"),
};
