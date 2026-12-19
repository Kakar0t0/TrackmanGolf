import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import type { Settings } from '@golf/contracts';

export const defaultSettings: Settings = {
  drag_coefficient: 0.25,
  lift_scale: 1.5,
  spin_source: 'manual',
  temperature_c: 15,
  altitude_m: 0,
  pressure_pa: null,
  relative_humidity: 0,
  wind_x_m_s: 0,
  wind_y_m_s: 0,
  wind_z_m_s: 0,
  surface: 'fairway',
  spin_rpms: [1500, 3500, 6500],
};

export type Units = 'metric' | 'imperial';
export type Graphics = 'balanced' | 'low';
type WorkspaceState = {
  sessionId: string;
  shotId: string;
  calibrationId: string;
  units: Units;
  graphics: Graphics;
  cloudy: boolean;
  settings: Settings;
  selectSession: (id: string) => void;
  selectShot: (id: string, sessionId?: string) => void;
  selectCalibration: (id: string) => void;
  setUnits: (units: Units) => void;
  setGraphics: (graphics: Graphics) => void;
  setCloudy: (cloudy: boolean) => void;
  setSettings: (settings: Settings) => void;
};

export const useWorkspaceState = create<WorkspaceState>()(persist((set) => ({
  sessionId: '',
  shotId: '',
  calibrationId: '',
  units: 'metric',
  graphics: 'balanced',
  cloudy: false,
  settings: defaultSettings,
  selectSession: (sessionId) => set({ sessionId, shotId: '' }),
  selectShot: (shotId, sessionId) => set((state) => ({ shotId, sessionId: sessionId ?? state.sessionId })),
  selectCalibration: (calibrationId) => set({ calibrationId }),
  setUnits: (units) => set({ units }),
  setGraphics: (graphics) => set({ graphics }),
  setCloudy: (cloudy) => set({ cloudy }),
  setSettings: (settings) => set({ settings }),
}), { name: 'ligne-de-jeu-preferences-v1' }));
