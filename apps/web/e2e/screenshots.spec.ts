import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const SCREENSHOT_DIR = "D:\\ARTHA\\ARTHA-Documentation\\Product-Audit\\Screenshots";
const ANALYST_EMAIL = process.env.ARTHA_E2E_ANALYST_EMAIL || "e2e_analyst@artha.local";
const ANALYST_PASS = process.env.ARTHA_E2E_ANALYST_PASS || "ArthaE2E!Pass99";

test("capture all ARTHA analyst console & investigation workspace screenshots", async ({ page }) => {
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  await page.setViewportSize({ width: 1440, height: 900 });

  // 1. Login
  await page.goto("/login");
  await expect(page.getByText("ARTHA Analyst Console")).toBeVisible();
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "01_login.png"), fullPage: true });

  // Sign in
  await page.getByLabel(/Email or Phone Identifier/i).fill(ANALYST_EMAIL);
  await page.getByLabel(/Password/i).fill(ANALYST_PASS);
  await page.getByRole("button", { name: /Sign in/i }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("heading", { name: "Executive Overview" })).toBeVisible();

  // Ensure synthetic data exists via CONNECT
  await page.getByRole("link", { name: "CONNECT Data" }).click();
  await expect(page).toHaveURL(/\/connect/);
  await page.getByRole("button", { name: "Add Connection" }).click();
  await expect(page.getByText(/Created synthetic connection/i)).toBeVisible();
  await page.getByRole("button", { name: "Grant Ingest Consent" }).first().click();
  await expect(page.getByText(/Ingest consent granted/i)).toBeVisible();
  await page.getByRole("button", { name: /Generate 15 Synthetic Transactions/i }).click();
  await expect(page.getByText(/Generated 15 synthetic/i)).toBeVisible();
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "03_connections.png"), fullPage: true });

  // 4. Transactions
  await page.getByRole("link", { name: "Transactions" }).click();
  await expect(page).toHaveURL(/\/transactions/);
  await expect(page.locator("tbody tr").first()).toBeVisible();
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "04_transactions.png"), fullPage: true });

  // 5. SENTINEL
  await page.getByRole("link", { name: "SENTINEL Risk" }).click();
  await expect(page).toHaveURL(/\/sentinel/);
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "05_sentinel.png"), fullPage: true });

  // 6. TRACE (build graph and capture enhanced workspace)
  await page.getByRole("link", { name: "TRACE Graph" }).click();
  await expect(page).toHaveURL(/\/trace/);
  await page.getByRole("button", { name: /Build \/ Refresh Graph/i }).click();
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "06_trace.png"), fullPage: true });
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "13_trace_enhanced.png"), fullPage: true });

  // 7. Alerts
  await page.getByRole("link", { name: "Alerts" }).click();
  await expect(page).toHaveURL(/\/alerts/);
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "07_alerts.png"), fullPage: true });

  // 8. Investigations (create case, upload evidence, inspect custody & report)
  await page.getByRole("link", { name: "Investigations" }).click();
  await expect(page).toHaveURL(/\/cases/);
  await page.getByPlaceholder("Case title...").fill("Integrated Workspace E2E Case");
  await page.getByRole("button", { name: "Create Case" }).click();
  await expect(page.getByText("Investigation case created.")).toBeVisible();
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "08_investigations.png"), fullPage: true });
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "10_case_workspace.png"), fullPage: true });

  await page.getByRole("button", { name: /Evidence & Custody/i }).click();
  await page.locator('input[type="file"]').setInputFiles({
    name: "evidence_note.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("Synthetic bank statement verification note."),
  });
  await page.getByRole("button", { name: "Upload Evidence" }).click();
  await expect(page.getByText(/AES-256-GCM encrypted/i)).toBeVisible();
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "11_case_evidence_custody.png"), fullPage: true });

  await page.getByRole("button", { name: "Report", exact: true }).click();
  await expect(page.getByText("Custody Chain")).toBeVisible();
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "12_case_report.png"), fullPage: true });

  // 9. INTEL
  await page.getByRole("link", { name: "INTEL Analytics" }).click();
  await expect(page).toHaveURL(/\/intel/);
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "09_intel.png"), fullPage: true });

  // 2. Dashboard
  await page.getByRole("link", { name: "Overview" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("heading", { name: "Executive Overview" })).toBeVisible();
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "02_dashboard.png"), fullPage: true });
});
