import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";

// Polices embarquées (licence OFL) : fonctionnent hors ligne.
// Readex Pro couvre le latin ET l'arabe : la darija s'affiche dans la même famille.
const readex = localFont({
  src: "../fonts/ReadexPro.woff2",
  variable: "--font-readex",
  weight: "160 700",
  display: "swap",
});
const bricolage = localFont({
  src: "../fonts/BricolageGrotesque.woff2",
  variable: "--font-bricolage",
  weight: "200 800",
  display: "swap",
});

export const metadata: Metadata = {
  title: "MarketGen AI",
  description: "Atelier de contenu marketing pour les réseaux sociaux, en français, arabe et darija",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr" className={`${readex.variable} ${bricolage.variable}`}>
      <body className="min-h-screen font-sans">{children}</body>
    </html>
  );
}
