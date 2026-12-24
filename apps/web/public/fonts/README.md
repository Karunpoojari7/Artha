# ARTHA Typography Assets

- **Primary UI Font:** `Inter` (loaded via `next/font/google` in `src/app/layout.tsx`).
- **Display / Brand Wordmark Font (`Ancola`):**
  The licensed `Ancola` font file is **not** included in this repository.
  When available, place `Ancola.woff2` in this directory (`apps/web/public/fonts/Ancola.woff2`) and load it via `next/font/local` in `src/app/layout.tsx`, then bind its CSS variable to `.font-display` in `src/app/globals.css`.
  Until then, `.font-display` uses a clean geometric sans fallback without misrepresenting it as the licensed Ancola typeface.
