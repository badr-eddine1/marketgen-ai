"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, token } from "@/lib/api";
import { Khatam, ZelligePattern } from "./Khatam";

export default function AuthForm({ mode }: { mode: "login" | "register" }) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const isLogin = mode === "login";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = isLogin ? await api.login(email, password) : await api.register(email, password, fullName);
      token.set(res.access_token);
      router.replace(isLogin ? "/" : "/profil");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <section className="relative hidden overflow-hidden bg-ink text-white lg:block">
        <ZelligePattern id="auth-zellige" className="absolute inset-0 text-maj-500 opacity-60" />
        {/* Halo safran derrière le motif, en bas à gauche */}
        <div className="absolute -bottom-40 -left-24 h-[28rem] w-[28rem] rounded-full bg-maj-500 opacity-40 blur-3xl" />
        <div className="relative flex h-full flex-col justify-between p-12">
          <div className="flex items-center gap-2.5 text-white">
            <Khatam size={28} className="text-maj-200" />
            <span className="font-display text-xl font-semibold">MarketGen</span>
          </div>

          <div className="max-w-lg rounded-2xl bg-ink/85 p-8 ring-1 ring-white/10 backdrop-blur-sm">
            <p className="font-display text-[2.6rem] font-semibold leading-[1.05]" style={{ fontVariationSettings: '"wdth" 80, "opsz" 96' }}>
              Le contenu qui parle comme votre marque.
            </p>
            <p dir="rtl" lang="ar" className="mt-3 text-2xl font-medium text-saffron">
              محتوى كيهضر بحال الماركة ديالك
            </p>
            <p className="mt-6 text-[15px] leading-relaxed text-maj-100">
              Publications, slogans et scripts pour Instagram, Facebook, LinkedIn et TikTok,
              en français, en arabe ou en darija.
            </p>
          </div>

          <p className="text-sm text-maj-200">Projet de fin d&apos;année — EMSI Marrakech</p>
        </div>
      </section>

      <section className="flex items-center justify-center p-6 sm:p-10">
        <form onSubmit={submit} className="w-full max-w-[22rem] space-y-5">
          <div className="flex items-center gap-2 lg:hidden">
            <Khatam size={26} className="text-maj-500" />
            <span className="font-display text-xl font-semibold">MarketGen</span>
          </div>
          <div>
            <h1 className="text-[2rem] font-semibold leading-tight">{isLogin ? "Bon retour" : "Créer votre atelier"}</h1>
            <p className="mt-1 text-sm text-sand-500">
              {isLogin ? "Connectez-vous pour retrouver vos campagnes." : "Un compte, plusieurs marques."}
            </p>
          </div>
          {!isLogin && (
            <div>
              <label className="label" htmlFor="name">Nom complet</label>
              <input id="name" className="input" value={fullName} onChange={(e) => setFullName(e.target.value)} />
            </div>
          )}
          <div>
            <label className="label" htmlFor="email">Email</label>
            <input id="email" type="email" required className="input" value={email}
              onChange={(e) => setEmail(e.target.value)} autoComplete="email" />
          </div>
          <div>
            <label className="label" htmlFor="password">Mot de passe</label>
            <input id="password" type="password" required minLength={isLogin ? 1 : 8} className="input"
              value={password} onChange={(e) => setPassword(e.target.value)}
              autoComplete={isLogin ? "current-password" : "new-password"} />
            {!isLogin && <p className="mt-1.5 text-xs text-sand-500">8 caractères minimum.</p>}
          </div>
          {error && <p role="alert" className="rounded-[9px] border border-rose/30 bg-rose/5 px-3 py-2 text-sm text-rose">{error}</p>}
          <button className="btn-primary w-full py-2.5" disabled={loading}>
            {loading ? "Un instant…" : isLogin ? "Se connecter" : "Créer mon compte"}
          </button>
          <p className="text-sm text-sand-600">
            {isLogin ? "Pas encore de compte ? " : "Déjà inscrit ? "}
            <Link className="font-medium text-maj-500 underline decoration-maj-200 underline-offset-4 hover:decoration-maj-500"
              href={isLogin ? "/register" : "/login"}>
              {isLogin ? "Créer un compte" : "Se connecter"}
            </Link>
          </p>
        </form>
      </section>
    </main>
  );
}
