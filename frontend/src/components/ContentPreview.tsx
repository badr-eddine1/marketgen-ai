import type { ContentBody, Language, Platform } from "@/lib/api";
import { PLATFORMS, RTL_LANGS, fullText } from "@/lib/labels";

const PLATFORM_DOT: Record<Platform, string> = {
  instagram: "bg-pink-500", facebook: "bg-blue-600", linkedin: "bg-sky-700", tiktok: "bg-stone-900",
};

/** Aperçu proche du rendu sur la plateforme ciblée. */
export default function ContentPreview({
  body, platform, language, brand,
}: { body: ContentBody; platform: Platform; language: Language; brand: string }) {
  const rtl = RTL_LANGS.includes(language);
  return (
    <div className="rounded-lg border border-stone-200 bg-stone-50 p-4">
      <div className="mb-3 flex items-center gap-2 text-sm">
        <span className={`h-2.5 w-2.5 rounded-full ${PLATFORM_DOT[platform]}`} />
        <span className="font-semibold">{brand}</span>
        <span className="text-stone-400">· {PLATFORMS[platform]}</span>
      </div>
      <p dir={rtl ? "rtl" : "ltr"} className="whitespace-pre-wrap text-sm leading-relaxed">
        {fullText({ ...body, hashtags: [] })}
      </p>
      {/* Les hashtags restent en ltr, même pour un texte en arabe, pour garder le « # » à gauche */}
      {body.hashtags.length > 0 && (
        <p dir="ltr" className={`mt-3 text-sm leading-relaxed text-sky-800 ${rtl ? "text-right" : ""}`}>
          {body.hashtags.join(" ")}
        </p>
      )}
      {body.scenes.length > 0 && (
        <ol className="mt-4 space-y-2 border-t border-stone-200 pt-3 text-sm">
          {body.scenes.map((s, i) => (
            <li key={i} className="grid grid-cols-[3rem_1fr] gap-2">
              <span className="font-mono text-xs text-stone-500">{s.duration_s}s</span>
              <span><span className="font-medium">{s.visual}</span><br />
                <span dir={rtl ? "rtl" : "ltr"} className="text-stone-600">🎙 {s.voiceover}</span></span>
            </li>
          ))}
        </ol>
      )}
      {body.image_prompt && (
        <p className="mt-3 border-t border-stone-200 pt-2 text-xs text-stone-500">
          <span className="font-medium">Visuel suggéré :</span> {body.image_prompt}
        </p>
      )}
    </div>
  );
}
