"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Sparkles } from "lucide-react";
import { api, token } from "@/lib/api";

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
    <main className="grid min-h-screen lg:grid-cols-2">
      <section className="hidden flex-col justify-between bg-ink p-12 text-paper lg:flex">
        <div className="flex items-center gap-2 text-lg font-semibold">
          <Sparkles className="h-5 w-5 text-clay-500" /> MarketGen AI
        </div>
        <div>
          <p className="font-display text-4xl leading-tight">
            Vos publications, dans le ton de votre marque, en quelques secondes.
          </p>
          <p className="mt-4 max-w-md text-stone-400">
            Instagram, Facebook, LinkedIn, TikTok — en français, en arabe et en darija.
          </p>
        </div>
        <p className="text-sm text-stone-500">Projet EMSI · IA & Data Science</p>
      </section>

      <section className="flex items-center justify-center p-6">
        <form onSubmit={submit} className="w-full max-w-sm space-y-4">
          <h1 className="font-display text-3xl">{isLogin ? "Connexion" : "Créer un compte"}</h1>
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
            {!isLogin && <p className="mt-1 text-xs text-stone-500">8 caractères minimum.</p>}
          </div>
          {error && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
          <button className="btn-primary w-full" disabled={loading}>
            {loading ? "Patientez…" : isLogin ? "Se connecter" : "Créer mon compte"}
          </button>
          <p className="text-center text-sm text-stone-600">
            {isLogin ? "Pas encore de compte ? " : "Déjà inscrit ? "}
            <Link className="font-medium text-clay-600 hover:underline" href={isLogin ? "/register" : "/login"}>
              {isLogin ? "S'inscrire" : "Se connecter"}
            </Link>
          </p>
        </form>
      </section>
    </main>
  );
}
