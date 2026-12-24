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
  Database,
  GitFork,
  LayoutDashboard,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Radar,
  Receipt,
  Settings,
  Shield,
  User as UserIcon,
  X,
} from "lucide-react";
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
  { href: "/alerts", label: "Alerts", group: "Operations", icon: AlertOctagon, roles: ["customer", "analyst", "admin"] },
  { href: "/cases", label: "Investigations", group: "Operations", icon: Briefcase, roles: ["customer", "analyst", "admin"] },
  { href: "/transactions", label: "Transactions", group: "Data", icon: Receipt, roles: ["customer", "analyst", "admin"] },
  { href: "/connect", label: "CONNECT Data", group: "Data", icon: Database, roles: ["customer", "analyst", "admin"] },
  { href: "/sentinel", label: "SENTINEL Risk", group: "Intelligence", icon: Activity, roles: ["customer", "analyst", "admin"] },
  { href: "/trace", label: "TRACE Graph", group: "Intelligence", icon: GitFork, roles: ["customer", "analyst", "admin"] },
  { href: "/intel", label: "INTEL Analytics", group: "Intelligence", icon: Radar, roles: ["customer", "analyst", "admin"] },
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
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-600">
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
    <div className="flex min-h-screen bg-[#F8FAFC] text-slate-900">
      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex flex-col bg-[#0B1324] text-slate-200 transition-all duration-200 lg:static lg:translate-x-0 ${
          collapsed ? "w-[72px]" : "w-64"
        } ${sidebarOpen ? "translate-x-0" : "-translate-x-full"}`}
      >
        <div className="flex h-14 items-center justify-between border-b border-slate-800/80 px-3.5">
          <Link href="/" className="flex items-center gap-2.5 overflow-hidden">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-blue-600 text-white shadow-xs">
              <Shield className="h-4 w-4" />
            </div>
            {!collapsed ? (
              <div className="leading-tight">
                <span className="block text-sm font-semibold tracking-wide text-white">
                  ARTHA
                </span>
                <span className="block text-[10px] uppercase tracking-widest text-slate-400">
                  FinCrime Platform
                </span>
              </div>
            ) : null}
          </Link>

          <button
            type="button"
            onClick={() => setCollapsed((v) => !v)}
            className="hidden rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white lg:inline-flex"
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
            className="rounded p-1 text-slate-400 hover:text-white lg:hidden"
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
            const active =
              item.href === "/"
                ? pathname === "/"
                : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setSidebarOpen(false)}
                title={collapsed ? item.label : undefined}
                className={`flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                  active
                    ? "border-l-2 border-blue-400 bg-blue-600/20 text-white"
                    : "text-slate-300 hover:bg-slate-800/70 hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!collapsed ? <span className="truncate">{item.label}</span> : null}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-slate-800/80 p-3 text-xs">
          {!collapsed ? (
            <div className="mb-2.5 rounded-md bg-slate-900/90 px-2.5 py-2">
              <p className="truncate font-medium text-slate-100">
                {user.display_name || user.email || user.phone || "Analyst"}
              </p>
              <p className="mt-0.5 text-[11px] uppercase tracking-wider text-blue-400">
                Role: {user.role}
              </p>
            </div>
          ) : null}
          <button
            type="button"
            onClick={() => void logout()}
            title="Sign out"
            className="flex w-full items-center justify-center gap-2 rounded-md border border-slate-700 bg-slate-900/70 px-3 py-1.5 text-slate-200 hover:bg-slate-800"
          >
            <LogOut className="h-3.5 w-3.5 shrink-0" />
            {!collapsed ? <span>Sign out</span> : null}
          </button>
        </div>
      </aside>

      {/* Mobile overlay */}
      {sidebarOpen ? (
        <div
          className="fixed inset-0 z-30 bg-slate-900/40 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      ) : null}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-slate-200 bg-white px-4 lg:px-6">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              {breadcrumb ? (
                <div className="flex items-center gap-1 text-[11px] text-slate-500">
                  <span>ARTHA</span>
                  <ChevronRight className="h-3 w-3" />
                  <span className="truncate">{breadcrumb}</span>
                </div>
              ) : null}
              <h1 className="truncate text-base font-semibold text-slate-900">
                {title}
              </h1>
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
                className="relative rounded-md border border-slate-200 bg-white p-2 text-slate-600 hover:bg-slate-50"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 ? (
                  <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-semibold text-white">
                    {unreadCount}
                  </span>
                ) : null}
              </button>

              {notifOpen ? (
                <div className="absolute right-0 mt-2 w-80 rounded-lg border border-slate-200 bg-white p-3 shadow-lg">
                  <div className="mb-2 flex items-center justify-between border-b border-slate-100 pb-2">
                    <span className="text-xs font-semibold text-slate-900">
                      Notifications ({unreadCount} unread)
                    </span>
                    <button
                      type="button"
                      onClick={() => setNotifOpen(false)}
                      className="text-xs text-slate-500 hover:text-slate-800"
                    >
                      Close
                    </button>
                  </div>
                  {notifications.length === 0 ? (
                    <p className="py-4 text-center text-xs text-slate-500">
                      No notifications yet.
                    </p>
                  ) : (
                    <ul className="max-h-72 space-y-2 overflow-y-auto">
                      {notifications.slice(0, 8).map((n) => (
                        <li
                          key={n.id}
                          className={`rounded-md border p-2 text-xs ${
                            n.is_read
                              ? "border-slate-100 bg-slate-50/70 text-slate-600"
                              : "border-blue-100 bg-blue-50/50 text-slate-900"
                          }`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <p className="font-medium">{n.title}</p>
                            {!n.is_read ? (
                              <button
                                type="button"
                                onClick={() => void markRead(n.id)}
                                className="shrink-0 text-[11px] font-medium text-blue-700 hover:underline"
                              >
                                Mark read
                              </button>
                            ) : null}
                          </div>
                          <p className="mt-0.5 text-[11px] text-slate-600">
                            {n.body}
                          </p>
                          <p className="mt-1 text-[10px] text-slate-400">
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
                className="flex items-center gap-2 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <UserIcon className="h-3.5 w-3.5 text-slate-500" />
                <span className="hidden max-w-32 truncate sm:inline">
                  {user.display_name || user.email || "Profile"}
                </span>
                <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
              </button>

              {profileOpen ? (
                <div className="absolute right-0 mt-2 w-60 rounded-lg border border-slate-200 bg-white p-3 shadow-lg">
                  <div className="border-b border-slate-100 pb-2">
                    <p className="truncate text-xs font-semibold text-slate-900">
                      {user.display_name || "Authenticated User"}
                    </p>
                    <p className="truncate text-[11px] text-slate-500">
                      {user.email || user.phone}
                    </p>
                    <span className="mt-1 inline-block rounded bg-blue-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-blue-800">
                      {user.role}
                    </span>
                  </div>
                  <div className="mt-2 space-y-1">
                    <Link
                      href="/settings"
                      onClick={() => setProfileOpen(false)}
                      className="flex items-center gap-2 rounded px-2 py-1.5 text-xs text-slate-700 hover:bg-slate-100"
                    >
                      <Settings className="h-3.5 w-3.5" />
                      <span>Account & Security Settings</span>
                    </Link>
                    <button
                      type="button"
                      onClick={() => void logout()}
                      className="flex w-full items-center gap-2 rounded px-2 py-1.5 text-xs text-red-700 hover:bg-red-50"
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

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 lg:p-6">
          {mfaEnrollmentRequired ? (
            <div
              role="alert"
              className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-950"
            >
              <div>
                <p className="font-semibold">
                  Mandatory MFA Enrollment Required ({user.role.toUpperCase()})
                </p>
                <p className="mt-0.5 text-amber-900">
                  Register a Passkey or enable an Authenticator App in Security Settings to unlock analyst and administrative tools.
                </p>
              </div>
              {pathname !== "/settings" ? (
                <Link
                  href="/settings"
                  className="rounded-lg bg-[#0B3D91] px-3 py-1.5 font-semibold text-white hover:bg-[#093277]"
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
