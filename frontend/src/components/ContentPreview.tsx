import type { ContentBody, Language, Platform } from "@/lib/api";
import { mediaUrl } from "@/lib/api";
import { PLATFORMS, PLATFORM_DOT, RTL_LANGS, fullText } from "@/lib/labels";

/** Aperçu proche du rendu sur la plateforme ciblée. */
export default function ContentPreview({
  body, platform, language, brand, imageUrl,
}: { body: ContentBody; platform: Platform; language: Language; brand: string; imageUrl?: string }) {
  const rtl = RTL_LANGS.includes(language);
  return (
    <div className="overflow-hidden rounded-[11px] border border-sand-200 bg-sand-50">
      <div className="flex items-center gap-2 p-4 pb-3 text-sm">
        <span className={`h-2.5 w-2.5 rounded-full ${PLATFORM_DOT[platform]}`} />
        <span className="font-semibold">{brand}</span>
        <span className="ml-auto rounded-full bg-white px-2 py-0.5 text-xs text-sand-600 ring-1 ring-sand-200">{PLATFORMS[platform]}</span>
      </div>
      {imageUrl && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={mediaUrl(imageUrl)} alt="Visuel de la publication" className="max-h-[440px] w-full bg-ink object-contain" />
      )}
      <div className="p-4 pt-3">
        <p dir={rtl ? "rtl" : "ltr"} className="whitespace-pre-wrap text-sm leading-relaxed">
          {fullText({ ...body, hashtags: [] })}
        </p>
        {/* Les hashtags restent en ltr, même pour un texte en arabe, pour garder le « # » à gauche */}
        {body.hashtags.length > 0 && (
          <p dir="ltr" className={`mt-3 text-sm leading-relaxed text-maj-600 ${rtl ? "text-right" : ""}`}>
            {body.hashtags.join(" ")}
          </p>
        )}
        {body.scenes.length > 0 && (
          <ol className="mt-4 space-y-2 border-t border-sand-200 pt-3 text-sm">
            {body.scenes.map((s, i) => (
              <li key={i} className="grid grid-cols-[3rem_1fr] gap-2">
                <span className="font-mono text-xs text-sand-500">{s.duration_s}s</span>
                <span><span className="font-medium">{s.visual}</span><br />
                  <span dir={rtl ? "rtl" : "ltr"} className="text-sand-600">🎙 {s.voiceover}</span></span>
              </li>
            ))}
          </ol>
        )}
        {body.image_prompt && !imageUrl && (
          <p className="mt-3 border-t border-sand-200 pt-2 text-xs text-sand-500">
            <span className="font-medium">Visuel suggéré :</span> {body.image_prompt}
          </p>
        )}
      </div>
    </div>
  );
}
