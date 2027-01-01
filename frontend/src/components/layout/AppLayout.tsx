"use client";

import React, { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import Sidebar from "./Sidebar";
import Header from "./Header";
import AuthThemeSwitcher from "./AuthThemeSwitcher";

const SIDEBAR_COLLAPSED_KEY = "interviewready_sidebar_collapsed";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(SIDEBAR_COLLAPSED_KEY);
      if (saved === "true") {
        setSidebarCollapsed(true);
      }
    } catch {
      // Ignore storage access errors in restricted contexts
    }
  }, []);

  const handleToggleCollapse = () => {
    setSidebarCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem(SIDEBAR_COLLAPSED_KEY, String(next));
      } catch {
        // Ignore storage access errors in restricted contexts
      }
      return next;
    });
  };

  // Authentication and recovery pages use focused clean layout
  const isAuthPage =
    pathname === "/login" ||
    pathname === "/register" ||
    pathname === "/forgot-password" ||
    pathname === "/reset-password";

  if (isAuthPage) {
    return (
      <div className="min-h-screen bg-[#F1F3F6] dark:bg-[#070E17] text-[#202B38] dark:text-slate-100 flex flex-col p-4 sm:p-6 transition-colors">
        <div className="w-full max-w-6xl mx-auto flex items-center justify-end pb-4">
          <AuthThemeSwitcher />
        </div>
        <div className="flex-1 flex flex-col justify-center items-center">
          <div className="w-full max-w-md">
            {children}
          </div>
        </div>
      </div>
    );
  }

  // Standalone Home Page renders independent full-width layout without sidebar
  if (pathname === "/") {
    return (
      <div className="min-h-screen bg-[#F8FAFC] dark:bg-[#070E17] text-[#202B38] dark:text-slate-100 font-sans antialiased flex flex-col transition-colors">
        {children}
      </div>
    );
  }

  // Authenticated workspace and platform modules (Dashboard, Resume, Coding, Interview, Recommendations, Profile, Settings)
  return (
    <div className="min-h-screen bg-[#E5EBF2] dark:bg-[#070E17] p-2 sm:p-4 md:p-6 lg:p-8 flex items-center justify-center font-sans antialiased text-[#202B38] dark:text-slate-100 transition-colors">
      {/* Centered spacious rounded outer container with subtle shadows */}
      <div className="w-full max-w-[1600px] min-h-[92vh] bg-[#F1F3F6] dark:bg-[#0B1522] rounded-[24px] sm:rounded-[28px] lg:rounded-[32px] shadow-shell overflow-hidden flex flex-col lg:flex-row border border-[#E5E9EF] dark:border-[#1E324B] relative transition-colors">
        {/* Navy Left Sidebar */}
        <Sidebar
          isOpen={sidebarOpen}
          onClose={() => setSidebarOpen(false)}
          isCollapsed={sidebarCollapsed}
          onToggleCollapse={handleToggleCollapse}
        />

        {/* Main Light/Dark Workspace Area */}
        <div className="flex-1 flex flex-col min-w-0 bg-[#F1F3F6] dark:bg-[#0B1522] overflow-x-hidden transition-colors">
          <Header
            onMenuToggle={() => setSidebarOpen(true)}
            isMobileMenuOpen={sidebarOpen}
          />

          <main className="flex-1 p-4 sm:p-6 md:p-8">
            {children}
          </main>
        </div>
      </div>
    </div>
  );
}
