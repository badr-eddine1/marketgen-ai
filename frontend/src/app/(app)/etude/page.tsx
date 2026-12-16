"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Check, Download, ExternalLink, Pause, Play, Trash2, UserPlus } from "lucide-react";
import Link from "next/link";
import { useProfiles } from "@/components/AppShell";
import ContentPreview from "@/components/ContentPreview";
import {
  api, type StudyObjective, type StudySession, type StudySetup, type StudySummary,
} from "@/lib/api";

const RATING_LABELS = ["Inutilisable", "Faible", "Correct", "Bon", "Publiable tel quel"];
const SUS_SCALE = ["Pas du tout d'accord", "", "", "", "Tout à fait d'accord"];
const MIN_TEXT = 40;

type Step = "testeur" | "tache1" | "tache2" | "notation" | "sus" | "fin";
const STEPS: { key: Step; label: string }[] = [
  { key: "testeur", label: "Testeur" }, { key: "tache1", label: "Tâche 1" }, { key: "tache2", label: "Tâche 2" },
  { key: "notation", label: "Notation" }, { key: "sus", label: "Questionnaire" }, { key: "fin", label: "Fin" },
];

const fmtTime = (s: number | null) =>
  s == null ? "—" : `${Math.floor(s / 60)} min ${String(Math.round(s % 60)).padStart(2, "0")} s`;

export default function EtudePage() {
  const { current } = useProfiles();
  const [setup, setSetup] = useState<StudySetup | null>(null);
  const [sessions, setSessions] = useState<StudySession[]>([]);
  const [summary, setSummary] = useState<StudySummary | null>(null);
  const [running, setRunning] = useState(false);

  const load = useCallback(async () => {
    if (!current) return;
    const [s, l, m] = await Promise.all([
      api.studySetup(current.id), api.studySessions(current.id), api.studySummary(current.id),
    ]);
    setSetup(s); setSessions(l); setSummary(m);
  }, [current]);

  useEffect(() => { load(); }, [load]);

  if (!current || !setup) return null;

  if (running) {
    return (
      <Passation profileId={current.id} brand={current.name} setup={setup}
        onDone={async () => { setRunning(false); await load(); }} onCancel={() => setRunning(false)} />
    );
  }

  const enough = setup.contents.length >= setup.min_contents;

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl">Étude utilisateurs</h1>
          <p className="mt-1 text-sand-600">
            Mesure les 4 critères du cahier des charges que seuls de vrais testeurs peuvent valider.
          </p>
        </div>
        <div className="flex gap-2">
          <button className="btn-ghost" disabled={!sessions.length} onClick={() => api.studyReport(current.id)}>
            <Download className="h-4 w-4" /> Rapport (.md)
          </button>
          <button className="btn-primary" disabled={!enough} onClick={() => setRunning(true)}>
            <UserPlus className="h-4 w-4" /> Nouvelle passation
          </button>
        </div>
      </header>

      {!enough && (
        <div className="card border-saffron/60 bg-saffron/10 text-sm">
          Il faut au moins {setup.min_contents} contenus enregistrés avec un score de qualité pour la notation
          (actuellement {setup.contents.length}). Génère des posts variés dans{" "}
          <Link href="/generer" className="font-medium text-maj-600 underline">Générer</Link> et enregistre-les,
          y compris quelques variantes moins bien notées.
        </div>
      )}

      {summary && <Results summary={summary} />}

      <section className="card">
        <h2 className="font-display text-lg">Passations ({sessions.length})</h2>
        {sessions.length === 0 ? (
          <p className="mt-2 text-sm text-sand-600">
            Aucune passation pour l&apos;instant. Visez 5 à 10 testeurs, environ 20 minutes chacun.
          </p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-sand-600">
                <tr>
                  <th className="py-2 pr-3 font-medium">Testeur</th>
                  <th className="py-2 pr-3 font-medium">Ordre</th>
                  <th className="py-2 pr-3 font-medium">Sans l&apos;outil</th>
                  <th className="py-2 pr-3 font-medium">Avec l&apos;outil</th>
                  <th className="py-2 pr-3 font-medium">SUS</th>
                  <th className="py-2 pr-3 font-medium">Commentaire</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {sessions.map((s) => (
                  <tr key={s.id} className="border-t border-sand-200 align-top">
                    <td className="py-2 pr-3 font-medium">{s.tester}</td>
                    <td className="py-2 pr-3 text-sand-600">{s.tool_first ? "outil d'abord" : "sans d'abord"}</td>
                    <td className="py-2 pr-3 tabular-nums">{fmtTime(s.time_without_s)}</td>
                    <td className="py-2 pr-3 tabular-nums">{fmtTime(s.time_with_s)}</td>
                    <td className="py-2 pr-3 tabular-nums">{s.sus_score ?? "—"}</td>
                    <td className="max-w-xs py-2 pr-3 text-sand-600">{s.comment || "—"}</td>
                    <td className="py-2 text-right">
                      <button aria-label={`Supprimer la passation de ${s.tester}`} className="p-1 text-sand-500 hover:text-rose"
                        onClick={async () => { await api.deleteStudySession(s.id); await load(); }}>
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <details className="card text-sm">
        <summary className="cursor-pointer font-medium">Protocole à suivre avec chaque testeur</summary>
        <ol className="mt-3 list-decimal space-y-1.5 pl-5 text-sand-700">
          <li>Installe le testeur seul devant le PC et explique qu&apos;on teste l&apos;outil, pas lui.</li>
          <li>Ne l&apos;aide pas pendant les tâches chronométrées, sauf blocage complet (note-le en commentaire).</li>
          <li>L&apos;ordre des deux tâches alterne automatiquement d&apos;un testeur à l&apos;autre.</li>
          <li>Pour la tâche avec l&apos;outil, il peut générer, choisir une variante, la retoucher, puis coller le
            texte final.</li>
          <li>La notation est à l&apos;aveugle : les scores du juge IA ne sont jamais montrés.</li>
          <li>Termine par le questionnaire SUS et une question ouverte : « Qu&apos;est-ce qui vous a gêné ? »</li>
        </ol>
      </details>
    </div>
  );
}

function Results({ summary }: { summary: StudySummary }) {
  const o = summary.objectives;
  return (
    <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <Tile title="Qualité perçue" objective={o.quality} target="≥ 4 / 5"
        value={o.quality.value == null ? null : `${o.quality.value.toFixed(2)} / 5`}
        detail={`${summary.quality.n_ratings} notes`} />
      <Tile title="Fiabilité du juge" objective={o.judge_correlation} target="Spearman ≥ 0,6"
        value={o.judge_correlation.value == null ? null : o.judge_correlation.value.toFixed(2)}
        detail={`${summary.judge_correlation.n_contents} contenus notés`} />
      <Tile title="Gain de temps" objective={o.time_reduction} target="≥ 60 %"
        value={o.time_reduction.value == null ? null : `${Math.round(o.time_reduction.value * 100)} %`}
        detail={summary.time.n ? `${fmtTime(summary.time.median_without_s)} → ${fmtTime(summary.time.median_with_s)}` : "0 testeur"} />
      <Tile title="Satisfaction (SUS)" objective={o.sus} target="≥ 70"
        value={o.sus.value == null ? null : `${o.sus.value} / 100`}
        detail={`${summary.sus.n} questionnaires`} />
    </section>
  );
}

function Tile({ title, value, target, detail, objective }: {
  title: string; value: string | null; target: string; detail: string; objective: StudyObjective;
}) {
  const badge = objective.met == null
    ? <span className="chip bg-sand-100 text-sand-600">à mesurer</span>
    : objective.met
      ? <span className="chip bg-mint/15 text-mint">atteint</span>
      : <span className="chip bg-rose/10 text-rose">non atteint</span>;
  return (
    <div className="card">
      <div className="flex items-start justify-between gap-2">
        <h3 className="text-sm font-medium text-sand-700">{title}</h3>
        {badge}
      </div>
      <p className="mt-3 font-display text-2xl tabular-nums">{value ?? "—"}</p>
      <p className="mt-1 text-xs text-sand-600">Objectif {target} · {detail}</p>
    </div>
  );
}

// ---------- Passation ----------

function useStopwatch() {
  const [elapsed, setElapsed] = useState(0);
  const [running, setRunning] = useState(false);
  const startRef = useRef<number | null>(null);
  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => setElapsed((Date.now() - (startRef.current ?? Date.now())) / 1000), 250);
    return () => clearInterval(id);
  }, [running]);
  return {
    elapsed, running,
    start: () => { startRef.current = Date.now() - elapsed * 1000; setRunning(true); },
    stop: () => {
      const total = (Date.now() - (startRef.current ?? Date.now())) / 1000;
      setElapsed(total); setRunning(false); return total;
    },
  };
}

function Passation({ profileId, brand, setup, onDone, onCancel }: {
  profileId: number; brand: string; setup: StudySetup; onDone: () => void; onCancel: () => void;
}) {
  const [step, setStep] = useState<Step>("testeur");
  const [tester, setTester] = useState("");
  const [times, setTimes] = useState<{ with: number | null; without: number | null }>({ with: null, without: null });
  const [texts, setTexts] = useState({ with: "", without: "" });
  const [ratings, setRatings] = useState<Record<number, number>>({});
  const [sus, setSus] = useState<(number | null)[]>(Array(10).fill(null));
  const [comment, setComment] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  // Ordre aléatoire des contenus, propre à chaque testeur
  const contents = useMemo(() => [...setup.contents].sort(() => Math.random() - 0.5), [setup.contents]);
  const order: ("with" | "without")[] = setup.tool_first ? ["with", "without"] : ["without", "with"];

  const save = async () => {
    setSaving(true); setError("");
    try {
      await api.saveStudySession({
        profile_id: profileId, tester: tester.trim(), tool_first: setup.tool_first,
        time_without_s: times.without, time_with_s: times.with, text_without: texts.without, text_with: texts.with,
        ratings: Object.entries(ratings).map(([id, r]) => ({ content_id: Number(id), rating: r })),
        sus: sus as number[], comment,
      });
      setStep("fin");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Enregistrement impossible");
    } finally {
      setSaving(false);
    }
  };

  const current = STEPS.findIndex((s) => s.key === step);

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <header className="flex items-center justify-between gap-3">
        <h1 className="font-display text-2xl">Passation{tester ? ` · ${tester}` : ""}</h1>
        {step !== "fin" && <button className="btn-ghost" onClick={onCancel}>Abandonner</button>}
      </header>

      <ol className="flex flex-wrap gap-2 text-xs" aria-label="Étapes">
        {STEPS.map((s, i) => (
          <li key={s.key} aria-current={i === current ? "step" : undefined}
            className={`chip ${i < current ? "bg-mint/15 text-mint" : i === current ? "bg-maj-500 text-white" : "bg-sand-100 text-sand-600"}`}>
            {i < current && <Check className="mr-1 h-3 w-3" />}{s.label}
          </li>
        ))}
      </ol>

      {step === "testeur" && (
        <section className="card space-y-4">
          <div>
            <label className="label" htmlFor="tester">Prénom ou pseudonyme du testeur</label>
            <input id="tester" className="input" value={tester} onChange={(e) => setTester(e.target.value)}
              placeholder="Ex. Sara" maxLength={80} />
          </div>
          <p className="text-sm text-sand-600">
            Environ 20 minutes : deux rédactions chronométrées
            ({setup.tool_first ? "avec l'outil puis sans" : "sans l'outil puis avec"}), la notation de{" "}
            {contents.length} posts et un questionnaire de 10 questions. Aucune donnée personnelle n&apos;est
            enregistrée en dehors de ce prénom.
          </p>
          <button className="btn-primary" disabled={!tester.trim()} onClick={() => setStep("tache1")}>Commencer</button>
        </section>
      )}

      {(step === "tache1" || step === "tache2") && (
        <Task key={step} mode={order[step === "tache1" ? 0 : 1]} brief={setup.brief}
          onFinish={(seconds, text) => {
            const mode = order[step === "tache1" ? 0 : 1];
            setTimes((t) => ({ ...t, [mode]: seconds }));
            setTexts((t) => ({ ...t, [mode]: text }));
            setStep(step === "tache1" ? "tache2" : "notation");
          }} />
      )}

      {step === "notation" && (
        <section className="space-y-4">
          <div className="card text-sm">
            Note chaque post comme si tu étais le responsable de la marque :{" "}
            <strong>le publierais-tu ?</strong> 1 = inutilisable, 5 = publiable tel quel.
          </div>
          {contents.map((c, i) => (
            <div key={c.id} className="card space-y-3">
              <p className="text-xs font-medium text-sand-600">Post {i + 1} / {contents.length}</p>
              <ContentPreview body={c.body} platform={c.platform} language={c.language} brand={brand} />
              <div role="radiogroup" aria-label={`Note du post ${i + 1}`} className="flex flex-wrap gap-2">
                {RATING_LABELS.map((label, k) => (
                  <button key={k} role="radio" aria-checked={ratings[c.id] === k + 1}
                    onClick={() => setRatings((r) => ({ ...r, [c.id]: k + 1 }))}
                    className={`rounded-[10px] border px-3 py-1.5 text-sm transition-colors ${ratings[c.id] === k + 1
                      ? "border-maj-500 bg-maj-500 text-white" : "border-sand-300 bg-white hover:border-maj-200"}`}>
                    <span className="font-semibold tabular-nums">{k + 1}</span> · {label}
                  </button>
                ))}
              </div>
            </div>
          ))}
          <button className="btn-primary" disabled={Object.keys(ratings).length < contents.length}
            onClick={() => setStep("sus")}>
            Continuer ({Object.keys(ratings).length} / {contents.length} notés)
          </button>
        </section>
      )}

      {step === "sus" && (
        <section className="card space-y-5">
          <p className="text-sm text-sand-600">
            Pour chaque affirmation, réponds spontanément de 1 (pas du tout d&apos;accord) à 5 (tout à fait d&apos;accord).
          </p>
          {setup.sus_items.map((item, i) => (
            <fieldset key={i} className="space-y-2 border-t border-sand-200 pt-4 first:border-0 first:pt-0">
              <legend className="text-sm font-medium">{i + 1}. {item}</legend>
              <div className="flex items-center gap-2">
                {[1, 2, 3, 4, 5].map((v) => (
                  <label key={v} title={SUS_SCALE[v - 1] || undefined}
                    className={`flex h-9 w-9 cursor-pointer items-center justify-center rounded-full border text-sm tabular-nums transition-colors ${sus[i] === v
                      ? "border-maj-500 bg-maj-500 text-white" : "border-sand-300 bg-white hover:border-maj-200"}`}>
                    <input type="radio" name={`sus-${i}`} value={v} className="sr-only" checked={sus[i] === v}
                      onChange={() => setSus((s) => s.map((x, k) => (k === i ? v : x)))} />
                    {v}
                  </label>
                ))}
              </div>
            </fieldset>
          ))}
          <div className="border-t border-sand-200 pt-4">
            <label className="label" htmlFor="comment">Qu&apos;est-ce qui t&apos;a gêné ou plu ? (facultatif)</label>
            <textarea id="comment" className="input min-h-20" value={comment} onChange={(e) => setComment(e.target.value)} />
          </div>
          {error && <p className="text-sm text-rose">{error}</p>}
          <button className="btn-primary" disabled={sus.some((v) => v == null) || saving} onClick={save}>
            {saving ? "Enregistrement…" : "Terminer et enregistrer"}
          </button>
        </section>
      )}

      {step === "fin" && (
        <section className="card space-y-3 text-center">
          <p className="font-display text-xl">Merci {tester} !</p>
          <p className="text-sm text-sand-600">
            Sans l&apos;outil : {fmtTime(times.without)} · avec l&apos;outil : {fmtTime(times.with)}
          </p>
          <button className="btn-primary" onClick={onDone}>Voir les résultats</button>
        </section>
      )}
    </div>
  );
}

function Task({ mode, brief, onFinish }: {
  mode: "with" | "without"; brief: string; onFinish: (seconds: number, text: string) => void;
}) {
  const watch = useStopwatch();
  const [text, setText] = useState("");
  const started = watch.running || watch.elapsed > 0;
  const withTool = mode === "with";

  const start = () => {
    watch.start();
    if (withTool) window.open("/generer", "_blank", "noopener");
  };

  return (
    <section className="card space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="font-display text-lg">{withTool ? "Rédaction avec MarketGen AI" : "Rédaction sans l'outil"}</h2>
          <p className="mt-1 text-sm text-sand-600">
            {withTool
              ? "Un onglet « Générer » s'ouvre : génère, choisis une variante, retouche-la si besoin, puis colle le texte final ici."
              : "Rédige le post toi-même, sans IA ni recherche en ligne."}
          </p>
        </div>
        <span className={`font-display text-2xl tabular-nums ${watch.running ? "text-maj-600" : "text-sand-500"}`}
          aria-live="off">
          {Math.floor(watch.elapsed / 60)}:{String(Math.floor(watch.elapsed % 60)).padStart(2, "0")}
        </span>
      </div>

      <blockquote className="rounded-[10px] border-l-4 border-saffron bg-saffron/10 p-3 text-sm">{brief}</blockquote>

      {!started ? (
        <button className="btn-primary" onClick={start}>
          {withTool ? <ExternalLink className="h-4 w-4" /> : <Play className="h-4 w-4" />} Démarrer le chronomètre
        </button>
      ) : (
        <>
          <div>
            <label className="label" htmlFor={`texte-${mode}`}>{withTool ? "Texte final copié depuis l'outil" : "Ton post"}</label>
            <textarea id={`texte-${mode}`} className="input min-h-44" value={text} onChange={(e) => setText(e.target.value)}
              disabled={!watch.running} />
          </div>
          <div className="flex flex-wrap items-center gap-3">
            {watch.running ? (
              <button className="btn-primary" disabled={text.trim().length < MIN_TEXT}
                onClick={() => onFinish(watch.stop(), text)}>
                <Check className="h-4 w-4" /> J&apos;ai terminé
              </button>
            ) : (
              <button className="btn-ghost" onClick={watch.start}><Play className="h-4 w-4" /> Reprendre</button>
            )}
            {watch.running && (
              <button className="btn-ghost" onClick={() => watch.stop()}><Pause className="h-4 w-4" /> Pause</button>
            )}
            {text.trim().length < MIN_TEXT && (
              <span className="text-xs text-sand-600">Au moins {MIN_TEXT} caractères</span>
            )}
          </div>
        </>
      )}
    </section>
  );
}
