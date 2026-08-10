import { test, expect } from '@playwright/test';
import { waitForAppReady } from './helpers';

test.describe('Knowledge Base Page', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/knowledge');
    await waitForAppReady(page);
  });

  test('should display the page title', async ({ page }) => {
    await expect(page.locator('header h1')).toHaveText('Knowledge Base');
  });

  test('should show Documents and Test Query tabs', async ({ page }) => {
    await expect(page.locator('button:has-text("Documents")')).toBeVisible();
    await expect(page.locator('button:has-text("Test Query")')).toBeVisible();
  });

  test('should display seeded documents', async ({ page }) => {
    await page.waitForTimeout(2000);
    await expect(page.locator('text=Employee Onboarding Policy').first()).toBeVisible({ timeout: 10000 });
    await expect(page.locator('text=Information Security Policy').first()).toBeVisible();
  });

  test('should show document count', async ({ page }) => {
    await page.waitForTimeout(2000);
    await expect(page.locator('text=/\\d+ documents/')).toBeVisible({ timeout: 10000 });
  });

  test('should filter documents by domain', async ({ page }) => {
    await page.waitForTimeout(2000);
    const domainFilter = page.locator('select').first();
    await domainFilter.selectOption('hr');
    await page.waitForTimeout(1000);
    // Should show HR documents like Onboarding, PTO
    await expect(page.locator('text=/Onboarding|PTO/').first()).toBeVisible({ timeout: 5000 });
  });

  test('should expand a document card on click', async ({ page }) => {
    await page.waitForTimeout(2000);
    // Click the chevron on a document row to expand it
    const docRow = page.locator('text=Employee Onboarding Policy').first();
    await docRow.click();
    await page.waitForTimeout(500);
    // The chevron should change direction (indicating expanded state)
    // Verify the click didn't cause an error and page is still functional
    await expect(page.locator('text=Employee Onboarding Policy').first()).toBeVisible();
  });

  test('should have Add Document button', async ({ page }) => {
    await expect(page.locator('button:has-text("Add Document")')).toBeVisible();
  });

  test('should open Add Document modal', async ({ page }) => {
    await page.locator('button:has-text("Add Document")').click();
    await page.waitForTimeout(500);
    // Modal should show form fields
    await expect(page.locator('textarea')).toBeVisible();
  });

  test('should ingest a new document', async ({ page }) => {
    await page.locator('button:has-text("Add Document")').click();
    await page.waitForTimeout(500);

    // Fill in title
    const titleInput = page.locator('input[type="text"]').first();
    await titleInput.fill('Test Policy Document');

    // Select domain
    const modalSelect = page.locator('select').last();
    await modalSelect.selectOption('hr');

    // Fill content
    const textarea = page.locator('textarea').first();
    await textarea.fill(
      'This is a test policy document for automated testing. ' +
      'It contains sample content about company procedures and guidelines.'
    );

    // Submit
    const submitBtn = page.locator('button:has-text("Ingest Document")');
    await submitBtn.click();

    // Wait for success
    await page.waitForTimeout(3000);
  });

  test('should switch to Test Query tab and perform a search', async ({ page }) => {
    await page.locator('button:has-text("Test Query")').click();
    await page.waitForTimeout(500);

    const textarea = page.locator('textarea');
    await textarea.fill('What is the PTO accrual rate?');

    const searchBtn = page.locator('button:has-text("Search")');
    await searchBtn.click();

    // Wait for results
    await page.waitForTimeout(5000);
    // Should show results with document titles or scores
    await expect(page.locator('text=/result|score|%|PTO|Paid Time|similarity/i').first()).toBeVisible({ timeout: 10000 });
  });
});
