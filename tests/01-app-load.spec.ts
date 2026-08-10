import { test, expect } from '@playwright/test';
import { waitForAppReady } from './helpers';

test.describe('App Load & Authentication', () => {
  test('should load the app and auto-login with demo token', async ({ page }) => {
    await page.goto('/');
    // Should redirect to /dashboard
    await expect(page).toHaveURL(/\/dashboard/, { timeout: 15000 });
    await waitForAppReady(page);
  });

  test('should show "Connected" status when backend is available', async ({ page }) => {
    await page.goto('/dashboard');
    await waitForAppReady(page);
    await expect(page.locator('text=Connected')).toBeVisible();
  });

  test('should display the demo admin user info', async ({ page }) => {
    await page.goto('/dashboard');
    await waitForAppReady(page);
    await expect(page.locator('text=Demo Admin')).toBeVisible();
    await expect(page.locator('text=admin').first()).toBeVisible();
    await expect(page.locator('text=IT').first()).toBeVisible();
  });

  test('should display sidebar navigation with all pages', async ({ page }) => {
    await page.goto('/dashboard');
    await waitForAppReady(page);

    const navItems = ['Dashboard', 'Run Workflow', 'Approval Queue', 'Audit Log', 'Knowledge Base'];
    for (const item of navItems) {
      await expect(page.locator(`nav >> text="${item}"`)).toBeVisible();
    }
  });

  test('should display active agents in sidebar', async ({ page }) => {
    await page.goto('/dashboard');
    await waitForAppReady(page);

    const agents = ['HR Agent', 'IT Agent', 'Finance Agent', 'Customer Agent'];
    for (const agent of agents) {
      await expect(page.locator(`text="${agent}"`)).toBeVisible();
    }
  });
});
