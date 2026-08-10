import { test, expect } from '@playwright/test';
import { waitForAppReady } from './helpers';

test.describe('Dashboard Page', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/dashboard');
    await waitForAppReady(page);
  });

  test('should display the page title', async ({ page }) => {
    await expect(page.locator('header h1')).toHaveText('Dashboard');
  });

  test('should display metric cards', async ({ page }) => {
    const main = page.locator('main');
    await expect(main.getByText('Total Workflows')).toBeVisible();
    await expect(main.getByText('Pending Approvals')).toBeVisible();
    await expect(main.getByText('Active Agents')).toBeVisible();
    await expect(main.getByText('RAG Queries Today')).toBeVisible();
  });

  test('should display numeric values in metric cards', async ({ page }) => {
    // Active Agents always shows 4
    const agentCard = page.locator(':has(> :text("Active Agents"))').locator('text=4');
    await expect(agentCard).toBeVisible();
  });

  test('should show Workflows by Domain chart section', async ({ page }) => {
    await expect(page.locator('text=Workflows by Domain')).toBeVisible();
  });

  test('should show recent audit activity', async ({ page }) => {
    await expect(page.locator('text=Recent Audit Activity')).toBeVisible();
  });

  test('should have a working refresh button', async ({ page }) => {
    const refreshBtn = page.locator('button:has-text("Refresh")');
    await expect(refreshBtn).toBeVisible();
    await refreshBtn.click();
    // Should still show metrics after refresh
    await expect(page.locator('text=Total Workflows')).toBeVisible();
  });
});
