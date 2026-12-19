import { execFileSync, spawn, type ChildProcess } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';

const runApi = `
import os
from pathlib import Path
from threading import Thread
from time import sleep
from uvicorn import Config, Server

server = Server(Config("apps.api.golf_api.main:app",
                       host="127.0.0.1", port=int(os.environ["GOLF_API_PORT"]),
                       log_level="warning"))
stop_file = Path(os.environ["GOLF_E2E_STOP"])

def stop_on_request():
    while not stop_file.exists():
        sleep(0.1)
    server.should_exit = True

Thread(target=stop_on_request, daemon=True).start()
server.run()
`;

async function waitReady(url: string, api: ChildProcess) {
  const deadline = Date.now() + 35_000;
  while (Date.now() < deadline) {
    if (api.exitCode !== null || api.signalCode !== null || !api.pid) {
      throw new Error(`Le serveur d’analyse s’est arrêté avant de répondre sur ${url}.`);
    }
    try {
      if ((await fetch(url, { signal: AbortSignal.timeout(600) })).ok) return;
    } catch { /* La socket n’est pas encore prête. */ }
    await delay(150);
  }
  throw new Error(`Délai de démarrage dépassé pour ${url}.`);
}

function stop(service: ChildProcess, stopFile: string) {
  if (service.exitCode !== null || service.signalCode !== null || !service.pid) return Promise.resolve();
  writeFileSync(stopFile, '');
  return new Promise<void>((resolve) => {
    const timer = setTimeout(() => { service.kill(); resolve(); }, 10_000);
    service.once('exit', () => { clearTimeout(timer); resolve(); });
  });
}

export default async function prepareFixturesAndServers() {
  const root = fileURLToPath(new URL('../../..', import.meta.url));
  const run = process.env.GOLF_E2E_RUN!;
  const python = process.env.GOLF_TEST_PYTHON!;
  mkdirSync(run, { recursive: true });
  for (const [name, options] of [
    ['baseline', []],
    ['automatic', ['--capture-tag']],
    ['departure', ['--fps', '30', '--speed', '73', '--angle', '11']],
    ['stationary', ['--stationary']],
    ['reference-slow', ['--reference', '--fps', '120', '--export-fps', '30', '--extension', '.mov']],
    ['mov-vfr', ['--extension', '.mov', '--codec', 'hevc', '--speed', '33', '--drop-frame', '1', '--drop-frame', '3']],
  ] as const) {
    execFileSync(python, ['-m', 'tools.synthetic.generator', join(run, name), ...options], {
      cwd: root, stdio: 'pipe', windowsHide: true, timeout: 45_000,
    });
  }
  const webRoot = join(root, 'apps', 'web');
  const web = await createServer({ root: webRoot, configFile: join(webRoot, 'vite.config.ts'), cacheDir: join(run, 'vite-cache') });
  const stopFile = join(run, 'stop-api');
  const api = spawn(python, ['-c', runApi], {
    cwd: root,
    env: { ...process.env, GOLF_DATA_DIR: join(run, 'data'), GOLF_E2E_STOP: stopFile },
    stdio: ['ignore', 'inherit', 'inherit'],
    windowsHide: true,
  });
  let spawnError: Error | undefined;
  api.once('error', (error) => { spawnError = error; });
  const close = async () => { await Promise.all([stop(api, stopFile), web.close()]); };
  try {
    const apiUrl = `http://127.0.0.1:${process.env.GOLF_API_PORT}/api/health`;
    const webUrl = `http://127.0.0.1:${process.env.GOLF_WEB_PORT}/api/health`;
    await Promise.all([waitReady(apiUrl, api), web.listen()]);
    await waitReady(webUrl, api);
    return close;
  } catch (error) {
    await close();
    throw spawnError ?? error;
  }
}
