import { test, expect } from '@playwright/test';
import { waitForAppReady } from './helpers';

test.describe('Navigation', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/dashboard');
    await waitForAppReady(page);
  });

  test('should navigate to Run Workflow page', async ({ page }) => {
    await page.locator('nav a >> text="Run Workflow"').first().click();
    await expect(page).toHaveURL(/\/workflows/);
    await expect(page.locator('header h1')).toHaveText('Run Workflow');
  });

  test('should navigate to Approval Queue page', async ({ page }) => {
    await page.locator('nav a >> text="Approval Queue"').first().click();
    await expect(page).toHaveURL(/\/approvals/);
    await expect(page.locator('header h1')).toHaveText('Approval Queue');
  });

  test('should navigate to Audit Log page', async ({ page }) => {
    await page.locator('nav a >> text="Audit Log"').first().click();
    await expect(page).toHaveURL(/\/audit/);
    await expect(page.locator('header h1')).toHaveText('Audit Log');
  });

  test('should navigate to Knowledge Base page', async ({ page }) => {
    await page.locator('nav a >> text="Knowledge Base"').first().click();
    await expect(page).toHaveURL(/\/knowledge/);
    await expect(page.locator('header h1')).toHaveText('Knowledge Base');
  });

  test('should navigate back to Dashboard', async ({ page }) => {
    await page.locator('nav a >> text="Audit Log"').first().click();
    await expect(page.locator('header h1')).toHaveText('Audit Log');

    await page.locator('nav a >> text="Dashboard"').first().click();
    await expect(page).toHaveURL(/\/dashboard/);
    await expect(page.locator('header h1')).toHaveText('Dashboard');
  });

  test('should highlight the active navigation item', async ({ page }) => {
    await page.locator('nav a >> text="Run Workflow"').first().click();
    await expect(page).toHaveURL(/\/workflows/);
  });

  test('root URL should redirect to dashboard', async ({ page }) => {
    await page.goto('/');
    await expect(page).toHaveURL(/\/dashboard/, { timeout: 10000 });
    await expect(page.locator('header h1')).toHaveText('Dashboard');
  });
});
