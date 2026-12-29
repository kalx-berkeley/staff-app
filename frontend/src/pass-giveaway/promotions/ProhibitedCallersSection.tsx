import { useCallback, useEffect, useState } from 'react';
import { adminProhibitedCallersAPI } from '../api';
import type { ProhibitedCaller } from '../types';
import { errorMessage } from '../../common/utils';
import SectionLink from '../../common/components/SectionLink';
import ProhibitedCallerCard from '../components/ProhibitedCallerCard';
import ProhibitedCallerAddForm from '../components/ProhibitedCallerAddForm';

/**
 * Promotions → Admin's Abusive Callers (caller ID decision 6): every number
 * the DJ studio is warned about. Admins can do everything DJs can, edit or
 * delete any note, change a number, and restore a removed one.
 */
const ProhibitedCallersSection = () => {
  const [includeRemoved, setIncludeRemoved] = useState(false);
  const [callers, setCallers] = useState<ProhibitedCaller[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    adminProhibitedCallersAPI
      .list(includeRemoved)
      .then(setCallers)
      .catch((err) => setError(errorMessage(err)));
  }, [includeRemoved]);

  useEffect(load, [load]);

  const changed = (caller: ProhibitedCaller) => {
    setCallers((prev) => {
      const list = prev ?? [];
      if (caller.removed_at && !includeRemoved) return list.filter((c) => c.id !== caller.id);
      return list.some((c) => c.id === caller.id)
        ? list.map((c) => (c.id === caller.id ? caller : c))
        : [caller, ...list];
    });
  };

  return (
    <section className="admin-section prohibited-callers-section" id="abusive-callers">
      <h2 className="section-heading">
        Abusive Callers
        <SectionLink anchor="abusive-callers" title="Abusive Callers" />
      </h2>
      <p>
        When one of these numbers calls the studio, the DJ pages warn the DJ not to answer. DJs in
        the studio add numbers and notes too.
      </p>
      <label className="checkbox-label">
        <input type="checkbox" checked={includeRemoved} onChange={(e) => setIncludeRemoved(e.target.checked)} />
        Show removed numbers
      </label>
      <ProhibitedCallerAddForm onAdd={adminProhibitedCallersAPI.add} onAdded={changed} />
      {error && <p className="error-message">{error}</p>}
      {callers?.length === 0 && <p>No numbers on the list.</p>}
      {callers && callers.length > 0 && (
        <ul className="prohibited-caller-list">
          {callers.map((caller) => (
            <ProhibitedCallerCard
              key={caller.id}
              caller={caller}
              client={adminProhibitedCallersAPI}
              onChange={changed}
              admin={adminProhibitedCallersAPI}
            />
          ))}
        </ul>
      )}
    </section>
  );
};

export default ProhibitedCallersSection;
