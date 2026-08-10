import { test, expect } from '@playwright/test';
import { waitForAppReady } from './helpers';

test.describe('UI Responsiveness & Error States', () => {
  test('should render without JavaScript errors on dashboard', async ({ page }) => {
    const errors: string[] = [];
    page.on('pageerror', (err) => errors.push(err.message));

    await page.goto('/dashboard');
    await waitForAppReady(page);
    await page.waitForTimeout(3000);

    const criticalErrors = errors.filter(
      (e) => !e.includes('ResizeObserver') && !e.includes('Non-Error')
    );
    expect(criticalErrors).toEqual([]);
  });

  test('should render without JavaScript errors on workflows page', async ({ page }) => {
    const errors: string[] = [];
    page.on('pageerror', (err) => errors.push(err.message));

    await page.goto('/workflows');
    await waitForAppReady(page);
    await page.waitForTimeout(2000);

    const criticalErrors = errors.filter(
      (e) => !e.includes('ResizeObserver') && !e.includes('Non-Error')
    );
    expect(criticalErrors).toEqual([]);
  });

  test('should render without JavaScript errors on approvals page', async ({ page }) => {
    const errors: string[] = [];
    page.on('pageerror', (err) => errors.push(err.message));

    await page.goto('/approvals');
    await waitForAppReady(page);
    await page.waitForTimeout(2000);

    const criticalErrors = errors.filter(
      (e) => !e.includes('ResizeObserver') && !e.includes('Non-Error')
    );
    expect(criticalErrors).toEqual([]);
  });

  test('should render without JavaScript errors on audit page', async ({ page }) => {
    const errors: string[] = [];
    page.on('pageerror', (err) => errors.push(err.message));

    await page.goto('/audit');
    await waitForAppReady(page);
    await page.waitForTimeout(2000);

    const criticalErrors = errors.filter(
      (e) => !e.includes('ResizeObserver') && !e.includes('Non-Error')
    );
    expect(criticalErrors).toEqual([]);
  });

  test('should render without JavaScript errors on knowledge page', async ({ page }) => {
    const errors: string[] = [];
    page.on('pageerror', (err) => errors.push(err.message));

    await page.goto('/knowledge');
    await waitForAppReady(page);
    await page.waitForTimeout(2000);

    const criticalErrors = errors.filter(
      (e) => !e.includes('ResizeObserver') && !e.includes('Non-Error')
    );
    expect(criticalErrors).toEqual([]);
  });

  test('should not have 500 errors on dashboard load', async ({ page }) => {
    const failedRequests: string[] = [];
    page.on('response', (response) => {
      if (response.status() >= 500) {
        failedRequests.push(`${response.status()} ${response.url()}`);
      }
    });

    await page.goto('/dashboard');
    await waitForAppReady(page);
    await page.waitForTimeout(3000);

    expect(failedRequests).toEqual([]);
  });

  test('should not have 500 errors across all pages', async ({ page }) => {
    const failedRequests: string[] = [];
    page.on('response', (response) => {
      if (response.status() >= 500) {
        failedRequests.push(`${response.status()} ${response.url()}`);
      }
    });

    await page.goto('/dashboard');
    await waitForAppReady(page);
    await page.waitForTimeout(1000);

    const pages = ['/workflows', '/approvals', '/audit', '/knowledge'];
    for (const p of pages) {
      await page.goto(p);
      await page.waitForTimeout(2000);
    }

    expect(failedRequests).toEqual([]);
  });
});
