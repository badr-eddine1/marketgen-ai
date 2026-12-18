"use client";

import { Clock, Sparkles, TrendingDown, TrendingUp } from "lucide-react";
import type { Engagement, EngagementLabel, Score } from "@/lib/api";
import { WEEKDAYS } from "@/lib/labels";

const scoreColor = (s: number) => (s >= 8 ? "var(--color-mint)" : s >= 6.5 ? "var(--color-saffron)" : "var(--color-rose)");

/** Jauge circulaire du score sur 10. */
export function ScoreRing({ score, size = 40 }: { score: number | null | undefined; size?: number }) {
  if (score == null) return null;
  const color = scoreColor(score);
  return (
    <span className="relative inline-flex shrink-0 items-center justify-center rounded-full"
      style={{ width: size, height: size, background: `conic-gradient(${color} ${score * 36}deg, var(--color-sand-200) 0)` }}
      role="img" aria-label={`Score ${score.toFixed(1)} sur 10`}>
      <span className="absolute rounded-full bg-white" style={{ inset: size > 32 ? 4 : 3 }} />
      <span className="relative font-display font-semibold tabular-nums" style={{ fontSize: size * 0.32 }}>{score.toFixed(1)}</span>
    </span>
  );
}

const LEVELS: Record<EngagementLabel, number> = { faible: 1, moyen: 2, eleve: 3 };
const LEVEL_COLOR: Record<EngagementLabel, string> = { faible: "bg-rose", moyen: "bg-saffron", eleve: "bg-mint" };

/** Niveau d'engagement prédit, affiché comme un indicateur de signal à 3 barres. */
export function SignalBars({ level, className = "" }: { level: EngagementLabel | null | undefined; className?: string }) {
  if (!level) return null;
  const n = LEVELS[level];
  return (
    <span className={`inline-flex items-end gap-[2px] ${className}`} role="img" aria-label={`Engagement ${level}`}>
      {[1, 2, 3].map((i) => (
        <span key={i} className={`w-[4px] rounded-sm ${i <= n ? LEVEL_COLOR[level] : "bg-sand-300"}`} style={{ height: 5 + i * 4 }} />
      ))}
    </span>
  );
}

/** Score de qualité du juge IA (IA-5) avec le détail par critère. */
export function ScorePanel({ score }: { score: Score | null; compact?: boolean }) {
  if (!score) return null;
  const criteria = Object.entries(score.criteria);
  return (
    <details className="group rounded-[11px] border border-sand-200 bg-white text-sm">
      <summary className="flex cursor-pointer list-none items-center gap-3 px-3 py-2.5">
        <ScoreRing score={score.total} size={38} />
        <span className="min-w-0 flex-1">
          <span className="block font-medium">
            Qualité évaluée par l&apos;IA
            {score.refined && (
              <span className="chip ml-2 bg-mint/15 text-mint" title={`Score avant autocorrection : ${score.refined.before.toFixed(1)}`}>
                améliorée {score.refined.before.toFixed(1)} → {score.refined.after.toFixed(1)}
              </span>
            )}
          </span>
          {score.suggestion && <span className="block truncate text-xs text-sand-500">{score.suggestion}</span>}
        </span>
        <span className="text-xs text-maj-500 group-open:hidden">Détail</span>
      </summary>
      <div className="space-y-3 border-t border-sand-100 px-3 py-3">
        <ul className="grid gap-y-2">
          {criteria.map(([key, c]) => (
            <li key={key} className="grid grid-cols-[minmax(9rem,1fr)_6rem_2rem] items-center gap-3 text-xs">
              <span className="text-sand-700">
                {c.label}
                {c.source === "llm" && <Sparkles className="ml-1 inline h-3 w-3 text-maj-500" aria-label="évalué par l'IA" />}
              </span>
              <span className="h-1.5 rounded-full bg-sand-100">
                <span className="block h-1.5 rounded-full" style={{ width: `${c.score * 10}%`, background: scoreColor(c.score) }} />
              </span>
              <span className="text-right tabular-nums text-sand-700">{c.score.toFixed(1)}</span>
            </li>
          ))}
        </ul>
        {score.suggestion && (
          <p className="rounded-[8px] bg-maj-50 px-3 py-2 text-xs text-maj-700">{score.suggestion}</p>
        )}
        <p className="text-[11px] text-sand-500">
          <Sparkles className="inline h-3 w-3 text-maj-500" /> jugé par le modèle de langage ; les autres critères sont mesurés.
          {!score.judge && " Le juge IA n'a pas répondu : score calculé sur les critères mesurés seulement."}
          {score.judges && score.judges.length > 0 && (
            <> Juge{score.judges.length > 1 ? "s" : ""} : {score.judges.map((j) => j.split(":").pop()).join(", ")}
              {score.judge_spread != null && ` (écart entre juges : ${score.judge_spread.toFixed(1)})`}.</>
          )}
          {score.refined && " Cette variante a été réécrite automatiquement à partir de la critique du juge."}
        </p>
      </div>
    </details>
  );
}

/** Prédiction d'engagement (IA-7) avec les facteurs explicatifs SHAP et le meilleur créneau. */
export function EngagementPanel({ engagement }: { engagement: Engagement | null }) {
  if (!engagement) return null;
  const best = engagement.best_slot;
  return (
    <details className="group rounded-[11px] border border-sand-200 bg-white text-sm">
      <summary className="flex cursor-pointer list-none items-center gap-3 px-3 py-2.5">
        <span className="flex h-[38px] w-[38px] shrink-0 items-center justify-center rounded-full bg-sand-100">
          <SignalBars level={engagement.label} />
        </span>
        <span className="min-w-0 flex-1">
          <span className="flex items-center gap-1.5 font-medium">
            Engagement prédit : {engagement.label_fr.toLowerCase()}
            {engagement.validated && <span className="chip bg-mint/15 text-mint">données réelles</span>}
          </span>
          <span className="block text-xs text-sand-500">
            Confiance {Math.round(engagement.probabilities[engagement.label] * 100)} %
            {best && `, idéal le ${WEEKDAYS[best.weekday]} à ${best.hour} h`}
          </span>
        </span>
        <span className="text-xs text-maj-500 group-open:hidden">Pourquoi ?</span>
      </summary>
      <div className="space-y-3 border-t border-sand-100 px-3 py-3 text-xs">
        <ul className="space-y-1.5">
          {engagement.factors.map((f) => (
            <li key={f.feature} className="flex items-center gap-2">
              {f.effect === "positif"
                ? <TrendingUp className="h-3.5 w-3.5 shrink-0 text-mint" />
                : <TrendingDown className="h-3.5 w-3.5 shrink-0 text-rose" />}
              <span className="text-sand-700">{f.description}</span>
            </li>
          ))}
        </ul>
        {best && (
          <p className="flex items-center gap-1.5 text-sand-700">
            <Clock className="h-3.5 w-3.5" /> Meilleur créneau estimé : <strong className="text-ink">{WEEKDAYS[best.weekday]} à {best.hour} h</strong>
          </p>
        )}
        <p className="text-[11px] text-sand-500">
          {engagement.model_note ?? "Estimation indicative : à utiliser comme repère, pas comme une prévision."}
        </p>
      </div>
    </details>
  );
}
