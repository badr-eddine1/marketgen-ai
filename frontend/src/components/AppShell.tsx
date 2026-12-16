"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { Building2, ClipboardCheck, CalendarDays, ChevronDown, FileText, LayoutDashboard, LogOut, Megaphone, Wand2 } from "lucide-react";
import { Khatam, ZelligePattern } from "./Khatam";
import { api, token, type Health, type Profile } from "@/lib/api";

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
  { href: "/calendrier", label: "Calendrier", icon: CalendarDays },
  { href: "/campagnes", label: "Campagnes", icon: Megaphone },
  { href: "/profil", label: "Profil & marque", icon: Building2 },
  { href: "/etude", label: "Étude utilisateurs", icon: ClipboardCheck },
];

const CURRENT_KEY = "marketgen_profile";

export default function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [ready, setReady] = useState(false);
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [currentId, setCurrentIdState] = useState<number | null>(null);
  const [health, setHealth] = useState<Health | null>(null);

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
    api.health().then(setHealth).catch(() => setHealth(null));
  }, [reload, router]);

  const setCurrentId = (id: number) => {
    localStorage.setItem(CURRENT_KEY, String(id));
    setCurrentIdState(id);
  };

  const current = profiles.find((p) => p.id === currentId) ?? null;

  if (!ready) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Khatam size={36} className="animate-spin text-maj-500 [animation-duration:2.4s] motion-reduce:animate-none" />
      </div>
    );
  }

  return (
    <Ctx.Provider value={{ profiles, current, setCurrentId, reload }}>
      <div className="flex min-h-screen flex-col md:flex-row">
        <aside className="relative flex shrink-0 flex-col gap-6 overflow-hidden bg-ink p-4 text-white md:sticky md:top-0 md:h-screen md:w-64 md:p-5">
          <ZelligePattern id="side-zellige"
            className="pointer-events-none absolute inset-x-0 bottom-0 hidden h-56 text-maj-500 opacity-35 [mask-image:linear-gradient(to_top,black,transparent)] md:block" />

          <Link href="/" className="relative flex items-center gap-2.5">
            <Khatam size={26} className="text-maj-200" />
            <span className="font-display text-xl font-semibold tracking-tight">MarketGen</span>
          </Link>

          {profiles.length > 0 && (
            <div className="relative">
              <label className="mb-1.5 block text-xs text-maj-200" htmlFor="profile-switch">Marque active</label>
              <div className="relative">
                <select id="profile-switch" value={current?.id ?? ""}
                  onChange={(e) => setCurrentId(Number(e.target.value))}
                  className="w-full appearance-none rounded-[9px] border border-white/15 bg-white/5 py-2 pl-3 pr-8 text-sm font-medium text-white outline-none focus:border-saffron">
                  {profiles.map((p) => <option key={p.id} value={p.id} className="text-ink">{p.name}</option>)}
                </select>
                <ChevronDown className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-maj-200" />
              </div>
            </div>
          )}

          <nav className="relative -mx-1 flex gap-0.5 overflow-x-auto md:flex-col">
            {NAV.map(({ href, label, icon: Icon }) => {
              const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
              return (
                <Link key={href} href={href} aria-current={active ? "page" : undefined}
                  className={`relative flex items-center gap-2.5 whitespace-nowrap rounded-[9px] px-3 py-2 text-sm transition-colors ${
                    active ? "bg-white/10 font-medium text-white" : "text-maj-100/75 hover:bg-white/5 hover:text-white"}`}>
                  {active && <span className="absolute -left-1 top-1.5 bottom-1.5 hidden w-1 rounded-full bg-saffron md:block" />}
                  <Icon className={`h-4 w-4 ${active ? "text-saffron" : ""}`} /> {label}
                </Link>
              );
            })}
          </nav>

          <div className="relative mt-auto hidden space-y-4 md:block">
            {health && (
              <dl className="space-y-1 rounded-[10px] bg-ink/80 p-3 text-xs ring-1 ring-white/10 backdrop-blur-sm">
                <Engine label="Rédaction" value={health.llm_provider === "mock" ? "mode démo" : health.llm_model} />
                <Engine label="Mémoire de marque" value={health.embedding.startsWith("local") ? "locale" : health.embedding.split("-")[0]} />
                <Engine label="Visuels" value={health.image_provider === "template" ? "graphiques" : health.image_provider} />
              </dl>
            )}
            <button className="flex w-full items-center gap-2 rounded-[9px] px-3 py-2 text-sm text-maj-100/75 transition-colors hover:bg-white/5 hover:text-white"
              onClick={() => { token.clear(); router.replace("/login"); }}>
              <LogOut className="h-4 w-4" /> Se déconnecter
            </button>
          </div>
        </aside>

        <main className="min-w-0 flex-1 p-4 md:p-8 lg:p-10">
          {profiles.length === 0 && pathname !== "/profil" ? (
            <div className="card mx-auto mt-16 max-w-lg p-8">
              <Khatam size={34} className="text-maj-500" />
              <h1 className="mt-4 text-2xl font-semibold">Présentez-nous votre marque</h1>
              <p className="mt-2 text-sand-600">
                Activité, ton, produits : l&apos;IA s&apos;appuie sur ce profil pour écrire comme vous.
              </p>
              <Link href="/profil" className="btn-primary mt-6">Créer le profil de ma marque</Link>
            </div>
          ) : children}
        </main>
      </div>
    </Ctx.Provider>
  );
}

function Engine({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-2">
      <dt className="text-maj-200">{label}</dt>
      <dd className="truncate font-medium text-white">{value}</dd>
    </div>
  );
}
