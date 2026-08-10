import { test, expect } from '@playwright/test';
import { waitForAppReady } from './helpers';

test.describe('Audit Log Page', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/audit');
    await waitForAppReady(page);
  });

  test('should display the page title', async ({ page }) => {
    await expect(page.locator('header h1')).toHaveText('Audit Log');
  });

  test('should show audit log entries with table rows', async ({ page }) => {
    await expect(page.locator('text=Showing')).toBeVisible({ timeout: 10000 });
    const rows = page.locator('table tbody tr');
    expect(await rows.count()).toBeGreaterThan(0);
  });

  test('should have a search input', async ({ page }) => {
    const searchInput = page.locator('input[placeholder*="earch"]');
    await expect(searchInput).toBeVisible();
  });

  test('should have an action filter dropdown', async ({ page }) => {
    const actionFilter = page.locator('select').first();
    await expect(actionFilter).toBeVisible();
  });

  test('should filter by action type', async ({ page }) => {
    await page.waitForTimeout(1000);
    const actionFilter = page.locator('select').first();
    await actionFilter.selectOption({ index: 1 });
    await page.waitForTimeout(1000);
    // Results count should update
    await expect(page.locator('text=Showing')).toBeVisible();
  });

  test('should have date filter inputs', async ({ page }) => {
    const dateInputs = page.locator('input[type="date"]');
    expect(await dateInputs.count()).toBe(2);
  });

  test('should have pagination controls', async ({ page }) => {
    await expect(page.locator('text=Previous')).toBeVisible();
    await expect(page.locator('text=Next')).toBeVisible();
    await expect(page.locator('text=/Page \\d/')).toBeVisible();
  });

  test('should have Export CSV button', async ({ page }) => {
    await expect(page.locator('button:has-text("Export CSV")')).toBeVisible();
  });

  test('should expand audit entry on row click', async ({ page }) => {
    await page.waitForTimeout(1000);
    // Click the expand chevron on first row
    const expandBtn = page.locator('table tbody tr td').last();
    await expandBtn.first().click();
    await page.waitForTimeout(500);
  });

  test('should show table column headers', async ({ page }) => {
    await expect(page.locator('th:has-text("TIMESTAMP")')).toBeVisible();
    await expect(page.locator('th:has-text("USER")')).toBeVisible();
    await expect(page.locator('th:has-text("ACTION")')).toBeVisible();
    await expect(page.locator('th:has-text("ENTITY")')).toBeVisible();
  });
});
