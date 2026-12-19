import { randomUUID } from 'node:crypto';
import { existsSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig } from '@playwright/test';

const root = fileURLToPath(new URL('../..', import.meta.url));
const apiPort = 18765;
const webPort = 15173;
const baseURL = `http://127.0.0.1:${webPort}`;
const python = process.env.GOLF_TEST_PYTHON ?? join(root, '.venv', 'Scripts', 'python.exe');
const run = process.env.GOLF_E2E_RUN ?? join(root, '.run', 'e2e', randomUUID());
const browserDir = join(root, '.tools', 'playwright');

process.env.GOLF_TEST_PYTHON = python;
process.env.GOLF_E2E_RUN = run;
process.env.GOLF_API_PORT = String(apiPort);
process.env.GOLF_WEB_PORT = String(webPort);
if (existsSync(browserDir)) process.env.PLAYWRIGHT_BROWSERS_PATH ??= browserDir;
for (const name of ['ffmpeg', 'ffprobe']) {
  const executable = join(root, '.tools', 'ffmpeg-9.1-essentials_build', 'bin', `${name}.exe`);
  if (existsSync(executable)) process.env[`GOLF_${name.toUpperCase()}`] ??= executable;
}

export default defineConfig({
  testDir: './e2e',
  globalSetup: './e2e/setup.ts',
  workers: 1,
  timeout: 120_000,
  expect: { timeout: 8_000 },
  outputDir: join(run, 'artifacts'),
  reporter: [['list'], ['json', { outputFile: join(run, 'playwright-results.json') }]],
  use: {
    baseURL,
    actionTimeout: 12_000,
    viewport: { width: 1440, height: 1000 },
    reducedMotion: 'reduce',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    launchOptions: { args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] },
  },
});
