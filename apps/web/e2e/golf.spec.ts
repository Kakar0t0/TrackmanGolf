import { mkdir, readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test, type Page } from '@playwright/test';
import type { Shot, ShotSummary } from '@golf/contracts';

type Capture = {
  file: string;
  pose_image: string;
  intrinsic_images: string[];
  calibration_args: {
    cols: number;
    rows: number;
    square_mm: number;
    tee_px: [number, number];
  };
  truth: { speed_m_s: number; angle_deg: number; fps: number };
  reference_plane?: { reference_px: [number, number][]; tee_px: [number, number]; width_mm: number; height_mm: number };
};

async function fixture(name: 'baseline' | 'stationary' | 'reference-slow' | 'mov-vfr' | 'automatic' | 'departure'): Promise<Capture> {
  return JSON.parse(await readFile(join(process.env.GOLF_E2E_RUN!, name, 'manifest.json'), 'utf8')) as Capture;
}

const visualDir = fileURLToPath(new URL('../../../.run/validation', import.meta.url));
const validationSession = 'Session de validation Chromium';
const validationCamera = 'Calibration vidéo Chromium';

function nav(page: Page) {
  return page.getByRole('navigation', { name: 'Navigation principale' });
}

async function primary(page: Page, name: string) {
  const menu = page.getByRole('button', { name: 'Menu', exact: true });
  if (await menu.isVisible()) await menu.click();
  await nav(page).getByRole('link', { name, exact: true }).click();
}

async function shotRequest(page: Page, id: string): Promise<Shot> {
  const response = await page.request.get(`/api/shots/${id}`);
  expect(response.ok()).toBeTruthy();
  return await response.json() as Shot;
}

async function waitForShot(page: Page, id: string, expected: ShotSummary['status'] = 'completed') {
  await expect.poll(async () => (await shotRequest(page, id)).status, { timeout: 45_000 }).toBe(expected);
  return shotRequest(page, id);
}

async function submitVideo(page: Page, file: Parameters<ReturnType<Page['getByLabel']>['setInputFiles']>[0]) {
  await page.getByLabel('Vidéo de frappe').setInputFiles(file);
  const response = page.waitForResponse((response) =>
    new URL(response.url()).pathname === '/api/shots' && response.request().method() === 'POST');
  const analyze = page.getByRole('button', { name: 'Analyser la vidéo' });
  await expect(analyze).toBeEnabled();
  await analyze.click();
  const result = await response;
  expect(result.status()).toBe(202);
  return await result.json() as ShotSummary;
}

async function measureVideo(page: Page, ticket: ShotSummary, fps?: number) {
  await page.getByLabel('Source du temps de capture').selectOption(fps === undefined ? 'native' : 'capture_fps');
  if (fps === undefined) {
    await page.getByRole('checkbox', { name: /horodatages du fichier suivent/ }).check();
  } else {
    await page.getByLabel('Cadence d’acquisition d’origine (i/s)').fill(String(fps));
    await page.getByRole('checkbox', { name: /l’export contient chaque image/ }).check();
  }
  const response = page.waitForResponse((candidate) =>
    new URL(candidate.url()).pathname === `/api/shots/${ticket.id}/measure` && candidate.request().method() === 'POST');
  await page.getByRole('button', { name: 'Calculer les mesures' }).click();
  const result = await response;
  expect(result.status()).toBe(200);
  return await result.json() as Shot;
}

async function startPractice(page: Page, file: Parameters<ReturnType<Page['getByLabel']>['setInputFiles']>[0], club: string) {
  const analyze = page.getByRole('button', { name: 'Analyser ma frappe' });
  await page.getByLabel('Vidéo de frappe').setInputFiles(file);
  await expect(analyze).toBeDisabled();
  await expect(analyze).toHaveAccessibleDescription('Choisissez le club utilisé pour cette frappe.');
  await page.getByRole('combobox', { name: 'Club utilisé' }).selectOption(club);
  await expect(analyze).toBeEnabled();
  const response = page.waitForResponse((response) =>
    new URL(response.url()).pathname === '/api/shots' && response.request().method() === 'POST');
  await analyze.click();
  const submitted = await response;
  expect(submitted.status()).toBe(202);
  return await submitted.json() as ShotSummary;
}

async function checkWidth(page: Page) {
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
}

test('Practice direct · vidéo et club suffisent pour deux frappes, vol 3D automatique et historique', async ({ page }) => {
  const data = await fixture('automatic');
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await mkdir(visualDir, { recursive: true });
  await page.goto('/');
  const analyze = page.getByRole('button', { name: 'Analyser ma frappe' });
  await expect(analyze).toBeDisabled();
  await expect(page.getByRole('combobox')).toHaveCount(1);
  await expect(page.locator('main').getByText(/Session|Calibration|Horodatage|Essai synthétique/i)).toHaveCount(0);
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: join(visualDir, 'accueil-practice.png'), animations: 'disabled' });
  await page.getByLabel('Vidéo de frappe').setInputFiles({ name: 'image.txt', mimeType: 'text/plain', buffer: Buffer.from('test') });
  await expect(page.getByRole('alert')).toHaveText('Choisissez une vidéo MP4 ou MOV.');
  await page.getByRole('button', { name: 'Retirer la vidéo' }).click();
  const first = await startPractice(page, data.file, 'iron-7');
  expect(first.calibration_id).toBeNull();
  expect(first.club_id).toBe('iron-7');
  expect(first.origin).toBe('SYNTHETIC');
  const progress = page.getByRole('region', { name: 'Analyse en cours' });
  await expect(progress.getByRole('listitem')).toContainText(['Analyse de la vidéo', 'Détection de la balle', 'Calcul des paramètres', 'Simulation de la trajectoire']);
  const shot = await waitForShot(page, first.id);
  expect(shot.vision?.automatic?.estimated_fps).toBeCloseTo(240);
  expect(shot.metrics.speed_m_s.status).toBe('ESTIMATED');
  expect(shot.metrics.total_m.status).toBe('SIMULATED');
  expect(shot.metrics.lateral_m.value).toBeNull();
  const score = page.getByRole('region', { name: 'Résultats de la frappe' });
  for (const label of ['Fiabilité limitée', 'Distance totale', 'Carry', 'Vitesse de balle', 'Angle de lancement', 'Hauteur maximale', 'Temps de vol', 'Déviation latérale', 'Indisponible']) {
    await expect(score).toContainText(label);
  }
  const scene = page.getByRole('img', { name: 'Practice de golf en 3D' });
  await expect(scene).toBeVisible({ timeout: 20_000 });
  const slider = page.getByRole('slider', { name: 'Temps du replay' });
  const readClock = () => slider.evaluate((node: HTMLInputElement) => node.valueAsNumber);
  await expect(slider).toHaveAttribute('max', String(shot.simulations.medium!.points.at(-1)!.t_s));
  await expect.poll(readClock, { timeout: 15_000 }).toBeGreaterThan(0);
  await expect(page.getByRole('button', { name: 'Pause', exact: true })).toBeVisible();
  await slider.press('End');
  await expect(page.getByRole('img', { name: 'Fin de la trajectoire' })).toBeVisible();
  await slider.blur();
  await page.screenshot({ path: join(visualDir, 'resultats-practice.png'), animations: 'disabled' });
  await page.getByRole('button', { name: 'Rejouer la trajectoire' }).click();
  await expect.poll(readClock).toBeLessThan(shot.simulations.medium!.total_time_s);
  await expect.poll(readClock).toBeGreaterThan(0);
  await page.getByRole('link', { name: 'Nouvelle frappe' }).click();
  await expect(analyze).toBeDisabled();
  for (const [width, height] of [[360, 800], [390, 844], [412, 915]]) {
    await page.setViewportSize({ width, height });
    await checkWidth(page);
    await expect(analyze).toBeInViewport({ ratio: 1 });
    if (width === 390) await page.screenshot({ path: join(visualDir, 'accueil-mobile.png'), animations: 'disabled' });
  }
  const second = await startPractice(page, data.file, 'driver');
  const secondResult = await waitForShot(page, second.id);
  expect(second.id).not.toEqual(first.id);
  expect(second.session_id).toEqual(first.session_id);
  expect(secondResult.metrics.speed_m_s.value).toBe(shot.metrics.speed_m_s.value);
  expect(secondResult.metrics.backspin_rpm.value).not.toBe(shot.metrics.backspin_rpm.value);
  await expect(scene).toBeVisible();
  await expect.poll(readClock).toBeGreaterThan(0);
  await slider.press('End');
  await expect(page.getByRole('img', { name: 'Fin de la trajectoire' })).toBeVisible();
  await slider.blur();
  await checkWidth(page);
  await page.screenshot({ path: join(visualDir, 'resultats-mobile.png'), fullPage: true, animations: 'disabled' });
  await page.getByRole('link', { name: /Enregistrée dans l’historique/ }).click();
  await expect(page.getByRole('combobox', { name: /^Origine/ })).toHaveValue('SYNTHETIC');
  await page.getByRole('combobox', { name: /^Session/ }).selectOption(first.session_id);
  await expect(page.getByRole('row').filter({ hasText: 'capture.mp4' })).toHaveCount(2);
  await page.getByRole('row').filter({ hasText: 'Fer 7' }).getByRole('button').click();
  await expect(page).toHaveURL(new RegExp(first.id + '$'));
  await expect(score).toContainText('Fiabilité limitée');
  await page.getByRole('link', { name: 'Détails en mode expert' }).click();
  await expect(page.getByRole('region', { name: 'Caractéristiques de la vidéo' })).toContainText('240 i/s · estimée');
  await expect(page.getByRole('link', { name: 'Damier complet' })).toBeVisible();
  expect(errors).toEqual([]);
});

test('Practice direct · angle seul sur ralenti incertain, balle immobile et fichier illisible', async ({ page }) => {
  await page.goto('/practice');
  const partial = await startPractice(page, (await fixture('reference-slow')).file, 'iron-7');
  const shot = await waitForShot(page, partial.id);
  expect(shot.metrics.angle_deg.status).toBe('ESTIMATED');
  expect(shot.metrics.speed_m_s.value).toBeNull();
  expect(shot.simulations).toEqual({});
  await expect(page.getByText(/cadence de capture est incertaine/)).toBeVisible();
  await expect(page.getByRole('img', { name: 'Trajectoire observée' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Rejouer la trajectoire' })).toHaveCount(0);
  await page.getByRole('link', { name: 'Nouvelle frappe' }).click();
  const ticket = await startPractice(page, (await fixture('stationary')).file, 'driver');
  await waitForShot(page, ticket.id);
  await expect(page.getByRole('status')).toContainText(/Aucun départ|assez visible/);
  await expect(page.getByRole('heading', { name: 'Frappe non détectée' })).toBeVisible();
  await page.getByRole('link', { name: 'Nouvelle frappe' }).click();
  const corrupt = await startPractice(page, { name: 'broken.mp4', mimeType: 'video/mp4', buffer: Buffer.from('erreur') }, 'driver');
  const failed = await waitForShot(page, corrupt.id, 'failed');
  expect(failed.origin).toBe('REAL');
  await expect(page.getByRole('alert')).toContainText('illisible');
  await page.getByRole('link', { name: 'Nouvelle frappe' }).click();
  await expect(page.getByRole('button', { name: 'Analyser ma frappe' })).toBeDisabled();
});

test.describe('Practice tactile', () => {
  test.use({ hasTouch: true, isMobile: true, viewport: { width: 390, height: 844 } });
  test('conserve le départ probable sans créer de vol artificiel', async ({ page }) => {
    await page.goto('/practice');
    const data = await fixture('departure');
    const ticket = await startPractice(page, data.file, 'wood-3');
    const shot = await waitForShot(page, ticket.id);
    expect(shot.vision?.quality.departure_candidate).toBeTruthy();
    expect(shot.metrics.departure_frame.status).toBe('ESTIMATED');
    expect(shot.simulations).toEqual({});
    await expect(page.getByRole('status')).toContainText('Départ probable');
    await expect(page.getByRole('img', { name: 'Balle probable avant le départ' })).toBeVisible();
    await expect.poll(() => page.getByAltText('Image originale de la frappe').evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
    const caption = page.locator('figure figcaption');
    await expect(caption).toContainText(`Image ${shot.metrics.departure_frame.value! - 1}`);
    expect(await caption.evaluate((node) =>
      node.getBoundingClientRect().top >= node.parentElement!.querySelector('img')!.getBoundingClientRect().bottom - 1,
    )).toBeTruthy();
    await checkWidth(page);
    await mkdir(visualDir, { recursive: true });
    await page.screenshot({ path: join(visualDir, 'depart-probable.png'), fullPage: true, animations: 'disabled' });
    await page.getByRole('link', { name: 'Nouvelle frappe' }).tap();
    await expect(page.getByRole('button', { name: 'Analyser ma frappe' })).toBeDisabled();
  });
});

test('navigue sur les pages et enregistre un club et des préférences', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Nouvelle frappe', exact: true })).toBeVisible();
  for (const [link, heading] of [
    ['Statistiques', 'Tableau de bord'], ['Mon sac', 'Sac de golf'], ['Historique', 'Historique'], ['Mode expert', 'Mode expert'],
    ['Laboratoire vidéo', 'Laboratoire vidéo'], ['Calibration', 'Calibration'], ['Paramètres', 'Paramètres'],
  ]) {
    await page.getByRole('navigation').getByRole('link', { name: link, exact: true }).click();
    await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible();
  }
  await page.getByRole('combobox', { name: /^Unités/ }).selectOption('imperial');
  await page.reload();
  await expect(page.getByRole('combobox', { name: /^Unités/ })).toHaveValue('imperial');
  await nav(page).getByRole('link', { name: 'Mon sac', exact: true }).click();
  await page.getByRole('button', { name: 'Ajouter un club' }).click();
  await page.getByLabel('Nom du club').fill('Fer d’essai Chromium');
  await page.getByRole('button', { name: 'Enregistrer le club' }).click();
  await expect(page.getByRole('row').filter({ hasText: 'Fer d’essai Chromium' })).toBeVisible();
});

test('importe sans calibration, complète au damier, simule, corrige et compare', async ({ page }) => {
  const data = await fixture('baseline');
  const runtimeErrors: string[] = [];
  page.on('pageerror', (error) => runtimeErrors.push(error.message));
  await page.goto('/expert');
  const analyze = page.getByRole('button', { name: 'Analyser la vidéo' });
  await page.getByLabel('Vidéo de frappe').setInputFiles(data.file);
  await expect(analyze).toBeDisabled();
  await expect(analyze).toHaveAccessibleDescription('Créez ou choisissez une session d’abord.');
  await page.getByRole('button', { name: 'Nouvelle session' }).click();
  await page.getByLabel('Nom de la session').fill(validationSession);
  await page.getByRole('combobox', { name: /^Type de session/ }).selectOption('SYNTHETIC');
  await page.getByRole('button', { name: 'Créer la session' }).click();
  await expect(page.getByRole('combobox', { name: /^Session/ }).locator('option:checked')).toContainText(validationSession);

  await expect(analyze).toBeEnabled();
  await page.getByLabel('Vidéo de frappe').setInputFiles([]);
  await expect(analyze).toBeDisabled();
  await expect(analyze).toHaveAccessibleDescription('Choisissez une vidéo pour lancer le suivi.');
  await page.getByLabel('Vidéo de frappe').setInputFiles({
    name: 'capture.txt', mimeType: 'text/plain', buffer: Buffer.from('format incompatible'),
  });
  await expect(analyze).toBeDisabled();
  await expect(page.getByRole('alert')).toContainText('Choisissez un fichier MP4 ou MOV.');
  const ticket = await submitVideo(page, data.file);
  expect(ticket.origin).toBe('SYNTHETIC');
  expect(ticket.calibration_id).toBeNull();
  const preliminary = await waitForShot(page, ticket.id);
  expect(preliminary.vision?.status).toBe('ok');
  expect(preliminary.vision?.observed?.departure_frame).toBeGreaterThan(0);
  expect(preliminary.metrics.speed_m_s).toMatchObject({ status: 'UNAVAILABLE', value: null });
  expect(preliminary.simulations).toEqual({});
  expect(preliminary.vision?.metadata.physical_fps).toBeNull();
  const preview = page.getByRole('region', { name: 'Suivi de la balle' });
  await expect(preview.getByText('Trajectoire observée', { exact: true })).toBeVisible();
  await expect(preview.locator('polyline.observed-path')).toBeVisible();
  await expect(preview.locator('.accepted-point')).toBeVisible();
  await preview.getByRole('button', { name: 'Image suivante' }).click();
  await expect.poll(() => preview.getByRole('img', { name: /Image vidéo originale/ })
    .evaluate((image: HTMLImageElement) => image.naturalWidth)).toBeGreaterThan(0);
  await expect(preview.locator('polyline.observed-path')).toBeVisible();
  await expect(page.getByRole('region', { name: 'Caractéristiques de la vidéo' })).toContainText('240 i/s');
  await mkdir(visualDir, { recursive: true });
  await page.screenshot({ path: join(visualDir, 'import-progressif-desktop.png'), fullPage: true, animations: 'disabled' });

  await page.getByRole('link', { name: 'Damier complet', exact: true }).click();
  await page.getByLabel('Nom de la configuration').fill(validationCamera);
  await page.getByRole('combobox', { name: /^Origine des images/ }).selectOption('SYNTHETIC');
  await page.getByLabel('Colonnes intérieures').fill(String(data.calibration_args.cols));
  await page.getByLabel('Rangées intérieures').fill(String(data.calibration_args.rows));
  await page.getByLabel('Case mesurée (mm)').fill(String(data.calibration_args.square_mm));
  await page.getByLabel('Vues du damier', { exact: true }).setInputFiles(data.intrinsic_images.slice(0, 1));
  await page.getByRole('button', { name: 'Continuer', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('entre 5 et 18 photos');
  await page.getByLabel('Vues du damier', { exact: true }).setInputFiles(data.intrinsic_images);
  await page.getByRole('button', { name: 'Continuer', exact: true }).click();
  await page.getByLabel('Photo de pose').setInputFiles(data.pose_image);
  const pose = page.getByRole('img', { name: /Photo de pose/ });
  await expect.poll(() => pose.evaluate((image: HTMLImageElement) => image.naturalWidth)).toBeGreaterThan(0);
  await page.getByLabel('Centre balle X (px)').fill(String(data.calibration_args.tee_px[0]));
  await page.getByLabel('Centre balle Y (px)').fill(String(data.calibration_args.tee_px[1]));
  await page.getByRole('button', { name: 'Calculer la calibration' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Configuration enregistrée' })).toBeVisible({ timeout: 35_000 });
  await page.getByRole('link', { name: 'Ouvrir le mode expert', exact: true }).click();
  await expect(page.getByLabel('Profil de calibration').locator('option:checked')).toHaveText(validationCamera);
  const result = await measureVideo(page, ticket);
  expect(result.id).toBe(ticket.id);
  expect(result.revision).toBe(preliminary.revision + 1);
  expect(result.vision?.status).toBe('ok');
  expect(result.metrics.speed_m_s.status).toBe('ESTIMATED');
  expect(Math.abs(result.metrics.speed_m_s.value! / data.truth.speed_m_s - 1)).toBeLessThan(0.05);
  expect(Math.abs(result.metrics.angle_deg.value! - data.truth.angle_deg)).toBeLessThan(2);
  expect(result.metrics.backspin_rpm.status).toBe('ESTIMATED');
  expect(result.metrics.carry_m.status).toBe('SIMULATED');
  const points = result.simulations.medium!.points;
  expect(points.length).toBeGreaterThan(2);
  await expect(page.getByRole('button', { name: 'Rejouer', exact: true })).toBeEnabled();
  const speedKmh = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 2 }).format(result.metrics.speed_m_s.value! * 3.6);
  const speedTile = page.locator('.metric-tile').filter({ hasText: 'Vitesse projetée' });
  await expect(speedTile.locator('.metric-number')).toContainText(`${speedKmh} km/h`);
  await expect(page.getByRole('img', { name: 'Practice de golf en 3D' })).toBeVisible();
  await page.getByRole('button', { name: 'Aérienne', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Aérienne', exact: true })).toHaveAttribute('aria-pressed', 'true');
  const slider = page.getByRole('slider', { name: 'Temps du replay' });
  await expect(slider).toHaveAttribute('max', String(points.at(-1)!.t_s));
  await page.getByLabel('Vitesse du replay').selectOption('0.25');
  await page.getByRole('button', { name: 'Rejouer', exact: true }).click();
  const pause = page.getByRole('button', { name: 'Pause', exact: true });
  await expect(pause).toBeVisible();
  await expect.poll(() => slider.evaluate((element: HTMLInputElement) => Number(element.value))).toBeGreaterThan(0);
  await pause.click();
  await expect(page.getByRole('button', { name: 'Lire', exact: true })).toBeVisible();
  await slider.press('End');
  await expect(page.getByRole('button', { name: 'Rejouer', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Vue départ', exact: true }).click();
  await mkdir(visualDir, { recursive: true });
  await page.screenshot({ path: join(visualDir, 'practice-desktop.png'), fullPage: true, animations: 'disabled' });

  await page.getByRole('link', { name: 'Examiner les images' }).click();
  const initialFrame = result.vision!.frames.find((frame) => frame.accepted)!;
  const image = page.getByRole('img', { name: `Image vidéo originale ${initialFrame.index + 1}` });
  await expect.poll(() => image.evaluate((element: HTMLImageElement) => element.naturalWidth)).toBeGreaterThan(0);
  const videoRange = await page.request.get(`/api/shots/${ticket.id}/media`, { headers: { Range: 'bytes=0-31' } });
  expect(videoRange.status()).toBe(206);
  expect(await videoRange.body()).toHaveLength(32);
  await page.getByRole('button', { name: 'Lecture du fichier' }).click();
  const video = page.locator('video[aria-label="Vidéo originale"]');
  await expect(video).toBeVisible();
  const canPlay = await video.evaluate((element: HTMLVideoElement) => element.canPlayType('video/mp4; codecs="avc1.42E01E"') !== '');
  if (canPlay) {
    await expect.poll(() => video.evaluate((element: HTMLVideoElement) => element.readyState)).toBeGreaterThan(0);
  } else {
    await expect(page.getByText('Les images décodées restent disponibles', { exact: false })).toBeVisible();
  }
  await page.getByRole('button', { name: 'Lecture du fichier' }).click();
  await page.getByRole('button', { name: 'Image suivante' }).click();
  await expect(page.getByRole('img', { name: `Image vidéo originale ${initialFrame.index + 2}` })).toBeVisible();
  await page.getByRole('button', { name: 'Image précédente' }).click();
  await page.getByRole('button', { name: 'Superpositions' }).click();
  await expect(page.locator('.image-overlay')).toHaveCount(0);
  await page.getByRole('button', { name: 'Superpositions' }).click();
  await expect(page.locator('.accepted-point')).toBeVisible();
  await page.getByRole('button', { name: 'Corriger un point' }).click();
  await page.getByLabel('X corrigé (px)').fill(String(initialFrame.point_px![0] + 0.125));
  await page.getByLabel('Y corrigé (px)').fill(String(initialFrame.point_px![1]));
  await page.getByLabel('Motif de correction').fill('Contrôle optique Chromium');
  await page.getByRole('button', { name: 'Enregistrer le point' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Correction enregistrée' })).toBeVisible();
  const revised = await shotRequest(page, ticket.id);
  expect(revised.revision).toBe(result.revision + 1);
  expect(revised.corrections).toContainEqual(expect.objectContaining({ frame_index: initialFrame.index, reason: 'Contrôle optique Chromium' }));
  expect(revised.simulations.medium!.points.length).toBeGreaterThan(2);
  await page.screenshot({ path: join(visualDir, 'laboratoire-desktop.png'), fullPage: true, animations: 'disabled' });

  await nav(page).getByRole('link', { name: 'Historique', exact: true }).click();
  await expect(page.getByRole('combobox', { name: /^Origine/ })).toHaveValue('SYNTHETIC');
  await page.getByRole('combobox', { name: /^Origine/ }).selectOption('REAL');
  await expect(page.getByRole('row').filter({ hasText: validationSession })).toHaveCount(0);
  await page.getByRole('combobox', { name: /^Origine/ }).selectOption('SYNTHETIC');
  await expect(page.getByRole('row').filter({ hasText: validationSession })).toBeVisible();
  const exported = page.waitForEvent('download');
  await page.getByRole('link', { name: 'JSON', exact: true }).click();
  const download = await exported;
  const exportResult = JSON.parse(await readFile((await download.path())!, 'utf8'));
  expect(exportResult.real).toHaveLength(0);
  expect(exportResult.synthetic).toContainEqual(expect.objectContaining({ id: ticket.id, revision: revised.revision }));

  await page.setViewportSize({ width: 390, height: 844 });
  await primary(page, 'Mode expert');
  await expect(page.getByRole('button', { name: 'Rejouer', exact: true })).toBeEnabled();
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
  await page.screenshot({ path: join(visualDir, 'practice-mobile.png'), fullPage: true, animations: 'disabled' });

  await page.setViewportSize({ width: 768, height: 1024 });
  const secondTicket = await submitVideo(page, data.file);
  await waitForShot(page, secondTicket.id);
  await measureVideo(page, secondTicket);
  await expect(page.getByRole('button', { name: 'Rejouer', exact: true })).toBeEnabled();
  await page.getByLabel('Comparer à').selectOption(ticket.id);
  await expect(page.getByText('Comparaison', { exact: true })).toBeVisible();
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);

  await primary(page, 'Historique');
  await page.getByRole('combobox', { name: /^Origine/ }).selectOption('SYNTHETIC');
  await page.getByRole('combobox', { name: /^Session/ }).selectOption(ticket.session_id);
  const comparisonInputs = page.getByRole('checkbox', { name: /^Comparer / });
  await expect(comparisonInputs).toHaveCount(2);
  await comparisonInputs.first().check();
  await comparisonInputs.last().check();
  await expect(page.getByRole('heading', { name: 'Trajectoires comparées' })).toBeVisible();
  await expect(page.locator('.recharts-line-curve')).toHaveCount(3);
  expect(runtimeErrors).toEqual([]);
});

test('garde la provenance de l’essai automatique et refuse de simuler une balle immobile ou un fichier corrompu', async ({ page }) => {
  await page.goto('/expert');
  const demoResponse = page.waitForResponse((response) =>
    new URL(response.url()).pathname === '/api/demo' && response.request().method() === 'POST');
  await page.getByRole('button', { name: 'Essai synthétique', exact: true }).click();
  const demo = await demoResponse;
  expect(demo.status()).toBe(202);
  const demoTicket = await demo.json() as ShotSummary;
  const demoResult = await waitForShot(page, demoTicket.id);
  expect(demoResult.origin).toBe('SYNTHETIC');
  expect(demoResult.synthetic_truth).toMatchObject({ has_shot: true });
  await expect(page.getByRole('button', { name: 'Rejouer', exact: true })).toBeEnabled();
  const stationary = await fixture('stationary');

  const stillTicket = await submitVideo(page, stationary.file);
  const stillResult = await waitForShot(page, stillTicket.id);
  expect(stillResult.vision?.status).toBe('insufficient_data');
  expect(stillResult.metrics.speed_m_s).toMatchObject({ status: 'UNAVAILABLE', value: null });
  expect(stillResult.simulations).toEqual({});
  await expect(page.getByRole('region', { name: 'Résultats de la frappe' }).getByRole('status'))
    .toContainText(/Aucun départ de la balle|La balle immobile n’a pas été repérée/);
  await expect(page.getByRole('slider', { name: 'Temps du replay' })).toHaveCount(0);

  const corruptTicket = await submitVideo(page, {
    name: 'capture-corrompue.mp4', mimeType: 'video/mp4', buffer: Buffer.from('pas un conteneur vidéo'),
  });
  const corruptResult = await waitForShot(page, corruptTicket.id, 'failed');
  expect(corruptResult.simulations).toEqual({});
  await expect(page.getByRole('alert').filter({ hasText: /conteneur vidéo est illisible|impossible/i })).toBeVisible();
});

test('lit les MOV, propose le bon temps et calibre depuis les repères de la vidéo', async ({ page }) => {
  await page.goto('/expert');
  await page.getByRole('button', { name: 'Nouvelle session' }).click();
  await page.getByLabel('Nom de la session').fill('Montage à repères');
  await page.getByLabel('Type de session').selectOption('SYNTHETIC');
  await page.getByRole('button', { name: 'Créer la session' }).click();
  await expect(page.getByRole('combobox', { name: 'Session', exact: true }).locator('option:checked')).toContainText('Montage à repères');

  const variable = await fixture('mov-vfr');
  const vfrTicket = await submitVideo(page, variable.file);
  const vfr = await waitForShot(page, vfrTicket.id);
  expect(vfr.vision?.observed).toBeTruthy();
  expect(vfr.vision?.metadata).toMatchObject({ format: 'MOV', codec: 'hevc', variable_frame_rate: true, physical_fps: null });
  await expect(page.getByRole('region', { name: 'Caractéristiques de la vidéo' })).toContainText('Cadence de présentation variable.');
  await expect(page.getByLabel('Source du temps de capture').locator('option[value="capture_fps"]')).toHaveCount(0);

  const slow = await fixture('reference-slow');
  const ticket = await submitVideo(page, slow.file);
  const initial = await waitForShot(page, ticket.id);
  expect(initial.vision?.observed).toBeTruthy();
  expect(initial.vision?.metadata).toMatchObject({ format: 'MOV', physical_fps: null, timing_options: ['capture_fps'] });
  await expect(page.getByRole('region', { name: 'Caractéristiques de la vidéo' })).toContainText('Métadonnée évoquant un ralenti.');
  await expect(page.getByLabel('Source du temps de capture').locator('option[value="native"]')).toHaveCount(0);
  await page.getByRole('button', { name: 'Calibrer avec des repères' }).click();
  const wizard = page.getByRole('form', { name: 'Assistant de calibration par repères' });
  const image = wizard.getByRole('img', { name: 'Image de calibration' });
  await expect.poll(() => image.evaluate((element: HTMLImageElement) => element.naturalWidth)).toBeGreaterThan(0);
  const box = (await image.boundingBox())!;
  const reference = slow.reference_plane!;
  const { width, height } = initial.vision!.metadata;
  for (const [x, y] of [...reference.reference_px, reference.tee_px]) {
    await image.click({ position: { x: x * box.width / width, y: y * box.height / height } });
  }
  await wizard.getByLabel('Largeur du rectangle (mm)').fill(String(reference.width_mm));
  await wizard.getByLabel('Hauteur du rectangle (mm)').fill(String(reference.height_mm));
  await wizard.getByRole('checkbox', { name: /dimensions sont mesurées/ }).check();
  await wizard.screenshot({ path: join(visualDir, 'calibration-reperes-desktop.png'), animations: 'disabled' });
  await wizard.getByRole('button', { name: 'Enregistrer la calibration' }).click();
  await expect(page.getByRole('status').filter({ hasText: /Profil.*enregistré/ })).toBeVisible();
  await expect(page.getByLabel('Profil de calibration').locator('option:checked')).toHaveText('Repères latéraux');
  const measured = await measureVideo(page, ticket, slow.truth.fps);
  expect(measured.vision?.metadata.physical_fps).toBeCloseTo(120);
  expect(measured.metrics.speed_m_s.status).toBe('ESTIMATED');
  expect(measured.metrics.carry_m.status).toBe('SIMULATED');
  expect(measured.vision?.quality.indicator).toBe('limited');
  await expect(page.getByRole('button', { name: 'Rejouer', exact: true })).toBeEnabled();
});
