import "./globals.css";
import React from "react";
import { Inter } from "next/font/google";
import { AuthProvider } from "@/context/AuthContext";
import { ThemeProvider } from "@/context/ThemeContext";
import AppLayout from "@/components/layout/AppLayout";

const inter = Inter({
  subsets: ["latin"],
  weight: ["300", "400", "500", "600", "700", "800"],
});

export const metadata = {
  title: "InterviewReady AI — Student Interview Preparation Platform",
  description: "AI platform for college students to diagnose resume ATS scores, practice coding challenges, and conduct realistic mock interviews.",
};

const THEME_INIT_SCRIPT = `(function(){try{var p="light",r=false,c=false,d=false;var b=window.localStorage.getItem("interviewready_appearance_v1");if(b){var o=JSON.parse(b);if(o&&typeof o==="object"){if(o.theme_preference==="light"||o.theme_preference==="dark"||o.theme_preference==="system"){p=o.theme_preference;}r=Boolean(o.reduced_motion);c=Boolean(o.high_contrast);d=Boolean(o.compact_mode);}}else{var l=window.localStorage.getItem("interviewready_theme");if(l==="light"||l==="dark"||l==="system"){p=l;}}var m=p==="system"?(window.matchMedia&&window.matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"):p;var root=document.documentElement;root.classList.toggle("dark",m==="dark");root.classList.toggle("reduced-motion",r);root.classList.toggle("high-contrast",c);root.classList.toggle("compact-mode",d);}catch(e){}})();`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className={`${inter.className} bg-[#E5EBF2] dark:bg-[#070E17] text-[#202B38] dark:text-slate-100 min-h-screen transition-colors`}>
        <ThemeProvider>
          <AuthProvider>
            <AppLayout>{children}</AppLayout>
          </AuthProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
