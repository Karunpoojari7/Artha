"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  AlertOctagon,
  Bell,
  Briefcase,
  ChevronRight,
  Database,
  GitFork,
  LayoutDashboard,
  LogOut,
  Menu,
  Radar,
  Receipt,
  Shield,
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
  { href: "/", label: "Overview", icon: LayoutDashboard, roles: ["customer", "analyst", "admin"] },
  { href: "/alerts", label: "Alerts", icon: AlertOctagon, roles: ["customer", "analyst", "admin"] },
  { href: "/cases", label: "Investigations", icon: Briefcase, roles: ["customer", "analyst", "admin"] },
  { href: "/transactions", label: "Transactions", icon: Receipt, roles: ["customer", "analyst", "admin"] },
  { href: "/trace", label: "TRACE Graph", icon: GitFork, roles: ["customer", "analyst", "admin"] },
  { href: "/sentinel", label: "SENTINEL Risk", icon: Activity, roles: ["customer", "analyst", "admin"] },
  { href: "/intel", label: "INTEL Analytics", icon: Radar, roles: ["customer", "analyst", "admin"] },
  { href: "/connect", label: "CONNECT Data", icon: Database, roles: ["customer", "analyst", "admin"] },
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
  const { user, accessToken, isAuthenticated, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);

  useEffect(() => {
    if (!isAuthenticated) {
      router.replace("/login");
    }
  }, [isAuthenticated, router]);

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
  const visibleNav = NAV_ITEMS.filter((item) =>
    item.roles.includes(user.role.toLowerCase())
  );

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-60 flex-col bg-[#0F172A] text-slate-200 transition-transform lg:static lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b border-slate-800 px-4">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="flex h-7 w-7 items-center justify-center rounded-md bg-blue-700 text-white">
              <Shield className="h-4 w-4" />
            </div>
            <div>
              <span className="text-sm font-semibold tracking-wider text-white">
                ARTHA
              </span>
              <span className="ml-1.5 text-[10px] font-medium uppercase tracking-widest text-slate-400">
                Console
              </span>
            </div>
          </Link>
          <button
            type="button"
            onClick={() => setSidebarOpen(false)}
            className="rounded p-1 text-slate-400 hover:text-white lg:hidden"
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 px-2.5 py-4" aria-label="Primary navigation">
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
                className={`flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                  active
                    ? "bg-blue-700 text-white"
                    : "text-slate-300 hover:bg-slate-800 hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-slate-800 p-3">
          <div className="rounded-md bg-slate-800/70 px-3 py-2">
            <p className="truncate text-xs font-medium text-white">
              {user.display_name || user.email}
            </p>
            <p className="mt-0.5 text-[11px] uppercase tracking-wider text-blue-300">
              Role: {user.role}
            </p>
          </div>
          <button
            type="button"
            onClick={() => void logout().then(() => router.replace("/login"))}
            className="mt-2 flex w-full items-center justify-center gap-2 rounded-md border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-800 hover:text-white"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-slate-200 bg-white px-4 lg:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              className="rounded p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div>
              <div className="flex items-center gap-1.5 text-xs text-slate-500">
                <span>ARTHA</span>
                <ChevronRight className="h-3 w-3" />
                <span>{breadcrumb ?? title}</span>
              </div>
              <h1 className="text-base font-semibold text-slate-900">{title}</h1>
            </div>
          </div>

          <div className="relative flex items-center gap-3">
            <button
              type="button"
              onClick={() => setNotifOpen((v) => !v)}
              className="relative rounded-md border border-slate-200 p-2 text-slate-600 hover:bg-slate-50"
              aria-label="Notifications"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 ? (
                <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-semibold text-white">
                  {unreadCount}
                </span>
              ) : null}
            </button>

            {notifOpen ? (
              <div className="absolute right-0 top-11 z-50 w-80 rounded-lg border border-slate-200 bg-white p-3 shadow-lg">
                <div className="mb-2 flex items-center justify-between border-b border-slate-100 pb-2">
                  <span className="text-xs font-semibold text-slate-800">
                    Notifications ({unreadCount} unread)
                  </span>
                  <button
                    type="button"
                    onClick={() => setNotifOpen(false)}
                    className="text-xs text-slate-400 hover:text-slate-600"
                  >
                    Close
                  </button>
                </div>
                {notifications.length === 0 ? (
                  <p className="py-4 text-center text-xs text-slate-500">
                    No notifications.
                  </p>
                ) : (
                  <ul className="max-h-64 space-y-2 overflow-y-auto">
                    {notifications.slice(0, 10).map((n) => (
                      <li
                        key={n.id}
                        className={`rounded border p-2 text-xs ${
                          n.is_read
                            ? "border-slate-100 bg-slate-50 text-slate-600"
                            : "border-blue-200 bg-blue-50/50 text-slate-900"
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <span className="font-medium">{n.title}</span>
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
                        <p className="mt-0.5 text-[11px] text-slate-600">{n.body}</p>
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
        </header>

        <main className="flex-1 p-4 lg:p-6">{children}</main>
      </div>
    </div>
  );
}
