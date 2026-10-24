"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { Building2, FileText, LayoutDashboard, LogOut, Sparkles, Wand2 } from "lucide-react";
import { api, token, type Profile } from "@/lib/api";

interface ProfileCtx {
  profiles: Profile[];
  current: Profile | null;
  setCurrentId: (id: number) => void;
  reload: () => Promise<void>;
}

const Ctx = createContext<ProfileCtx | null>(null);

export function useProfiles() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useProfiles doit être utilisé dans AppShell");
  return ctx;
}

const NAV = [
  { href: "/", label: "Tableau de bord", icon: LayoutDashboard },
  { href: "/generer", label: "Générer", icon: Wand2 },
  { href: "/contenus", label: "Mes contenus", icon: FileText },
  { href: "/profil", label: "Profil entreprise", icon: Building2 },
];

const CURRENT_KEY = "marketgen_profile";

export default function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [ready, setReady] = useState(false);
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [currentId, setCurrentIdState] = useState<number | null>(null);
  const [provider, setProvider] = useState("");

  const reload = useCallback(async () => {
    const list = await api.profiles();
    setProfiles(list);
    setCurrentIdState((prev) => {
      const saved = prev ?? Number(localStorage.getItem(CURRENT_KEY));
      return list.some((p) => p.id === saved) ? saved : (list[0]?.id ?? null);
    });
  }, []);

  useEffect(() => {
    if (!token.get()) {
      router.replace("/login");
      return;
    }
    reload().then(() => setReady(true)).catch(() => setReady(true));
    api.health().then((h) => setProvider(h.llm_provider)).catch(() => setProvider(""));
  }, [reload, router]);

  const setCurrentId = (id: number) => {
    localStorage.setItem(CURRENT_KEY, String(id));
    setCurrentIdState(id);
  };

  const current = profiles.find((p) => p.id === currentId) ?? null;

  if (!ready) {
    return <div className="flex min-h-screen items-center justify-center text-stone-500">Chargement…</div>;
  }

  return (
    <Ctx.Provider value={{ profiles, current, setCurrentId, reload }}>
      <div className="flex min-h-screen flex-col md:flex-row">
        <aside className="flex shrink-0 flex-col gap-6 border-b border-stone-200 bg-white p-4 md:w-60 md:border-r md:border-b-0">
          <Link href="/" className="flex items-center gap-2 text-lg font-semibold">
            <Sparkles className="h-5 w-5 text-clay-500" /> MarketGen AI
          </Link>

          {profiles.length > 0 && (
            <div>
              <label className="label text-xs uppercase tracking-wide text-stone-500" htmlFor="profile-switch">
                Entreprise
              </label>
              <select id="profile-switch" className="input" value={current?.id ?? ""}
                onChange={(e) => setCurrentId(Number(e.target.value))}>
                {profiles.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </div>
          )}

          <nav className="flex gap-1 overflow-x-auto md:flex-col">
            {NAV.map(({ href, label, icon: Icon }) => {
              const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
              return (
                <Link key={href} href={href}
                  className={`flex items-center gap-2 whitespace-nowrap rounded-lg px-3 py-2 text-sm transition ${
                    active ? "bg-clay-50 font-medium text-clay-700" : "text-stone-600 hover:bg-stone-50"}`}>
                  <Icon className="h-4 w-4" /> {label}
                </Link>
              );
            })}
          </nav>

          <div className="mt-auto hidden space-y-3 md:block">
            {provider && (
              <p className="text-xs text-stone-500">
                Modèle IA : <span className="font-medium text-stone-700">{provider}</span>
                {provider === "mock" && " (démo, sans clé API)"}
              </p>
            )}
            <button className="btn-ghost w-full" onClick={() => { token.clear(); router.replace("/login"); }}>
              <LogOut className="h-4 w-4" /> Déconnexion
            </button>
          </div>
        </aside>

        <main className="flex-1 p-4 md:p-8">
          {profiles.length === 0 && pathname !== "/profil" ? (
            <div className="card mx-auto mt-16 max-w-lg text-center">
              <h1 className="font-display text-2xl">Bienvenue 👋</h1>
              <p className="mt-2 text-stone-600">
                Commencez par décrire votre entreprise : l&apos;IA s&apos;en servira pour écrire dans votre ton.
              </p>
              <Link href="/profil" className="btn-primary mt-5">Créer mon profil d&apos;entreprise</Link>
            </div>
          ) : children}
        </main>
      </div>
    </Ctx.Provider>
  );
}
