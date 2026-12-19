import { Crosshair, Menu, ScanLine, SlidersHorizontal, X } from 'lucide-react';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import type { Workspace } from '../workspace';
import { Feedback } from './ui';
import '../navigation.css';

const expertPages = [
  { to: '/expert', label: 'Analyses', icon: SlidersHorizontal },
  { to: '/laboratoire', label: 'Laboratoire vidéo', icon: ScanLine },
  { to: '/calibration', label: 'Calibration', icon: Crosshair },
  { to: '/parametres', label: 'Paramètres', icon: SlidersHorizontal },
];

function Brand() {
  return <Link to="/practice" className="brand" aria-label="Ligne de jeu, ouvrir le practice">
    <svg viewBox="0 0 52 38" width="47" height="36" fill="currentColor" aria-hidden="true">
      <path d="M1 33C11 10 29 1 43 7C26 6 13 19 9 33ZM15 33C19 21 29 13 38 12C31 16 24 24 22 33Z" />
      <circle cx="45" cy="12" r="5"/>
    </svg>
    <strong>Ligne de jeu</strong>
  </Link>;
}

export function Shell({ workspace, children }: { workspace: Workspace; children: ReactNode }) {
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const expert = expertPages.some((page) => page.to === pathname);
  useEffect(() => {
    setOpen(false);
    window.scrollTo(0, 0);
  }, [pathname]);
  return <div className={pathname === '/practice' ? 'app-shell at-tee' : 'app-shell'}>
    <a className="skip-link" href="#contenu">Aller au contenu</a>
    <header className="topline" onKeyDown={(event) => {
      if (event.key === 'Escape' && open) { setOpen(false); menuButton.current?.focus(); }
    }}>
      <div className="nav-wrap">
        <Brand />
        <button ref={menuButton} className="nav-toggle" aria-label="Menu" aria-expanded={open} aria-controls="primary"
          onClick={() => setOpen(!open)}>{open ? <X /> : <Menu />}</button>
        <nav id="primary" data-open={open} className="main-links" aria-label="Navigation principale" onClick={() => setOpen(false)}>
          <NavLink to="/practice">Practice</NavLink>
          <NavLink to="/historique">Historique</NavLink>
          <NavLink to="/tableau-de-bord">Statistiques</NavLink>
          <NavLink to="/sac">Mon sac</NavLink>
          <NavLink to="/expert" className={expert ? 'expert-entry active' : 'expert-entry'}>
            <SlidersHorizontal size={17} aria-hidden="true" />Mode expert
          </NavLink>
        </nav>
      </div>
    </header>
    {expert && <nav className="expert-links" aria-label="Mode expert">
      {expertPages.map(({ to, label, icon: Icon }) => <NavLink key={to} to={to} end>
        <Icon size={16} aria-hidden="true" />{label}
      </NavLink>)}
    </nav>}
    <main className="app-content" id="contenu" tabIndex={-1}>
      {workspace.error && <div className="connection-error">
        <Feedback text={workspace.error} error />
        <button type="button" className="button secondary" onClick={() => void workspace.refresh()}>Réessayer</button>
      </div>}
      {children}
    </main>
  </div>;
}
