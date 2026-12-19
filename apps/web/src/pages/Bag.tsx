import { Plus } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import type { Club } from '@golf/contracts';
import { api, errorMessage } from '../api';
import { Feedback, PageHeading } from '../components/ui';
import { metricUnit, number } from '../format';
import { useWorkspaceState } from '../state';
import type { Workspace } from '../workspace';

const categories: Record<Club['category'], string> = {
  DRIVER: 'Driver', WOOD: 'Bois', HYBRID: 'Hybride', IRON: 'Fer', WEDGE: 'Wedge', PUTTER: 'Putter', CUSTOM: 'Personnalisé',
};

export function BagPage({ workspace }: { workspace: Workspace }) {
  const units = useWorkspaceState((state) => state.units);
  const [formOpen, setFormOpen] = useState(false);
  const [name, setName] = useState('');
  const [category, setCategory] = useState<Club['category']>('IRON');
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);
  const real = workspace.shots.filter((shot) => shot.origin === 'REAL');
  const distanceUnit = metricUnit('m', units);

  async function add(event: FormEvent) {
    event.preventDefault();
    setPending(true);
    setError('');
    try {
      await api.club(name.trim(), category);
      setName('');
      setFormOpen(false);
      await workspace.refresh();
    } catch (failure) { setError(errorMessage(failure)); }
    finally { setPending(false); }
  }

  return <>
    <PageHeading title="Sac de golf">
      <button className="button primary" onClick={() => setFormOpen(!formOpen)}><Plus size={17} /> Ajouter un club</button>
    </PageHeading>
    {formOpen && <form className="panel inline-form" onSubmit={add}>
      <label>Nom du club<input value={name} onChange={(event) => setName(event.target.value)} required maxLength={80} autoFocus /></label>
      <label>Catégorie<select value={category} onChange={(event) => setCategory(event.target.value as Club['category'])}>
        {Object.entries(categories).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select></label>
      <button className="button primary" type="submit" disabled={pending || !name.trim()}>Enregistrer le club</button>
    </form>}
    {error && <Feedback text={error} error />}
    <section className="panel stack">
      <div className="section-title"><h2>Mes clubs</h2><p>Carry simulé à partir des captures réelles récentes.</p></div>
      <div className="table-scroll">
        <table>
          <thead><tr><th>Club</th><th>Catégorie</th><th>Frappes</th><th>Carry moyen</th><th>Carry le plus long</th></tr></thead>
          <tbody>{workspace.clubs.map((club) => {
            const shots = real.filter((shot) => shot.club_id === club.id);
            const carry = shots.flatMap((shot) => shot.metrics.carry_m?.value == null ? [] : [shot.metrics.carry_m.value]);
            const format = (meters: number) => `${number.format(meters * distanceUnit.factor)} ${distanceUnit.label}`;
            return <tr key={club.id}>
              <th scope="row">{club.name}</th><td>{categories[club.category]}</td><td>{shots.length}</td>
              <td>{carry.length ? format(carry.reduce((sum, value) => sum + value, 0) / carry.length) : '—'}</td>
              <td>{carry.length ? format(Math.max(...carry)) : '—'}</td>
            </tr>;
          })}</tbody>
        </table>
      </div>
    </section>
  </>;
}
