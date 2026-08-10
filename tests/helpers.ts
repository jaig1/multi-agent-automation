import { Page, expect } from '@playwright/test';

/** Wait for the app to finish auto-login and show the user name in the header. */
export async function waitForAppReady(page: Page) {
  // Wait for "Connected" status to appear
  await page.waitForSelector('text=Connected', { timeout: 15000 });
  // Wait for user name to render in the header (demo-token auth may be delayed by CORS + concurrent requests)
  await page.waitForSelector('header >> text=Demo Admin', { timeout: 20000 });
}

/** Navigate to a page and wait for it to be ready. */
export async function navigateTo(page: Page, path: string, titleText: string) {
  // Click the sidebar link that contains the title text
  const navLinks: Record<string, string> = {
    '/dashboard': 'Dashboard',
    '/workflows': 'Run Workflow',
    '/approvals': 'Approval Queue',
    '/audit': 'Audit Log',
    '/knowledge': 'Knowledge Base',
  };
  const label = navLinks[path];
  if (label) {
    await page.locator(`nav a >> text="${label}"`).first().click();
  } else {
    await page.goto(path);
  }
  // Verify page title in header
  await expect(page.locator('header h1')).toHaveText(titleText, { timeout: 5000 });
}
