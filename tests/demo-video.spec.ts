import { test, expect } from '@playwright/test';
import { waitForAppReady } from './helpers';

/**
 * Demo video recording script.
 * Run with: npx playwright test tests/demo-video.spec.ts --project=demo
 *
 * This test walks through the entire app at a deliberate pace while
 * Playwright records the browser viewport as a video file.
 */

// Helper: pause for the viewer to read the screen
const pause = (ms: number) => new Promise(r => setTimeout(r, ms));

// Helper: smooth scroll to bottom of main content
async function scrollDown(page: any, pixels = 400) {
  await page.evaluate((px: number) => {
    document.querySelector('main')?.scrollBy({ top: px, behavior: 'smooth' });
  }, pixels);
  await pause(1500);
}

// Helper: smooth scroll to top
async function scrollToTop(page: any) {
  await page.evaluate(() => {
    document.querySelector('main')?.scrollTo({ top: 0, behavior: 'smooth' });
  });
  await pause(800);
}

test('AgentOps Platform Demo', async ({ page }) => {
  // ═══════════════════════════════════════════════════════════════════════════
  // SEGMENT 1: Dashboard (0:00 - 0:20)
  // ═══════════════════════════════════════════════════════════════════════════
  await page.goto('/dashboard');
  await waitForAppReady(page);
  await pause(4000); // Let metrics load and viewer see the dashboard

  // Show metric cards
  await expect(page.locator('main').getByText('Total Workflows')).toBeVisible();
  await pause(3000);

  // Scroll to charts
  await scrollDown(page, 350);
  await pause(3000);

  // Scroll to agent invocations & audit activity
  await scrollDown(page, 400);
  await pause(3000);

  // Scroll further to recent audit
  await scrollDown(page, 400);
  await pause(2000);

  // ═══════════════════════════════════════════════════════════════════════════
  // SEGMENT 2: Run HR Workflow - PTO Policy Question (0:20 - 0:50)
  // ═══════════════════════════════════════════════════════════════════════════
  await page.locator('nav a >> text="Run Workflow"').first().click();
  await expect(page.locator('header h1')).toHaveText('Run Workflow');
  await pause(2000);

  // Select HR domain
  await page.locator('button:has-text("HR")').first().click();
  await pause(1500);

  // Click PTO Policy Question example
  await page.locator('text=PTO Policy Question').click();
  await pause(2000);

  // Click Run Workflow
  await page.locator('button:has-text("Run Workflow")').click();
  await pause(2000);

  // Wait for streaming to complete — watch events appear
  await expect(
    page.locator('text=/Workflow complete/i').first()
  ).toBeVisible({ timeout: 60000 });
  await pause(4000);

  // Scroll down to see the full result
  await scrollDown(page, 300);
  await pause(4000);

  // ═══════════════════════════════════════════════════════════════════════════
  // SEGMENT 3: Run IT Security Incident (triggers approval) (0:50 - 1:10)
  // ═══════════════════════════════════════════════════════════════════════════
  await scrollToTop(page);
  await pause(1000);

  // Select IT domain
  await page.locator('button:has-text("IT")').first().click();
  await pause(1500);

  // Click Security Incident example
  await page.locator('text=Security Incident').click();
  await pause(2000);

  // Click Run Workflow
  await page.locator('button:has-text("Run Workflow")').click();
  await pause(2000);

  // Wait for completion — this should trigger approval
  await expect(
    page.locator('text=/Workflow complete/i').first()
  ).toBeVisible({ timeout: 60000 });
  await pause(3000);

  // Scroll to see approval banner and result
  await scrollDown(page, 300);
  await pause(4000);

  // ═══════════════════════════════════════════════════════════════════════════
  // SEGMENT 4: Approval Queue (1:10 - 1:25)
  // ═══════════════════════════════════════════════════════════════════════════
  await page.locator('nav a >> text="Approval Queue"').first().click();
  await expect(page.locator('header h1')).toHaveText('Approval Queue');
  await pause(3000);

  // Click Approve on first pending item
  const approveBtn = page.locator('button:has-text("Approve")').first();
  if (await approveBtn.isVisible({ timeout: 5000 })) {
    await approveBtn.click();
    await pause(1500);

    // Fill reason in modal
    const reasonTextarea = page.locator('textarea');
    if (await reasonTextarea.isVisible({ timeout: 3000 })) {
      await reasonTextarea.fill('Verified incident is legitimate. Approved for immediate investigation.');
      await pause(1500);

      // Confirm approval
      const confirmBtn = page.locator('button:has-text("Approve")').last();
      await confirmBtn.click();
      await pause(3000);
    }
  }

  // Show Resolved tab
  await page.locator('button:has-text("Resolved")').click();
  await pause(3000);

  // ═══════════════════════════════════════════════════════════════════════════
  // SEGMENT 5: Knowledge Base + RAG Query (1:25 - 1:40)
  // ═══════════════════════════════════════════════════════════════════════════
  await page.locator('nav a >> text="Knowledge Base"').first().click();
  await expect(page.locator('header h1')).toHaveText('Knowledge Base');
  await pause(3000);

  // Browse documents
  await scrollDown(page, 300);
  await pause(2000);
  await scrollToTop(page);
  await pause(1000);

  // Switch to Test Query tab
  await page.locator('button:has-text("Test Query")').click();
  await pause(1500);

  // Type a query
  const queryTextarea = page.locator('textarea');
  await queryTextarea.fill('What are the expense reimbursement approval thresholds?');
  await pause(1500);

  // Search
  await page.locator('button:has-text("Search")').click();
  await pause(1000);

  // Wait for results
  await expect(page.locator('text=/result/i').first()).toBeVisible({ timeout: 15000 });
  await pause(4000);

  // ═══════════════════════════════════════════════════════════════════════════
  // SEGMENT 6: Audit Log (1:40 - 1:55)
  // ═══════════════════════════════════════════════════════════════════════════
  await page.locator('nav a >> text="Audit Log"').first().click();
  await expect(page.locator('header h1')).toHaveText('Audit Log');
  await pause(3000);

  // Show the entries
  await expect(page.locator('text=Showing')).toBeVisible({ timeout: 10000 });
  await pause(2000);

  // Filter by action type
  const actionFilter = page.locator('select').first();
  await actionFilter.selectOption({ index: 2 });
  await pause(2500);

  // Expand a row to show details
  const expandChevron = page.locator('table tbody tr td:last-child').first();
  await expandChevron.click();
  await pause(3000);

  // ═══════════════════════════════════════════════════════════════════════════
  // SEGMENT 7: Closing - Back to Dashboard (1:55 - 2:00)
  // ═══════════════════════════════════════════════════════════════════════════
  await page.locator('nav a >> text="Dashboard"').first().click();
  await expect(page.locator('header h1')).toHaveText('Dashboard');
  await pause(5000);
});
