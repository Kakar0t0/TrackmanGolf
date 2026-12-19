import { useEffect, useState } from 'react';
import { ArrowDownToLine, ArrowRight, ChevronLeft, ChevronRight } from 'lucide-react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from 'recharts';
import type { Origin, Shot, ShotSummary } from '@golf/contracts';
import { useNavigate } from 'react-router-dom';
import { api, errorMessage } from '../api';
import { Feedback, OriginTag, PageHeading } from '../components/ui';
import { date, displayMetric, metricUnit, number, shotStateLabel } from '../format';
import { useWorkspaceState, type Units } from '../state';
import { useShot, type Workspace } from '../workspace';

const PAGE_SIZE = 30;
const chartGrid = '#344236';
const chartText = '#a4b09f';

export function HistoryPage({ workspace }: { workspace: Workspace }) {
  const units = useWorkspaceState((state) => state.units);
  const chooseShot = useWorkspaceState((state) => state.selectShot);
  const navigate = useNavigate();
  const currentId = useWorkspaceState((state) => state.shotId);
  const [origin, setOrigin] = useState<Origin>(workspace.shots.find((item) => item.id === currentId)?.origin ?? 'REAL');
  const [club, setClub] = useState('');
  const [session, setSession] = useState('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [page, setPage] = useState(0);
  const [list, setList] = useState<ShotSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [chosen, setChosen] = useState<string[]>([]);
  const { shot: first } = useShot(chosen[0] ?? '');
  const { shot: second } = useShot(chosen[1] ?? '');
  const query = new URLSearchParams({ origin });
  if (club) query.set('club_id', club);
  if (session) query.set('session_id', session);
  if (from) query.set('from_at', new Date(`${from}T00:00:00`).toISOString());
  if (to) {
    const tomorrow = new Date(`${to}T00:00:00`);
    tomorrow.setDate(tomorrow.getDate() + 1);
    query.set('before_at', tomorrow.toISOString());
  }
  const datesValid = !from || !to || from <= to;
  const queryString = query.toString();
  const pageQuery = `${queryString}&limit=${PAGE_SIZE + 1}&offset=${page * PAGE_SIZE}`;

  useEffect(() => {
    if (!datesValid) return;
    const controller = new AbortController();
    setLoading(true);
    setError('');
    api.queryShots(pageQuery, controller.signal).then((shots) => {
      if (!controller.signal.aborted) { setList(shots); setLoading(false); }
    }).catch((failure) => {
      if (!controller.signal.aborted) { setError(errorMessage(failure)); setList([]); setLoading(false); }
    });
    return () => controller.abort();
  }, [pageQuery, datesValid, workspace.shots]);

  const hasNext = list.length > PAGE_SIZE;
  const shown = !loading && datesValid && !error ? list.slice(0, PAGE_SIZE) : [];
  function resetPage() { setChosen([]); setPage(0); }
  function toggle(id: string) {
    setChosen((current) => current.includes(id) ? current.filter((value) => value !== id) : [...current.slice(-1), id]);
  }

  return <>
    <PageHeading title="Historique">
      {datesValid && <>
        <a className="button secondary" href={`/api/export?format=csv&${queryString}`}><ArrowDownToLine size={16} /> CSV</a>
        <a className="button secondary" href={`/api/export?format=json&${queryString}`}><ArrowDownToLine size={16} /> JSON</a>
      </>}
    </PageHeading>
    <section className="panel toolbar history-filters" aria-label="Filtres de l’historique">
      <label>Origine<select value={origin} onChange={(event) => { setOrigin(event.target.value as Origin); setSession(''); resetPage(); }}>
        <option value="REAL">Captures réelles</option><option value="SYNTHETIC">Données synthétiques</option>
      </select></label>
      <label>Session<select value={session} onChange={(event) => { setSession(event.target.value); resetPage(); }}>
        <option value="">Toutes les sessions</option>
        {workspace.sessions.filter((item) => item.origin === origin).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select></label>
      <label>Club<select value={club} onChange={(event) => { setClub(event.target.value); resetPage(); }}>
        <option value="">Tous les clubs</option>
        {workspace.clubs.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select></label>
      <label>Du<input type="date" value={from} onChange={(event) => { setFrom(event.target.value); resetPage(); }} /></label>
      <label>Au<input type="date" value={to} onChange={(event) => { setTo(event.target.value); resetPage(); }} /></label>
    </section>
    {!datesValid && <Feedback text="La date de début doit précéder la date de fin." error />}
    {error && <Feedback text={error} error />}
    <section className="panel stack">
      <div className="row-between"><h2>Frappes enregistrées</h2><OriginTag origin={origin} /></div>
      {loading && datesValid ? <p className="hint" role="status">Chargement de l’historique…</p> :
        shown.length === 0 && datesValid && !error ? <p className="hint">Aucune frappe pour ces filtres.</p> :
          shown.length > 0 && <div className="table-scroll"><table>
            <thead><tr><th>Frappe</th><th>Club</th><th>Statut</th><th>Vitesse projetée</th><th>Carry simulé</th><th>Comparer</th></tr></thead>
            <tbody>{shown.map((item) => {
              const speed = displayMetric(item.metrics.speed_m_s, units);
              const carry = displayMetric(item.metrics.carry_m, units);
              return <tr key={item.id}>
                <th scope="row"><button className="text-link" type="button" onClick={() => { chooseShot(item.id, item.session_id); navigate(`/practice/${item.id}`); }}>
                  {date.format(new Date(item.created_at))} <ArrowRight size={14} />
                </button><small>{item.filename} · {workspace.sessions.find((record) => record.id === item.session_id)?.name}</small></th>
                <td>{workspace.clubs.find((record) => record.id === item.club_id)?.name ?? '—'}</td>
                <td>{shotStateLabel[item.status]}</td><td>{speed.value} {speed.unit}</td><td>{carry.value} {carry.unit}</td>
                <td><input aria-label={`Comparer ${item.filename} du ${date.format(new Date(item.created_at))}`} type="checkbox"
                  checked={chosen.includes(item.id)} disabled={item.metrics.carry_m?.value == null}
                  onChange={() => toggle(item.id)} /></td>
              </tr>;
            })}</tbody>
          </table></div>}
      {(page > 0 || hasNext) && <div className="actions">
        <button className="button secondary compact" disabled={page === 0 || loading} onClick={() => { setChosen([]); setPage(page - 1); }}><ChevronLeft size={16} /> Précédent</button>
        <span className="hint">Page {page + 1}</span>
        <button className="button secondary compact" disabled={!hasNext || loading} onClick={() => { setChosen([]); setPage(page + 1); }}>Suivant <ChevronRight size={16} /></button>
      </div>}
    </section>
    {first && second && <TrajectoryComparison first={first} second={second} units={units} />}
    {shown.some((item) => item.metrics.carry_m?.status === 'SIMULATED') && <HistoryCharts shots={shown} units={units} />}
  </>;
}

function HistoryCharts({ shots, units }: { shots: ShotSummary[]; units: Units }) {
  const unit = metricUnit('m', units);
  const data = [...shots].reverse().flatMap((shot) => {
    const carry = shot.metrics.carry_m;
    const lateral = shot.metrics.lateral_m;
    return carry?.status === 'SIMULATED' && carry.value !== null
      ? [{ index: shot.created_at, carry: carry.value * unit.factor, lateral: lateral?.value == null ? null : lateral.value * unit.factor }]
      : [];
  });
  return <div className="history-charts">
    <section className="panel stack">
      <div className="section-title"><h2>Évolution du carry</h2><p>Scénario intermédiaire, frappes affichées · {unit.label}</p></div>
      <div className="chart-box">
        <ResponsiveContainer width="100%" height={220}>
          <LineChart data={data} margin={{ left: 0, right: 12, bottom: 3 }}>
            <CartesianGrid stroke={chartGrid} strokeDasharray="3 4" />
            <XAxis dataKey="index" tickFormatter={(value: string) => value.slice(5, 10)} tick={{ fill: chartText, fontSize: 11 }} />
            <YAxis width={48} tick={{ fill: chartText, fontSize: 11 }} />
            <Tooltip formatter={(value) => `${number.format(Number(value))} ${unit.label}`}
              labelFormatter={(value) => date.format(new Date(String(value)))} />
            <Line dataKey="carry" name="Carry simulé" stroke="#bcf36b" strokeWidth={2} dot={{ r: 3 }} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </section>
    <section className="panel stack">
      <div className="section-title"><h2>Dispersion simulée</h2><p>Carry et déviation latérale du scénario intermédiaire · {unit.label}</p></div>
      {data.some((item) => item.lateral !== null) ? <div className="chart-box">
        <ResponsiveContainer width="100%" height={220}>
          <ScatterChart margin={{ left: 0, right: 12, bottom: 8 }}>
            <CartesianGrid stroke={chartGrid} strokeDasharray="3 4" />
            <XAxis type="number" dataKey="lateral" name="Déviation" tick={{ fill: chartText, fontSize: 11 }} unit={` ${unit.label}`} />
            <YAxis type="number" dataKey="carry" name="Carry" width={48} tick={{ fill: chartText, fontSize: 11 }} />
            <Tooltip formatter={(value) => `${number.format(Number(value))} ${unit.label}`} />
            <Scatter data={data.filter((item) => item.lateral !== null)} fill="#bcf36b" isAnimationActive={false} />
          </ScatterChart>
        </ResponsiveContainer>
      </div> : <p className="hint">Déviation indisponible.</p>}
    </section>
  </div>;
}

function TrajectoryComparison({ first, second, units }: { first: Shot; second: Shot; units: Units }) {
  const unit = metricUnit('m', units);
  const shots = [first, second];
  const paths = shots.map((shot) => shot.simulations.medium?.points
    .filter((point) => point.phase === 'flight')
    .map((point) => ({ forward: point.x_m * unit.factor, height: point.y_m * unit.factor })) ?? []);
  return <section className="panel stack">
    <div className="section-title"><h2>Trajectoires comparées</h2><p>Coupe verticale · hypothèse intermédiaire de chaque frappe · {unit.label}</p></div>
    <div className="row-wrap hint">
      {shots.map((shot, index) => <span className="legend-key" key={shot.id}><i className={`dot compare-${index}`} />{date.format(new Date(shot.created_at))}</span>)}
    </div>
    <div className="chart-box">
      <ResponsiveContainer width="100%" height={240}>
        <LineChart margin={{ left: 0, right: 16, bottom: 4 }}>
          <CartesianGrid stroke={chartGrid} strokeDasharray="3 4" />
          <XAxis type="number" dataKey="forward" tick={{ fill: chartText, fontSize: 11 }} />
          <YAxis type="number" dataKey="height" width={48} tick={{ fill: chartText, fontSize: 11 }} />
          <Tooltip formatter={(value) => `${number.format(Number(value))} ${unit.label}`} />
          {paths.map((path, index) => <Line key={shots[index].id} data={path} name={`Frappe ${index + 1}`}
            stroke={index === 0 ? '#bcf36b' : '#6ed4df'} strokeWidth={2} dataKey="height" dot={false} isAnimationActive={false} />)}
        </LineChart>
      </ResponsiveContainer>
    </div>
  </section>;
}
