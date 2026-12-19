import type { Origin } from '@golf/contracts';
import type { ReactNode } from 'react';
import { AlertCircle, FlaskConical, Video } from 'lucide-react';
import { originLabel } from '../format';

export function PageHeading({ title, children }: { title: string; children?: ReactNode }) {
  return <header className="page-heading"><h1>{title}</h1>{children && <div className="heading-actions">{children}</div>}</header>;
}

export function OriginTag({ origin }: { origin: Origin }) {
  const Icon = origin === 'SYNTHETIC' ? FlaskConical : Video;
  return <span className={`origin-tag origin-${origin.toLowerCase()}`}><Icon size={14} aria-hidden="true" />{originLabel[origin]}</span>;
}

export function Feedback({ text, error = false }: { text: string; error?: boolean }) {
  return <div className={`feedback${error ? ' feedback-error' : ''}`} role={error ? 'alert' : 'status'}>
    {error && <AlertCircle size={18} aria-hidden="true" />}
    <span>{text}</span>
  </div>;
}
