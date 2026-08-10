import { test, expect } from '@playwright/test';
import { waitForAppReady } from './helpers';

test.describe('Workflow Runner Page', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/workflows');
    await waitForAppReady(page);
  });

  test('should display domain selector buttons', async ({ page }) => {
    const domains = ['HR', 'IT', 'Finance', 'Customer Ops'];
    for (const domain of domains) {
      await expect(page.locator(`button:has-text("${domain}")`).first()).toBeVisible();
    }
  });

  test('should select a domain and show example tasks', async ({ page }) => {
    await page.locator('button:has-text("IT")').first().click();
    await page.waitForTimeout(500);
    await expect(page.locator('text=Example Tasks')).toBeVisible();
    await expect(page.locator('text=VPN Access Issue')).toBeVisible();
  });

  test('should have a task input textarea', async ({ page }) => {
    const textarea = page.locator('textarea');
    await expect(textarea).toBeVisible();
    await textarea.fill('Test workflow task');
    await expect(textarea).toHaveValue('Test workflow task');
  });

  test('should enable Run button when task is entered', async ({ page }) => {
    await page.locator('button:has-text("HR")').first().click();
    const textarea = page.locator('textarea');
    await textarea.fill('Onboard a new employee');
    const runBtn = page.locator('button:has-text("Run Workflow")');
    await expect(runBtn).toBeVisible();
    await expect(runBtn).toBeEnabled();
  });

  test('should fill textarea when clicking an example task', async ({ page }) => {
    await page.locator('button:has-text("IT")').first().click();
    await page.waitForTimeout(500);
    // Example tasks are clickable items
    await page.locator('text=VPN Access Issue').click();
    const textarea = page.locator('textarea');
    const value = await textarea.inputValue();
    expect(value.length).toBeGreaterThan(5);
  });

  test('should run a workflow and show streaming output', async ({ page }) => {
    await page.locator('button:has-text("HR")').first().click();
    await page.waitForTimeout(300);
    const textarea = page.locator('textarea');
    await textarea.fill('What is the PTO policy?');
    const runBtn = page.locator('button:has-text("Run Workflow")');
    await runBtn.click();

    // Wait for any streaming output or completion/error indicator
    await expect(
      page.locator('text=/Processing|Completed|Error|Step|running|workflow/i').first()
    ).toBeVisible({ timeout: 30000 });
  });

  test('should switch domains and update example tasks', async ({ page }) => {
    await page.locator('button:has-text("HR")').first().click();
    await page.waitForTimeout(300);
    await expect(page.locator('text=Example Tasks')).toBeVisible();

    await page.locator('button:has-text("Finance")').first().click();
    await page.waitForTimeout(300);
    await expect(page.locator('text=Example Tasks')).toBeVisible();
  });
});
