"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  AlertOctagon,
  Bell,
  Briefcase,
  ChevronDown,
  ChevronRight,
  Cpu,
  Database,
  FileText,
  GitFork,
  GraduationCap,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Radar,
  Receipt,
  Search,
  Settings,
  ShieldAlert,
  User as UserIcon,
  X,
} from "lucide-react";
import { ArthaLogo } from "@/components/ArthaLogo";
import { useAuth } from "@/lib/auth-context";
import { apiRequest } from "@/lib/api";
import { formatTimestamp } from "@/lib/format";

interface NotificationItem {
  id: string;
  notification_type: string;
  title: string;
  body: string;
  is_read: boolean;
  created_at: string;
}

const NAV_ITEMS = [
  { href: "/", label: "Overview", group: "Workspace", icon: LayoutDashboard, roles: ["customer", "analyst", "admin"] },
  { href: "/scam-detector", label: "Scam Checker", group: "Model 1", icon: ShieldAlert, roles: ["customer", "analyst", "admin"] },
  { href: "/scam-detector?view=history", label: "Scan History", group: "Model 1", icon: History, roles: ["customer", "analyst", "admin"] },
  { href: "/alerts", label: "Alerts", group: "Operations", icon: AlertOctagon, roles: ["customer", "analyst", "admin"] },
  { href: "/intel", label: "Threat Insights", group: "Intelligence", icon: Radar, roles: ["customer", "analyst", "admin"] },
  { href: "/scam-detector?view=education", label: "Fraud Education", group: "Model 1", icon: GraduationCap, roles: ["customer", "analyst", "admin"] },
  { href: "/scam-detector?view=status", label: "Model Status", group: "Model 1", icon: Cpu, roles: ["customer", "analyst", "admin"] },
  { href: "/cases", label: "Reports & Cases", group: "Operations", icon: FileText, roles: ["customer", "analyst", "admin"] },
  { href: "/transactions", label: "Transactions", group: "Data", icon: Receipt, roles: ["customer", "analyst", "admin"] },
  { href: "/connect", label: "CONNECT Data", group: "Data", icon: Database, roles: ["customer", "analyst", "admin"] },
  { href: "/sentinel", label: "SENTINEL Risk", group: "Intelligence", icon: Activity, roles: ["customer", "analyst", "admin"] },
  { href: "/anomalies", label: "Transaction Anomalies", group: "Intelligence", icon: Activity, roles: ["customer", "analyst", "admin"] },
  { href: "/trace", label: "TRACE Graph", group: "Intelligence", icon: GitFork, roles: ["customer", "analyst", "admin"] },
  { href: "/settings", label: "Settings", group: "System", icon: Settings, roles: ["customer", "analyst", "admin"] },
];

export function AppShell({
  title,
  breadcrumb,
  children,
}: {
  title: string;
  breadcrumb?: string;
  children: React.ReactNode;
}) {
  const { user, accessToken, isAuthenticated, isRestoring, mfaEnrollmentRequired, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchFocused, setSearchFocused] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);

  useEffect(() => {
    if (!isRestoring && !isAuthenticated) {
      router.replace("/login");
    } else if (!isRestoring && isAuthenticated && mfaEnrollmentRequired && pathname !== "/settings") {
      router.replace("/settings");
    }
  }, [isRestoring, isAuthenticated, mfaEnrollmentRequired, pathname, router]);

  useEffect(() => {
    if (!accessToken) return;
    let cancelled = false;
    apiRequest<{ items?: NotificationItem[] } | NotificationItem[]>(
      "/notifications",
      { token: accessToken }
    )
      .then((res) => {
        if (cancelled) return;
        const list = Array.isArray(res) ? res : (res.items ?? []);
        setNotifications(list);
      })
      .catch(() => {
        // Non-blocking notification fetch
      });
    return () => {
      cancelled = true;
    };
  }, [accessToken]);

  const markRead = async (id: string) => {
    if (!accessToken) return;
    try {
      await apiRequest(`/notifications/${id}/read`, {
        method: "POST",
        token: accessToken,
      });
      setNotifications((prev) =>
        prev.map((n) => (n.id === id ? { ...n, is_read: true } : n))
      );
    } catch {
      // ignore
    }
  };

  if (!isAuthenticated || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[var(--artha-bg-primary)] text-sm text-[var(--artha-slate-blue)]">
        Verifying ARTHA GUARD session...
      </div>
    );
  }

  const unreadCount = notifications.filter((n) => !n.is_read).length;
  const visibleNav = NAV_ITEMS.filter((item) => {
    if (mfaEnrollmentRequired && item.href !== "/settings") {
      return false;
    }
    return item.roles.includes(user.role.toLowerCase());
  });

  return (
    <div className="flex min-h-screen overflow-x-hidden bg-[var(--artha-bg-primary)] text-[var(--artha-navy)]">
      {/* Sidebar — Secondary Clean White Surface */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex flex-col border-r border-[var(--artha-border)] bg-[var(--artha-surface)] text-[var(--artha-navy)] transition-all duration-200 lg:static lg:translate-x-0 ${
          collapsed ? "w-[72px]" : "w-64"
        } ${sidebarOpen ? "translate-x-0" : "-translate-x-full"}`}
      >
        <div className="flex h-14 items-center justify-between border-b border-[var(--artha-border)] px-3.5">
          <Link href="/" className="flex items-center gap-2.5 overflow-hidden">
            <ArthaLogo variant="mark" size="sm" theme="light" />
            {!collapsed ? (
              <div className="leading-tight">
                <span className="block text-sm font-extrabold tracking-widest text-[var(--artha-navy)]">
                  ARTHA
                </span>
                <span className="block text-[10px] font-semibold uppercase tracking-widest text-[var(--artha-slate-blue)]">
                  FinCrime Platform
                </span>
              </div>
            ) : null}
          </Link>

          <button
            type="button"
            onClick={() => setCollapsed((v) => !v)}
            className="hidden rounded-lg p-1.5 text-[var(--artha-slate-blue)] hover:bg-[var(--artha-bg-primary)] hover:text-[var(--artha-accent)] lg:inline-flex"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? (
              <PanelLeftOpen className="h-4 w-4" />
            ) : (
              <PanelLeftClose className="h-4 w-4" />
            )}
          </button>

          <button
            type="button"
            onClick={() => setSidebarOpen(false)}
            className="rounded-lg p-1 text-[var(--artha-slate-blue)] hover:bg-[var(--artha-bg-primary)] lg:hidden"
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav
          aria-label="Primary Navigation"
          className="flex-1 space-y-1 overflow-y-auto px-2.5 py-3"
        >
          {visibleNav.map((item) => {
            const Icon = item.icon;
            const baseHref = item.href.split("?")[0];
            const active =
              item.href === "/"
                ? pathname === "/"
                : !item.href.includes("?") && pathname.startsWith(baseHref);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setSidebarOpen(false)}
                title={collapsed ? item.label : undefined}
                className={`flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-colors ${
                  active
                    ? "bg-gradient-to-r from-[#0A58CA] to-[#1565D8] font-semibold text-white shadow-xs"
                    : "text-[var(--artha-slate-blue)] hover:bg-[var(--artha-bg-supporting)] hover:text-[var(--artha-navy)]"
                }`}
              >
                <Icon className={`h-4 w-4 shrink-0 ${active ? "text-white" : ""}`} />
                {!collapsed ? <span className="truncate">{item.label}</span> : null}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-[var(--artha-border)] p-3 text-xs">
          {!collapsed ? (
            <div className="mb-2.5 rounded-xl border border-[#DBEAFE] bg-[#F4F8FF] px-3 py-2.5">
              <p className="font-bold text-[#0B1B3B]">ARTHA Guard</p>
              <p className="mt-0.5 flex items-center gap-1.5 text-[11px] font-semibold text-[#16A085]">
                <span className="h-2 w-2 rounded-full bg-[#16A085]" />
                Model 1 Active
              </p>
              <p className="mt-0.5 text-[10px] text-[#64748B]">URL • Message • Threat Scan</p>
            </div>
          ) : null}
          <button
            type="button"
            onClick={() => void logout()}
            title="Sign out"
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-[var(--artha-border)] bg-[var(--artha-surface)] px-3 py-1.5 font-medium text-[var(--artha-navy)] hover:bg-[var(--artha-bg-primary)]"
          >
            <LogOut className="h-3.5 w-3.5 shrink-0 text-[var(--artha-slate-blue)]" />
            {!collapsed ? <span>Sign out</span> : null}
          </button>
        </div>
      </aside>

      {/* Mobile overlay */}
      {sidebarOpen ? (
        <div
          className="fixed inset-0 z-30 bg-[#102B50]/30 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      ) : null}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-[var(--artha-border)] bg-[var(--artha-surface)] px-4 lg:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              className="rounded-lg p-1.5 text-[var(--artha-slate-blue)] hover:bg-[var(--artha-bg-primary)] lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              {breadcrumb ? (
                <div className="flex items-center gap-1 text-[11px] text-[var(--artha-text-muted)]">
                  <span>ARTHA</span>
                  <ChevronRight className="h-3 w-3" />
                  <span className="truncate">{breadcrumb}</span>
                </div>
              ) : null}
              <h1 className="truncate text-base font-semibold text-[var(--artha-navy)]">
                {title}
              </h1>
            </div>
          </div>

          <div className="hidden max-w-md flex-1 px-4 md:block">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#64748B]" />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onFocus={() => setSearchFocused(true)}
                onBlur={() => setTimeout(() => setSearchFocused(false), 150)}
                placeholder="Search anything in ARTHA..."
                aria-label="Search anything in ARTHA"
                className="w-full rounded-xl border border-[#DBEAFE] bg-[#F4F8FF] py-1.5 pl-9 pr-16 text-xs text-[#0B1B3B] placeholder:text-[#64748B] focus:border-[#0A58CA] focus:bg-white focus:outline-none"
              />
              <span className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 rounded border border-[#CBD5E1] bg-white px-1.5 py-0.5 text-[10px] font-medium text-[#64748B]">
                Ctrl + K
              </span>
              {searchFocused && searchQuery.trim().length > 0 ? (
                <div className="absolute left-0 right-0 top-full z-30 mt-1 rounded-xl border border-[#DBEAFE] bg-white p-1.5 shadow-lg">
                  {visibleNav
                    .filter((n) => n.label.toLowerCase().includes(searchQuery.trim().toLowerCase()))
                    .slice(0, 6)
                    .map((n) => (
                      <Link
                        key={n.href}
                        href={n.href}
                        onClick={() => setSearchQuery("")}
                        className="flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-[#0B1B3B] hover:bg-[#EEF5FF]"
                      >
                        <n.icon className="h-3.5 w-3.5 text-[#0A58CA]" />
                        <span>{n.label}</span>
                      </Link>
                    ))}
                </div>
              ) : null}
            </div>
          </div>

          <div className="flex items-center gap-2">
            <div className="relative">
              <button
                type="button"
                onClick={() => {
                  setNotifOpen((prev) => !prev);
                  setProfileOpen(false);
                }}
                aria-label="Toggle notifications"
                className="relative rounded-lg border border-[var(--artha-border)] bg-[var(--artha-surface)] p-2 text-[var(--artha-slate-blue)] hover:bg-[var(--artha-bg-primary)] hover:text-[var(--artha-accent)]"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 ? (
                  <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-[var(--artha-critical)] px-1 text-[10px] font-semibold text-white">
                    {unreadCount}
                  </span>
                ) : null}
              </button>

              {notifOpen ? (
                <div className="absolute right-0 mt-2 w-80 rounded-xl border border-[var(--artha-border)] bg-[var(--artha-surface)] p-3 shadow-lg">
                  <div className="mb-2 flex items-center justify-between border-b border-[var(--artha-border)] pb-2">
                    <span className="text-xs font-semibold text-[var(--artha-navy)]">
                      Notifications ({unreadCount} unread)
                    </span>
                    <button
                      type="button"
                      onClick={() => setNotifOpen(false)}
                      className="text-xs text-[var(--artha-text-muted)] hover:text-[var(--artha-navy)]"
                    >
                      Close
                    </button>
                  </div>
                  {notifications.length === 0 ? (
                    <p className="py-4 text-center text-xs text-[var(--artha-text-muted)]">
                      No notifications yet.
                    </p>
                  ) : (
                    <ul className="max-h-72 space-y-2 overflow-y-auto">
                      {notifications.slice(0, 8).map((n) => (
                        <li
                          key={n.id}
                          className={`rounded-lg border p-2 text-xs ${
                            n.is_read
                              ? "border-[var(--artha-border)] bg-[var(--artha-bg-supporting)] text-[var(--artha-text-muted)]"
                              : "border-[#C1DAF5] bg-[var(--artha-bg-primary)] text-[var(--artha-navy)]"
                          }`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <p className="font-medium">{n.title}</p>
                            {!n.is_read ? (
                              <button
                                type="button"
                                onClick={() => void markRead(n.id)}
                                className="shrink-0 text-[11px] font-semibold text-[var(--artha-accent)] hover:underline"
                              >
                                Mark read
                              </button>
                            ) : null}
                          </div>
                          <p className="mt-0.5 text-[11px] text-[var(--artha-slate-blue)]">
                            {n.body}
                          </p>
                          <p className="mt-1 text-[10px] text-[var(--artha-text-muted)]">
                            {formatTimestamp(n.created_at)}
                          </p>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              ) : null}
            </div>

            <div className="relative">
              <button
                type="button"
                onClick={() => {
                  setProfileOpen((prev) => !prev);
                  setNotifOpen(false);
                }}
                className="flex items-center gap-2 rounded-lg border border-[var(--artha-border)] bg-[var(--artha-surface)] px-2.5 py-1.5 text-xs font-medium text-[var(--artha-navy)] hover:bg-[var(--artha-bg-primary)]"
              >
                <UserIcon className="h-3.5 w-3.5 text-[var(--artha-accent)]" />
                <span className="hidden max-w-32 truncate sm:inline">
                  {user.display_name || user.email || "Profile"}
                </span>
                <ChevronDown className="h-3.5 w-3.5 text-[var(--artha-text-muted)]" />
              </button>

              {profileOpen ? (
                <div className="absolute right-0 mt-2 w-60 rounded-xl border border-[var(--artha-border)] bg-[var(--artha-surface)] p-3 shadow-lg">
                  <div className="border-b border-[var(--artha-border)] pb-2">
                    <p className="truncate text-xs font-semibold text-[var(--artha-navy)]">
                      {user.display_name || "Authenticated User"}
                    </p>
                    <p className="truncate text-[11px] text-[var(--artha-text-muted)]">
                      {user.email || user.phone}
                    </p>
                    <span className="mt-1 inline-block rounded bg-[var(--artha-bg-primary)] px-1.5 py-0.5 text-[10px] font-semibold uppercase text-[var(--artha-accent)]">
                      {user.role}
                    </span>
                  </div>
                  <div className="mt-2 space-y-1">
                    <Link
                      href="/settings"
                      onClick={() => setProfileOpen(false)}
                      className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-xs text-[var(--artha-navy)] hover:bg-[var(--artha-bg-primary)]"
                    >
                      <Settings className="h-3.5 w-3.5 text-[var(--artha-slate-blue)]" />
                      <span>Account &amp; Security Settings</span>
                    </Link>
                    <button
                      type="button"
                      onClick={() => void logout()}
                      className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-xs text-[var(--artha-critical)] hover:bg-[var(--artha-critical-bg)]"
                    >
                      <LogOut className="h-3.5 w-3.5" />
                      <span>Sign out</span>
                    </button>
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        </header>

        <main className="mx-auto w-full min-w-0 max-w-7xl flex-1 p-4 lg:p-6">
          {mfaEnrollmentRequired ? (
            <div
              role="alert"
              className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--artha-warning-border)] bg-[var(--artha-warning-bg)] px-4 py-3 text-xs text-[#7B4F0E]"
            >
              <div>
                <p className="font-semibold">
                  Mandatory MFA Enrollment Required ({user.role.toUpperCase()})
                </p>
                <p className="mt-0.5">
                  Register a Passkey or enable an Authenticator App in Security Settings to unlock analyst and administrative tools.
                </p>
              </div>
              {pathname !== "/settings" ? (
                <Link
                  href="/settings"
                  className="rounded-lg bg-[var(--artha-accent)] px-3 py-1.5 font-semibold text-white hover:bg-[var(--artha-accent-hover)]"
                >
                  Open Security Settings
                </Link>
              ) : null}
            </div>
          ) : null}
          {children}
        </main>
      </div>
    </div>
  );
}
