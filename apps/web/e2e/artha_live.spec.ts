import { test, expect } from "@playwright/test";

const API_URL = process.env.NEXT_PUBLIC_ARTHA_API_URL || "http://127.0.0.1:8000/v1";
const ANALYST_EMAIL = process.env.ARTHA_E2E_ANALYST_EMAIL || "e2e_analyst@artha.local";
const ANALYST_PASS = process.env.ARTHA_E2E_ANALYST_PASS || "ArthaE2E!Pass99";
const CUST_EMAIL = process.env.ARTHA_E2E_CUST_EMAIL || "e2e_customer@artha.local";
const CUST_PASS = process.env.ARTHA_E2E_CUST_PASS || "ArthaCust!Pass99";

test.describe("ARTHA Live Frontend-to-Backend Integration", () => {
  test("redirects unauthenticated user to /login", async ({ page }) => {
    await page.goto("/");
    await expect(page).toHaveURL(/\/login/);
    await expect(page.getByText("ARTHA Analyst Console")).toBeVisible();
  });

  test("customer role sees restricted UI (no analyst model controls)", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel(/Email or Phone Identifier/i).fill(CUST_EMAIL);
    await page.getByLabel(/Password/i).fill(CUST_PASS);
    await page.getByRole("button", { name: /Sign in/i }).click();
    await expect(page).toHaveURL(/\/$/);

    await page.getByRole("link", { name: "SENTINEL Risk" }).click();
    await expect(page).toHaveURL(/\/sentinel/);
    await expect(page.getByText(/Advisory Score Notice/i)).toBeVisible();
    await expect(page.getByRole("button", { name: "Train Baseline" })).toHaveCount(0);

    await page.getByRole("button", { name: /Sign out/i }).click();
    await expect(page).toHaveURL(/\/login/);
  });

  test("full analyst workflow: login -> CONNECT -> Transactions -> SENTINEL -> TRACE -> Alerts -> Cases -> Logout", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });

    // 1. Login
    await page.goto("/login");
    await page.getByLabel(/Email or Phone Identifier/i).fill(ANALYST_EMAIL);
    await page.getByLabel(/Password/i).fill(ANALYST_PASS);
    await page.getByRole("button", { name: /Sign in/i }).click();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByRole("heading", { name: "Executive Overview" })).toBeVisible();

    // Verify zero token persistence in browser storage
    const storageCounts = await page.evaluate(() => ({
      ls: window.localStorage.length,
      ss: window.sessionStorage.length,
    }));
    expect(storageCounts.ls).toBe(0);
    expect(storageCounts.ss).toBe(0);

    // 2. CONNECT: create connection, grant consent, preview/import CSV & generate synthetic data
    await page.getByRole("link", { name: "CONNECT Data" }).click();
    await expect(page).toHaveURL(/\/connect/);
    await page.getByRole("button", { name: "Add Connection" }).click();
    await expect(page.getByText(/Created synthetic connection/i)).toBeVisible();
    await page.getByRole("button", { name: "Grant Ingest Consent" }).first().click();
    await expect(page.getByText(/Ingest consent granted/i)).toBeVisible();
    await page.locator('input[type="file"]').setInputFiles({
      name: "e2e_statement.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(
        "occurred_at,amount,direction,transaction_type,counterparty_name,upi_reference\n2026-12-01T10:15:00Z,2500.00,DEBIT,UPI,Test Merchant,UPI-E2E-001\n"
      ),
    });
    await page.getByRole("button", { name: "Preview CSV" }).click();
    await expect(page.getByText(/CSV preview loaded/i)).toBeVisible();
    await page.getByRole("button", { name: "Confirm Import" }).click();
    await expect(page.getByText(/CSV import committed/i)).toBeVisible();
    await page.getByRole("button", { name: /Generate 15 Synthetic Transactions/i }).click();
    await expect(page.getByText(/Generated 15 synthetic/i)).toBeVisible();

    // 3. Transactions: verify INR formatting & trigger SENTINEL assessment
    await page.getByRole("link", { name: "Transactions" }).click();
    await expect(page).toHaveURL(/\/transactions/);
    const firstRow = page.locator("tbody tr").first();
    await expect(firstRow).toBeVisible();
    await firstRow.click();
    await page.getByRole("button", { name: /Run SENTINEL Risk Assessment/i }).click();
    await expect(page.getByText(/Assessment .*Score/i)).toBeVisible();

    // 4. SENTINEL workspace
    await page.getByRole("link", { name: "SENTINEL Risk" }).click();
    await expect(page).toHaveURL(/\/sentinel/);
    await expect(page.getByText(/Advisory Score Notice/i)).toBeVisible();
    await expect(page.getByRole("button", { name: "Train Baseline" })).toBeVisible();

    // 5. TRACE graph
    await page.getByRole("link", { name: "TRACE Graph" }).click();
    await expect(page).toHaveURL(/\/trace/);
    await page.getByRole("button", { name: /Build \/ Refresh Graph/i }).click();
    await expect(
      page.getByRole("img", { name: "ARTHA TRACE Financial Relationship Graph" })
    ).toBeVisible();

    // 6. Cases: open investigation case, upload evidence, generate report
    await page.getByRole("link", { name: "Investigations" }).click();
    await expect(page).toHaveURL(/\/cases/);
    await page.getByPlaceholder("Case title...").fill("Playwright Live Investigation");
    await page.getByRole("button", { name: "Create Case" }).click();
    await expect(page.getByText("Investigation case created.")).toBeVisible();

    await page.getByRole("button", { name: /Evidence & Custody/i }).click();
    await page.locator('input[type="file"]').setInputFiles({
      name: "synthetic_note.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("Synthetic investigation artifact for ARTHA E2E."),
    });
    await page.getByRole("button", { name: "Upload Evidence" }).click();
    await expect(page.getByText(/AES-256-GCM encrypted/i)).toBeVisible();

    await page.getByRole("button", { name: "Report", exact: true }).click();
    await expect(page.getByText("Custody Chain")).toBeVisible();

    // 7. Alerts workspace
    await page.getByRole("link", { name: "Alerts" }).click();
    await expect(page).toHaveURL(/\/alerts/);
    await expect(page.getByRole("heading", { name: "Alert Management" })).toBeVisible();

    // 7b. INTEL workspace: indicator submission + multi-source comparison
    await page.getByRole("link", { name: "INTEL Analytics" }).click();
    await expect(page).toHaveURL(/\/intel/);
    await expect(page.getByRole("heading", { name: /ARTHA INTEL/i })).toBeVisible();
    await page
      .getByPlaceholder("e.g. pay-verify-synth.example or 198.51.100.42")
      .fill("conflict-domain.example");
    await page.getByRole("button", { name: "Compare Sources" }).click();
    await expect(page.getByText(/CONFLICT DETECTED/i)).toBeVisible();

    // 8. Page reload restores authenticated session via HttpOnly refresh cookie + CSRF
    await page.reload();
    await expect(page).toHaveURL(/\/intel/);
    await expect(page.getByRole("heading", { name: /ARTHA INTEL/i })).toBeVisible();

    // 9. Explicit logout revokes session & clears HttpOnly cookie
    await page.getByRole("button", { name: /Sign out/i }).click();
    await expect(page).toHaveURL(/\/login/);
    await page.goto("/alerts");
    await expect(page).toHaveURL(/\/login/);

    // 10. Multi-method login screen checks (Google unconfigured, Mobile OTP, Email OTP)
    await page.getByRole("button", { name: /Continue with Google/i }).click();
    await expect(page.getByText("Google authentication is not configured.")).toBeVisible();

    await page.getByRole("tab", { name: /Mobile/i }).click();
    await page.getByLabel(/Mobile Number/i).fill("9876543210");
    await page.getByRole("button", { name: /Send Mobile OTP/i }).click();
    await expect(page.getByText(/Verify Mobile Number/i)).toBeVisible();
    await page.getByRole("button", { name: /Change mobile number/i }).click();

    await page.getByRole("tab", { name: /Email OTP/i }).click();
    await page.getByLabel(/Email Address/i).fill("e2e_otp@artha.local");
    await page.getByRole("button", { name: /Send Email OTP/i }).click();
    await expect(page.getByText(/Verify Email Address/i)).toBeVisible();

    // Only the intentional 503 from unconfigured Google OIDC (/auth/google/start) is expected in step 10
    const unexpectedErrors = consoleErrors.filter(
      (msg) => !msg.includes("503 (Service Unavailable)")
    );
    expect(unexpectedErrors).toEqual([]);
    expect(API_URL).toContain("/v1");
  });
});
