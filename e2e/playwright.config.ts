import { defineConfig } from '@playwright/test';

const run = [process.env.ITER || '1', process.env.E2E_GROUP].filter(Boolean).join('-');
const product = /^product(?:-|$)/.test(process.env.E2E_GROUP || '');
const testDir = product ? './product' : process.env.E2E_COMPLETED_OUTING_ID ? './observations' : './tests';

export default defineConfig({
  testDir,
  outputDir: `../.temp/playwright-output-${run}`,
  timeout: 90000,
  retries: 0,
  workers: 1,
  reporter: [['json', { outputFile: `../.temp/test-results-${run}.json` }], ['list']],
  use: {
    baseURL: `http://localhost:${process.env.FRONTEND_PORT || '3000'}`,
    actionTimeout: 12000,
    navigationTimeout: 15000,
    channel: 'chrome',
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
    locale: 'ko-KR',
    viewport: { width: 390, height: 844 },
  },
  projects: [{ name: 'chromium', use: { browserName: 'chromium' } }],
});
