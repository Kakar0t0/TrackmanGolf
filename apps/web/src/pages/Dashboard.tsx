import type { Origin, ShotSummary } from '@golf/contracts';
import { ArrowRight, ChevronRight } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { PageHeading } from '../components/ui';
import { date, metricUnit, number, originLabel } from '../format';
import { useWorkspaceState } from '../state';
import type { Workspace } from '../workspace';

const shortDate = new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'short' });

function average(shots: ShotSummary[], key: 'carry_m' | 'speed_m_s') {
  const values = shots.flatMap((shot) => {
    const metric = shot.metrics[key];
    return typeof metric?.value === 'number' && metric.status !== 'UNAVAILABLE' ? [metric.value] : [];
  });
  return {
    count: values.length,
    value: values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null,
  };
}

function averageLabel(value: number | null, unit: { factor: number; label: string }) {
  return value == null ? '—' : `${number.format(value * unit.factor)} ${unit.label}`;
}

const statStatus = { estimated: 'Estimé', simulated: 'Simulé', unavailable: 'Indisponible' };

function Stat({ label, value, unit, status, sample }: {
  label: string; value: string; unit?: string; status?: keyof typeof statStatus; sample?: number;
}) {
  return <div className="metric-tile">
    <span className="metric-name">{label}</span>
    <span className="metric-number">{value} {unit && <small>{unit}</small>}</span>
    {status && <span className={`metric-status ${status}`}>
      {statStatus[status]}{sample ? ` · ${sample} ${sample === 1 ? 'frappe' : 'frappes'}` : ''}
    </span>}
  </div>;
}

export function DashboardPage({ workspace }: { workspace: Workspace }) {
  const [origin, setOrigin] = useState<Origin>('REAL');
  const units = useWorkspaceState((state) => state.units);
  const selectSession = useWorkspaceState((state) => state.selectSession);
  const shots = workspace.shots.filter((shot) => shot.origin === origin);
  const sessions = workspace.sessions.filter((session) => session.origin === origin).slice()
    .sort((left, right) => right.created_at.localeCompare(left.created_at));
  const speed = average(shots, 'speed_m_s');
  const carry = average(shots, 'carry_m');
  const total = sessions.reduce((count, session) => count + session.shot_count, 0);
  const distanceUnit = metricUnit('m', units);
  const speedUnit = metricUnit('m/s', units);
  const clubs = workspace.clubs.flatMap((club) => {
    const group = shots.filter((shot) => shot.club_id === club.id);
    return group.length ? [{ club, count: group.length, speed: average(group, 'speed_m_s').value, carry: average(group, 'carry_m').value }] : [];
  });
  const carrySeries = shots.flatMap((shot) => {
    const metric = shot.metrics.carry_m;
    return typeof metric?.value === 'number' && metric.status === 'SIMULATED'
      ? [{ time: Date.parse(shot.created_at), carry: metric.value * distanceUnit.factor }]
      : [];
  }).sort((left, right) => left.time - right.time);
  const originOptions = ['REAL', 'SYNTHETIC'] as const;

  return <>
    <PageHeading title="Tableau de bord"><Link className="button primary" to="/practice">Ouvrir le practice <ArrowRight size={16} /></Link></PageHeading>
    <div className="toolbar">
      <div className="segmented" role="group" aria-label="Origine des frappes">
        {originOptions.map((option) => <button key={option} type="button" aria-pressed={origin === option} onClick={() => setOrigin(option)}>
          {originLabel[option]}
        </button>)}
      </div>
    </div>
    <div className="dashboard-layout">
      <section className="panel stack dashboard-summary">
        <h2>Vue d’ensemble</h2>
        <div className="metrics-strip dashboard-metrics">
          <Stat label="Sessions" value={number.format(sessions.length)} />
          <Stat label="Frappes enregistrées" value={number.format(total)} />
          <Stat label="Vitesse projetée moyenne" value={speed.value == null ? '—' : number.format(speed.value * speedUnit.factor)}
            unit={speed.value == null ? undefined : speedUnit.label} status={speed.value == null ? 'unavailable' : 'estimated'} sample={speed.count} />
          <Stat label="Carry moyen" value={carry.value == null ? '—' : number.format(carry.value * distanceUnit.factor)}
            unit={carry.value == null ? undefined : distanceUnit.label} status={carry.value == null ? 'unavailable' : 'simulated'} sample={carry.count} />
        </div>
        {shots.length < total && <p className="hint">Les agrégats utilisent les {shots.length} dernières frappes chargées pour cette origine.</p>}
      </section>
      <section className="panel stack dashboard-progression">
        <div className="row-between"><h2>Évolution du carry</h2>{carrySeries.length > 0 && <span className="metric-status simulated">Simulé</span>}</div>
        {!carrySeries.length
          ? <p className="hint">Les frappes avec une simulation exploitable apparaîtront ici.</p>
          : <div className="dashboard-chart" role="img" aria-label={`Évolution des carries simulés sur ${carrySeries.length} frappes, en ${distanceUnit.label}`}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={carrySeries} margin={{ left: 0, right: 12, top: 8, bottom: 4 }}>
                <CartesianGrid vertical={false} stroke="var(--stroke)" strokeDasharray="3 4" />
                <XAxis dataKey="time" type="number" domain={['dataMin', 'dataMax']} tickFormatter={(value: number) => shortDate.format(value)}
                  axisLine={false} tickLine={false} tick={{ fill: 'var(--muted)', fontSize: 11 }} minTickGap={24} />
                <YAxis width={47} unit={` ${distanceUnit.label}`} axisLine={false} tickLine={false} tick={{ fill: 'var(--muted)', fontSize: 11 }} />
                <Tooltip labelFormatter={(value) => date.format(Number(value))}
                  formatter={(value) => [`${number.format(Number(value))} ${distanceUnit.label}`, 'Carry simulé']}
                  contentStyle={{ background: 'var(--field)', borderColor: 'var(--stroke)', borderRadius: 6, color: 'var(--text)' }} />
                <Line dataKey="carry" stroke="var(--accent)" strokeWidth={2} dot={{ r: 3, fill: 'var(--accent)' }} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>}
      </section>
      <section className="panel stack dashboard-sessions">
        <div className="row-between"><h2>Dernières sessions</h2><Link to="/historique" className="text-link">Historique <ArrowRight size={14} /></Link></div>
        {!sessions.length && <p className="hint">Aucune session dans cette vue.</p>}
        {sessions.slice(0, 5).map((session) => <Link className="record-button" to="/expert" key={session.id}
          onClick={() => selectSession(session.id)}>
          <span><strong>{session.name}</strong><small>{date.format(new Date(session.created_at))} · {session.shot_count} {session.shot_count === 1 ? 'frappe' : 'frappes'}</small></span>
          <ChevronRight size={16} aria-hidden="true" />
        </Link>)}
      </section>
      <section className="panel stack dashboard-clubs">
        <div className="row-between"><h2>Par club</h2><Link to="/sac" className="text-link">Mon sac <ArrowRight size={14} /></Link></div>
        {!clubs.length ? <p className="hint">Après une frappe, son club apparaît dans ce tableau.</p> :
          <div className="table-scroll"><table>
            <thead><tr><th>Club</th><th>Frappes</th><th>Vitesse projetée moyenne</th><th>Carry moyen simulé</th></tr></thead>
            <tbody>{clubs.map(({ club, count, speed: clubSpeed, carry: clubCarry }) => <tr key={club.id}>
              <th scope="row">{club.name}</th><td>{count}</td><td>{averageLabel(clubSpeed, speedUnit)}</td><td>{averageLabel(clubCarry, distanceUnit)}</td>
            </tr>)}</tbody>
          </table></div>}
      </section>
    </div>
  </>;
}
