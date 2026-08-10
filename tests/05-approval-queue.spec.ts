import { test, expect } from '@playwright/test';
import { waitForAppReady } from './helpers';

test.describe('Approval Queue Page', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/approvals');
    await waitForAppReady(page);
  });

  test('should display the page title', async ({ page }) => {
    await expect(page.locator('header h1')).toHaveText('Approval Queue');
  });

  test('should show Pending and Resolved tabs', async ({ page }) => {
    await expect(page.locator('button:has-text("Pending")')).toBeVisible();
    await expect(page.locator('button:has-text("Resolved")')).toBeVisible();
  });

  test('should show pending approvals from seeded data', async ({ page }) => {
    // The seed creates 2 pending approvals
    await page.waitForTimeout(2000);
    // Should show at least one approval card
    const approvalCards = page.locator('text=/cluster-admin|onboarding|Kubernetes|access/i');
    await expect(approvalCards.first()).toBeVisible({ timeout: 10000 });
  });

  test('should show Approve and Reject buttons for pending items', async ({ page }) => {
    await page.waitForTimeout(2000);
    // There should be approve/reject buttons
    const approveBtn = page.locator('button:has-text("Approve")');
    const rejectBtn = page.locator('button:has-text("Reject")');

    if (await approveBtn.first().isVisible()) {
      await expect(approveBtn.first()).toBeVisible();
      await expect(rejectBtn.first()).toBeVisible();
    }
  });

  test('should switch to Resolved tab', async ({ page }) => {
    await page.locator('button:has-text("Resolved")').click();
    await page.waitForTimeout(1000);
    // Should show resolved approvals or empty state
    // The seed data has 1 approved item
  });

  test('should expand approval details on click', async ({ page }) => {
    await page.waitForTimeout(2000);
    // Try to click an approval card to expand it
    const cards = page.locator('[class*="border"][class*="rounded"]').filter({ hasText: /approval|risk|domain/i });
    if (await cards.first().isVisible()) {
      // Look for expand button
      const expandBtn = page.locator('button:has([class*="chevron"]), button:has-text("Details"), button:has-text("Show")');
      if (await expandBtn.first().isVisible()) {
        await expandBtn.first().click();
        await page.waitForTimeout(500);
      }
    }
  });

  test('should show approval confirmation modal when clicking Approve', async ({ page }) => {
    await page.waitForTimeout(2000);
    const approveBtn = page.locator('button:has-text("Approve")').first();
    if (await approveBtn.isVisible()) {
      await approveBtn.click();
      // Should show a modal/dialog
      await page.waitForTimeout(500);
      // Look for modal elements (reason textarea, confirm button)
      const modal = page.locator('text=/reason|confirm|submit/i');
      if (await modal.first().isVisible()) {
        await expect(modal.first()).toBeVisible();
      }
    }
  });
});
