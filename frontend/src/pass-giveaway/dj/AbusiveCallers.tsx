import { useEffect, useState } from 'react';
import { prohibitedCallersAPI } from '../api';
import type { ProhibitedCaller } from '../types';
import { errorMessage } from '../../common/utils';
import { usePageTitle } from '../../common/hooks/usePageTitle';
import ProhibitedCallerCard from '../components/ProhibitedCallerCard';
import ProhibitedCallerAddForm from '../components/ProhibitedCallerAddForm';
import { useCallerId } from './callerId/callerIdContext';

/**
 * The DJ pages' Abusive Callers list (caller ID decision 21): the numbers
 * the studio is warned about, with their notes. DJs can add numbers and
 * notes, edit or delete the notes their on-air identity wrote, and remove a
 * number (which an admin can restore).
 */
const AbusiveCallers = () => {
  usePageTitle('Abusive Callers · DJ');
  const { refreshProhibited } = useCallerId();
  const [callers, setCallers] = useState<ProhibitedCaller[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    prohibitedCallersAPI
      .list()
      .then(setCallers)
      .catch((err) => setError(errorMessage(err)));
  }, []);

  // Keep the list in order, and the warnings up to date
  const changed = (caller: ProhibitedCaller) => {
    setCallers((prev) => {
      const others = (prev ?? []).filter((c) => c.id !== caller.id);
      return caller.removed_at ? others : [caller, ...others];
    });
    refreshProhibited();
  };

  return (
    <div className="abusive-callers">
      <h1>Abusive Callers</h1>
      <p className="abusive-callers-intro">
        When one of these numbers calls the studio, the DJ pages warn you not to answer. Add a
        number when a caller is abusive, and a note each time they call again.
      </p>
      <ProhibitedCallerAddForm onAdd={prohibitedCallersAPI.add} onAdded={changed} />
      {error && <p className="error-message">{error}</p>}
      {callers === null && !error && <p className="loading">Loading…</p>}
      {callers?.length === 0 && <p>No numbers on the list.</p>}
      {callers && callers.length > 0 && (
        <ul className="prohibited-caller-list">
          {callers.map((caller) => (
            <ProhibitedCallerCard key={caller.id} caller={caller} client={prohibitedCallersAPI} onChange={changed} />
          ))}
        </ul>
      )}
    </div>
  );
};

export default AbusiveCallers;
