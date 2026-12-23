# Remaining UI/UX & Environment Gaps

1. **PostgreSQL 16 Live UI Verification:** Live Playwright E2E tests ran against SQLite via `scripts/run_live_e2e.ps1` because Docker Desktop (`com.docker.service`) is stopped on the host.
2. **Inline Page Adoption of `ui/` Primitives:** While `ui/` primitives (`Button`, `Card`, `Input`, `Table`, `Dialog`, `Chart`) are implemented and used in `Dashboard` and `Settings`, older module pages (`alerts`, `cases`, `connect`, `sentinel`, `trace`, `transactions`, `intel`) still retain some inline Tailwind utility classes that can be incrementally refactored to `ui/` primitives without altering behavior.
3. **Interactive Graph Dragging / Force Layout:** `TraceGraphSvg.tsx` provides zoom (`75%`–`200%`), node/edge filtering, and node selection; large graphs (`>24` nodes) remain capped for SVG readability and do not yet use a pan/force-directed canvas.
4. **Notification Dedicated Page:** Notifications are accessible from the persistent top-bar drawer on every page (`AppShell.tsx`) with unread badge and mark-read actions rather than a standalone `/notifications` route.
