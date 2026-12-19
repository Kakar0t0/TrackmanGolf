import { lazy, Suspense } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { Shell } from './components/Shell';
import { Feedback } from './components/ui';
import { useWorkspace } from './workspace';
import { LabPage } from './pages/Lab';
import { CalibrationPage } from './pages/Calibration';
import { BagPage } from './pages/Bag';
import { SettingsPage } from './pages/Settings';

const PracticePage = lazy(() => import('./pages/Practice').then(({ PracticePage }) => ({ default: PracticePage })));
const ExpertPage = lazy(() => import('./pages/Expert').then(({ ExpertPage }) => ({ default: ExpertPage })));
const DashboardPage = lazy(() => import('./pages/Dashboard').then(({ DashboardPage }) => ({ default: DashboardPage })));
const HistoryPage = lazy(() => import('./pages/History').then(({ HistoryPage }) => ({ default: HistoryPage })));

export function App() {
  const workspace = useWorkspace();
  return <Shell workspace={workspace}>
    <Suspense fallback={<Feedback text="Chargement de la vue…" />}>
      <Routes>
        <Route path="/tableau-de-bord" element={<DashboardPage workspace={workspace} />} />
        <Route path="/practice/:id?" element={<PracticePage workspace={workspace} />} />
        <Route path="/expert" element={<ExpertPage workspace={workspace} />} />
        <Route path="/laboratoire" element={<LabPage workspace={workspace} />} />
        <Route path="/calibration" element={<CalibrationPage workspace={workspace} />} />
        <Route path="/sac" element={<BagPage workspace={workspace} />} />
        <Route path="/historique" element={<HistoryPage workspace={workspace} />} />
        <Route path="/parametres" element={<SettingsPage workspace={workspace} />} />
        <Route path="*" element={<Navigate to="/practice" replace />} />
      </Routes>
    </Suspense>
  </Shell>;
}
