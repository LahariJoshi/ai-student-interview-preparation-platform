"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import {
  FileText,
  Code2,
  Mic,
  Compass,
  BarChart2,
  User,
  Settings,
  LogOut,
  X,
  PanelLeftClose,
  PanelLeftOpen,
  Brain,
} from "lucide-react";

interface SidebarProps {
  isOpen?: boolean;
  onClose?: () => void;
  isCollapsed?: boolean;
  onToggleCollapse?: () => void;
}

interface FloatingTooltip {
  label: string;
  top: number;
  left: number;
}

export default function Sidebar({
  isOpen = false,
  onClose,
  isCollapsed = false,
  onToggleCollapse,
}: SidebarProps) {
  const pathname = usePathname();
  const { user, avatarUrl, logout } = useAuth();
  const [tooltip, setTooltip] = useState<FloatingTooltip | null>(null);
  const prevPathnameRef = useRef(pathname);

  const navItems = [
    { label: "Resume Analysis", href: "/resume", icon: FileText },
    { label: "Coding Practice", href: "/coding", icon: Code2 },
    { label: "AI Mock Interview", href: "/interview", icon: Mic },
    { label: "Learning Recommendations", href: "/recommendations", icon: Compass },
    { label: "Performance Dashboard", href: "/dashboard", icon: BarChart2 },
    { label: "Profile", href: "/profile", icon: User },
    { label: "Settings", href: "/settings", icon: Settings },
  ];

  const displayName = user?.full_name ? user.full_name.toUpperCase() : "STUDENT USER";
  const displayEmail = user?.email || "student@college.edu";

  // Lock background scroll and support Escape key while mobile drawer is open
  useEffect(() => {
    if (!isOpen) return;

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose?.();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen, onClose]);

  // Close mobile drawer automatically if route changes
  useEffect(() => {
    if (prevPathnameRef.current !== pathname) {
      prevPathnameRef.current = pathname;
      if (isOpen) {
        onClose?.();
      }
    }
  }, [pathname, isOpen, onClose]);

  // Hide collapsed tooltips whenever sidebar expands
  useEffect(() => {
    if (!isCollapsed) {
      setTooltip(null);
    }
  }, [isCollapsed]);

  const showCollapsedTooltip = (label: string, target: HTMLElement) => {
    if (!isCollapsed) return;
    if (typeof window !== "undefined" && window.innerWidth < 1024) return;
    const rect = target.getBoundingClientRect();
    setTooltip({
      label,
      top: rect.top + rect.height / 2,
      left: rect.right + 12,
    });
  };

  const hideCollapsedTooltip = () => {
    setTooltip(null);
  };

  return (
    <>
      {/* Mobile Backdrop */}
      {isOpen && (
        <div
          className="fixed inset-0 bg-black/50 z-40 lg:hidden backdrop-blur-sm transition-opacity"
          onClick={onClose}
          aria-hidden="true"
        />
      )}

      {/* Vertical Navigation Sidebar */}
      <aside
        aria-label="Primary sidebar navigation"
        className={`fixed lg:sticky top-0 left-0 z-50 h-screen w-72 ${
          isCollapsed ? "lg:w-20 lg:px-2.5" : "lg:w-72 lg:px-4"
        } px-4 bg-[#0D3557] dark:bg-[#081526] dark:border-r dark:border-[#1E324B] text-white flex flex-col justify-between py-5 overflow-x-hidden transition-[width,transform,padding,background-color] duration-300 ease-in-out motion-reduce:transition-none shrink-0 select-none ${
          isOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        }`}
      >
        <div className="flex flex-col space-y-5 min-h-0 flex-1">
          {/* Top Utility Controls: Desktop Collapse/Expand Toggle & Mobile Close */}
          <div
            className={`flex items-center ${
              isCollapsed ? "justify-between lg:justify-center" : "justify-between"
            }`}
          >
            {/* Compact Brand Mark shown in utility row */}
            <div
              className={`flex items-center gap-2 ${
                isCollapsed ? "lg:hidden" : ""
              }`}
            >
              <div className="w-7 h-7 rounded-lg bg-[#123E63] dark:bg-[#11243D] border border-[#1E5685]/70 dark:border-[#1E324B] flex items-center justify-center shrink-0">
                <Brain className="w-4 h-4 text-[#F5A623]" />
              </div>
              <span className="text-xs font-bold tracking-wide text-[#BCD3E6]">
                InterviewReady <span className="text-[#F5A623]">AI</span>
              </span>
            </div>

            <div className="flex items-center gap-1.5">
              {/* Desktop Collapse / Expand Toggle Button */}
              {onToggleCollapse && (
                <button
                  type="button"
                  onClick={onToggleCollapse}
                  className="hidden lg:inline-flex items-center justify-center p-2 rounded-xl text-[#BCD3E6] hover:text-white hover:bg-[#123E63] dark:hover:bg-[#11243D] active:scale-95 transition focus:outline-none focus-visible:ring-2 focus-visible:ring-[#F5A623] focus-visible:ring-offset-2 focus-visible:ring-offset-[#0D3557]"
                  aria-label={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
                  aria-expanded={!isCollapsed}
                  title={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
                >
                  {isCollapsed ? (
                    <PanelLeftOpen className="w-4 h-4" />
                  ) : (
                    <PanelLeftClose className="w-4 h-4" />
                  )}
                </button>
              )}

              {/* Close button for mobile */}
              {onClose && (
                <button
                  type="button"
                  onClick={onClose}
                  className="lg:hidden p-1.5 rounded-lg text-slate-300 hover:text-white hover:bg-[#123E63] transition focus:outline-none focus-visible:ring-2 focus-visible:ring-[#F5A623]"
                  aria-label="Close Sidebar"
                >
                  <X className="w-5 h-5" />
                </button>
              )}
            </div>
          </div>

          {/* Top Brand & Profile Avatar */}
          <div
            className={`flex flex-col items-center text-center relative pb-4 border-b border-[#1A4B75]/50 dark:border-[#1E324B] transition-all duration-300 ${
              isCollapsed ? "lg:pb-3" : ""
            }`}
          >
            {/* Circular Profile Avatar */}
            <div
              title={isCollapsed ? `${displayName} (${displayEmail})` : undefined}
              className={`rounded-full bg-[#123E63] dark:bg-[#11243D] border-[#1E5685] dark:border-[#244166] flex items-center justify-center shadow-lg overflow-hidden transition-all duration-300 ${
                isCollapsed
                  ? "w-20 h-20 border-4 mb-3 lg:w-11 lg:h-11 lg:border-2 lg:mb-1.5"
                  : "w-20 h-20 border-4 mb-3"
              }`}
            >
              {avatarUrl ? (
                <img
                  src={avatarUrl}
                  alt={user?.full_name || "Student avatar"}
                  className="w-full h-full object-cover"
                />
              ) : (
                <div
                  className={`rounded-full bg-white flex items-center justify-center text-[#0D3557] transition-all duration-300 ${
                    isCollapsed
                      ? "w-14 h-14 lg:w-8 lg:h-8"
                      : "w-14 h-14"
                  }`}
                >
                  <User
                    className={`stroke-[2.2] ${
                      isCollapsed ? "w-8 h-8 lg:w-4 lg:h-4" : "w-8 h-8"
                    }`}
                  />
                </div>
              )}
            </div>

            {/* Compact Brand Badge when collapsed on desktop */}
            {isCollapsed && (
              <div
                className="hidden lg:inline-flex items-center justify-center px-2 py-0.5 rounded-full bg-[#123E63]/80 dark:bg-[#11243D] border border-[#1A4B75] dark:border-[#1E324B] text-[10px] font-bold text-[#F5A623]"
                title="InterviewReady AI"
              >
                AI
              </div>
            )}

            {/* User Name in Bold Uppercase & Email */}
            <div className={isCollapsed ? "lg:hidden" : ""}>
              <h2 className="text-lg font-bold tracking-wider text-white font-mono">
                {displayName}
              </h2>
              <p className="text-xs text-[#8AAEC8] mt-0.5 truncate max-w-[220px]">
                {displayEmail}
              </p>

              {/* Application Subtitle Badge */}
              <div className="mt-2.5 inline-block px-3 py-1 rounded-full bg-[#123E63]/80 dark:bg-[#11243D] border border-[#1A4B75] dark:border-[#1E324B] text-[11px] text-[#BCD3E6]">
                <span className="text-[#F5A623] font-semibold">InterviewReady</span> AI
              </div>
            </div>
          </div>

          {/* Navigation Links */}
          <nav
            aria-label="Workspace sections"
            className="space-y-1.5 overflow-y-auto flex-1 pr-0.5"
          >
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive =
                item.href === "/"
                  ? pathname === "/"
                  : pathname === item.href || pathname.startsWith(item.href + "/");

              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => onClose?.()}
                  onMouseEnter={(e) => showCollapsedTooltip(item.label, e.currentTarget)}
                  onMouseLeave={hideCollapsedTooltip}
                  onFocus={(e) => showCollapsedTooltip(item.label, e.currentTarget)}
                  onBlur={hideCollapsedTooltip}
                  aria-label={item.label}
                  aria-current={isActive ? "page" : undefined}
                  title={isCollapsed ? item.label : undefined}
                  className={`flex items-center rounded-xl text-sm font-medium transition-all focus:outline-none focus-visible:ring-2 focus-visible:ring-[#F5A623] ${
                    isCollapsed
                      ? "gap-3.5 px-4 py-2.5 lg:justify-center lg:gap-0 lg:px-0 lg:py-2.5"
                      : "gap-3.5 px-4 py-2.5"
                  } ${
                    isActive
                      ? "bg-[#123E63] dark:bg-[#163459] text-white shadow-md border-l-4 border-[#F5A623] font-semibold"
                      : "text-[#BCD3E6] hover:bg-[#123E63]/50 dark:hover:bg-[#11243D] hover:text-white"
                  }`}
                >
                  <Icon
                    className={`w-4 h-4 shrink-0 ${
                      isActive ? "text-[#F5A623]" : "text-[#8AAEC8]"
                    }`}
                  />
                  <span className={`capitalize truncate ${isCollapsed ? "lg:hidden" : ""}`}>
                    {item.label}
                  </span>
                </Link>
              );
            })}
          </nav>
        </div>

        {/* Footer Logout & Status */}
        <div className="pt-4 border-t border-[#1A4B75]/50 dark:border-[#1E324B] flex flex-col gap-2">
          {user ? (
            <button
              type="button"
              onClick={() => logout()}
              onMouseEnter={(e) => showCollapsedTooltip("Sign Out", e.currentTarget)}
              onMouseLeave={hideCollapsedTooltip}
              onFocus={(e) => showCollapsedTooltip("Sign Out", e.currentTarget)}
              onBlur={hideCollapsedTooltip}
              aria-label="Sign Out"
              title={isCollapsed ? "Sign Out" : undefined}
              className={`flex items-center rounded-xl text-sm text-[#8AAEC8] hover:text-red-300 hover:bg-red-950/20 transition w-full focus:outline-none focus-visible:ring-2 focus-visible:ring-[#F5A623] ${
                isCollapsed
                  ? "gap-3 px-4 py-2 lg:justify-center lg:gap-0 lg:px-0"
                  : "gap-3 px-4 py-2"
              }`}
            >
              <LogOut className="w-4 h-4 text-red-400 shrink-0" />
              <span className={isCollapsed ? "lg:hidden" : ""}>Sign Out</span>
            </button>
          ) : (
            <Link
              href="/login"
              onMouseEnter={(e) => showCollapsedTooltip("Sign In", e.currentTarget)}
              onMouseLeave={hideCollapsedTooltip}
              onFocus={(e) => showCollapsedTooltip("Sign In", e.currentTarget)}
              onBlur={hideCollapsedTooltip}
              aria-label="Sign In"
              title={isCollapsed ? "Sign In" : undefined}
              className={`flex items-center justify-center gap-2 rounded-xl text-sm bg-[#F5A623] text-white font-semibold hover:bg-[#E09212] transition shadow-md focus:outline-none focus-visible:ring-2 focus-visible:ring-white ${
                isCollapsed ? "px-4 py-2.5 lg:px-0 lg:py-2.5" : "px-4 py-2.5"
              }`}
            >
              <User className={`w-4 h-4 shrink-0 ${isCollapsed ? "hidden lg:block" : "hidden"}`} />
              <span className={isCollapsed ? "lg:hidden" : ""}>Sign In</span>
            </Link>
          )}

          <div
            className={`text-[10px] text-center text-[#8AAEC8]/60 mt-1 ${
              isCollapsed ? "lg:hidden" : ""
            }`}
          >
            v1.0 &bull; Major Project &copy; 2026
          </div>
        </div>
      </aside>

      {/* Floating Desktop Tooltip for Collapsed Sidebar Items (rendered outside transformed aside to prevent clipping) */}
      {isCollapsed && tooltip && (
        <div
          role="tooltip"
          style={{ top: tooltip.top, left: tooltip.left }}
          className="hidden lg:flex fixed -translate-y-1/2 z-[60] pointer-events-none items-center px-3 py-1.5 rounded-lg bg-[#09253F] dark:bg-slate-900 text-white text-xs font-semibold shadow-xl border border-[#1E5685]/70 dark:border-slate-700 whitespace-nowrap"
        >
          {tooltip.label}
        </div>
      )}
    </>
  );
}
