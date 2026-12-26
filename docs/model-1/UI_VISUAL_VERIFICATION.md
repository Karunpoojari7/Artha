# ARTHA Model 1 — Visual Reference Verification

**Date:** 2026-12-26  
**Reference Image:** `media_1798262934730_09ca9182.jpg`

---

## 1. Web Visual Verification (Playwright Chromium)

Screenshots captured against live Next.js (`http://localhost:3000/scam-detector`) connected to live FastAPI (`http://localhost:8001/v1`):

| Viewport | Dimensions | Horizontal Overflow Check | Screenshot Path |
|---|---|---|---|
| Desktop | `1440x900` | `scrollWidth=1440, innerWidth=1440` (0px overflow) | `C:\Users\Karun Poojari\.gemini\antigravity\brain\19969c42-689b-454d-9b6f-98c9738aa0f4\scratch\screenshots\web_1440.png` |
| Laptop | `1280x800` | `scrollWidth=1280, innerWidth=1280` (0px overflow) | `C:\Users\Karun Poojari\.gemini\antigravity\brain\19969c42-689b-454d-9b6f-98c9738aa0f4\scratch\screenshots\web_1280.png` |
| Tablet | `768x1024` | `scrollWidth=768, innerWidth=768` (0px overflow) | `C:\Users\Karun Poojari\.gemini\antigravity\brain\19969c42-689b-454d-9b6f-98c9738aa0f4\scratch\screenshots\web_tablet.png` |
| Mobile Browser | `390x844` | `scrollWidth=390, innerWidth=390` (0px overflow) | `C:\Users\Karun Poojari\.gemini\antigravity\brain\19969c42-689b-454d-9b6f-98c9738aa0f4\scratch\screenshots\web_mobile.png` |

## 2. Flutter Mobile Visual Verification (Phone Rasterization at `390x844`)

- Note: The Android emulator (`artha_pixel_api35`) did not remain attached in `adb devices` during the headless session, so Flutter's Skia rasterizer (`RenderRepaintBoundary.toImage` via `apps/mobile/test/render_screenshots_test.dart`) was used at `390x844` (`devicePixelRatio: 1.0`). Because Flutter's test runner uses the Ahem test font, text glyphs render as blocks while layout, spacing, colors, cards, and overflow assertions are exact.

| Screen | Dimensions | Screenshot Path |
|---|---|---|
| Mobile Home + Inline Scam Checker | `390x844` | `C:\Users\Karun Poojari\.gemini\antigravity\brain\19969c42-689b-454d-9b6f-98c9738aa0f4\scratch\screenshots\mobile_home.png` |
| Mobile Scam Input Screen | `390x844` | `C:\Users\Karun Poojari\.gemini\antigravity\brain\19969c42-689b-454d-9b6f-98c9738aa0f4\scratch\screenshots\mobile_input.png` |
| High-Risk Result Screen | `390x844` | `C:\Users\Karun Poojari\.gemini\antigravity\brain\19969c42-689b-454d-9b6f-98c9738aa0f4\scratch\screenshots\mobile_result_high.png` |
| Medium-Risk Result Screen | `390x844` | `C:\Users\Karun Poojari\.gemini\antigravity\brain\19969c42-689b-454d-9b6f-98c9738aa0f4\scratch\screenshots\mobile_result_medium.png` |
| Inconclusive Result Screen | `390x844` | `C:\Users\Karun Poojari\.gemini\antigravity\brain\19969c42-689b-454d-9b6f-98c9738aa0f4\scratch\screenshots\mobile_result_inconclusive.png` |

## 3. Visual Corrections Applied After Screenshot Inspection
1. **Web 390px Mobile Overflow (`491px -> 390px`):** Updated `ScamCheckerInput.tsx` 3-tab buttons to stack icon above label on `<640px` (`flex-col sm:flex-row`) and added `overflow-x-hidden` + `min-w-0` in `AppShell.tsx`.
2. **Web Desktop Button Row Alignment:** Compacted example chips in `ScamCheckerInput.tsx` (`Try examples:` + chips + `Analyse`) so the action bar fits on a single row at `1280px` and `1440px`.
3. **Flutter 390px AppBar Overflow (`278px` overflow fixed):** Replaced the wide `ArthaLogo(showWordmark: true)` inside `CustomerDashboardScreen` AppBar with compact `ArthaLogo(size: 24, showWordmark: false)` + `Flexible(Text('ARTHA Protection'))`.
4. **Flutter SegmentedButton Wrapping:** Added compact `SegmentedButton.styleFrom` padding and font size (`12px`) so `Website URL` and `Message / SMS` fit cleanly on one line.
