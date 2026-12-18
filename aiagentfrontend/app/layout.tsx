
import type { Metadata } from "next";
import { Inter, Sora } from "next/font/google";
import "./globals.css";
 
// Same fonts as papacademy.in: Inter for text, Sora for headings
const font = Inter({ subsets: ["latin"], variable: "--font-sans", display: "swap" });
const heading = Sora({ subsets: ["latin"], variable: "--font-heading", weight: ["500", "600", "700"], display: "swap" });
 
export const metadata: Metadata = {
  title: "PAPACADEMY Social Media",
  description: "AI Social Media Agent Studio",
};
 
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" data-theme="light" className={`${font.variable} ${heading.variable} light`} suppressHydrationWarning>
      <head>
        {/* Light (white + navy + teal) is the default. Dark only if the user picked it in Settings. */}
        <script dangerouslySetInnerHTML={{ __html: `try{var t=localStorage.getItem("sf-theme-v2");var d=t==="dark"||(t==="system"&&matchMedia("(prefers-color-scheme: dark)").matches);var e=document.documentElement;e.dataset.theme=d?"dark":"light";e.classList.toggle("dark",d);e.classList.toggle("light",!d)}catch(_){}` }} />
      </head>
      <body className="font-sans antialiased">{children}</body>
    </html>
  );
}