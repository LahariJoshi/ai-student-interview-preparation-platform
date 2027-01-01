"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { useAuth } from "@/context/AuthContext";
import { useTheme } from "@/context/ThemeContext";
import { Menu, Sun, Moon, BarChart2, Home } from "lucide-react";

interface HeaderProps {
  onMenuToggle: () => void;
  isMobileMenuOpen?: boolean;
  title?: string;
  subtitle?: string;
}

export default function Header({
  onMenuToggle,
  isMobileMenuOpen = false,
  title,
  subtitle,
}: HeaderProps) {
  const { user, avatarUrl } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [greeting, setGreeting] = useState("Welcome");

  useEffect(() => {
    const hour = new Date().getHours();
    if (hour < 12) setGreeting("Good morning");
    else if (hour < 17) setGreeting("Good afternoon");
    else setGreeting("Good evening");
  }, []);

  const firstName = user?.full_name ? user.full_name.split(" ")[0] : "Student";
  const displayTitle = title || `${greeting}, ${firstName}!`;
  const displaySubtitle = subtitle || "Let's work towards your interview goals today.";

  return (
    <header className="w-full flex items-center justify-between py-4 px-4 sm:px-6 md:px-8 border-b border-[#E5E9EF] dark:border-[#1E324B] bg-transparent transition-colors">
      {/* Title & Greeting */}
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          onClick={onMenuToggle}
          className="lg:hidden p-2 rounded-xl text-[#123E63] dark:text-slate-200 hover:bg-white dark:hover:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B] shadow-sm transition shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#F5A623]"
          aria-label="Open Sidebar"
          aria-expanded={isMobileMenuOpen}
        >
          <Menu className="w-5 h-5" />
        </button>

        <div className="min-w-0">
          <h1 className="text-xl sm:text-2xl font-bold text-[#202B38] dark:text-slate-100 tracking-tight truncate">
            {displayTitle}
          </h1>
          <p className="text-xs sm:text-sm text-[#8993A0] dark:text-slate-400 mt-0.5 font-normal truncate">
            {displaySubtitle}
          </p>
        </div>
      </div>

      {/* Right Actions: Theme Switcher, Performance Shortcut, Avatar */}
      <div className="flex items-center gap-2.5 shrink-0">
        <button
          type="button"
          onClick={toggleTheme}
          className="p-2.5 rounded-full bg-white dark:bg-[#111F31] text-[#123E63] dark:text-amber-300 hover:text-[#F5A623] dark:hover:text-amber-200 hover:shadow-md border border-[#E5E9EF] dark:border-[#1E324B] transition shadow-sm"
          aria-label={theme === "dark" ? "Switch to Light Mode" : "Switch to Dark Mode"}
          title={theme === "dark" ? "Switch to Light Mode" : "Switch to Dark Mode"}
        >
          {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
        </button>

        <Link
          href="/"
          className="inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-2 rounded-full bg-white dark:bg-[#111F31] text-[#123E63] dark:text-slate-200 hover:text-[#F5A623] border border-[#E5E9EF] dark:border-[#1E324B] text-xs font-semibold shadow-sm transition focus:outline-none focus-visible:ring-2 focus-visible:ring-[#F5A623]"
          title="Go to Home Page"
          aria-label="Home"
        >
          <Home className="w-3.5 h-3.5 text-[#F5A623]" />
          <span className="hidden sm:inline">Home</span>
        </Link>

        <Link
          href="/dashboard"
          className="hidden sm:inline-flex items-center gap-1.5 px-3 py-2 rounded-full bg-white dark:bg-[#111F31] text-[#123E63] dark:text-slate-200 hover:text-[#F5A623] border border-[#E5E9EF] dark:border-[#1E324B] text-xs font-semibold shadow-sm transition"
          title="Open Performance Dashboard"
        >
          <BarChart2 className="w-3.5 h-3.5 text-[#F5A623]" />
          <span>Analytics</span>
        </Link>

        {/* User Profile Chip */}
        {user ? (
          <Link
            href="/profile"
            className="flex items-center gap-2.5 p-1.5 pr-3 rounded-full bg-white dark:bg-[#111F31] hover:bg-slate-50 dark:hover:bg-[#172A42] border border-[#E5E9EF] dark:border-[#1E324B] shadow-sm transition"
          >
            <div className="w-8 h-8 rounded-full bg-[#123E63] flex items-center justify-center text-white text-xs font-bold uppercase overflow-hidden">
              {avatarUrl ? (
                <img
                  src={avatarUrl}
                  alt={user.full_name}
                  className="w-full h-full object-cover"
                />
              ) : (
                firstName.charAt(0)
              )}
            </div>
            <span className="text-xs font-semibold text-[#202B38] dark:text-slate-100 hidden sm:inline-block max-w-[120px] truncate">
              {user.full_name}
            </span>
          </Link>
        ) : (
          <Link
            href="/login"
            className="text-xs font-semibold px-4 py-2 rounded-full bg-[#123E63] text-white hover:bg-[#0D3557] transition shadow-sm"
          >
            Sign In
          </Link>
        )}
      </div>
    </header>
  );
}
