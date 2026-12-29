import { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { promotersAPI } from '../api';
import type { PromoterResponse } from '../types';
import { VenueRepList } from '../components';
import type { APIError } from '../../common/types';
import { usePageTitle } from '../../common/hooks/usePageTitle';
import { useListReturnState, useUrlParams } from '../listUrlState';

const VIEW_MODE_KEY = 'kalx_promoter_view_mode';

// ?q=another
const URL_DEFAULTS = { q: '' } as const;

const PromoterList = () => {
  usePageTitle('Promoters · Promotions');
  const [promoters, setPromoters] = useState<PromoterResponse[]>([]);
  const [params, setParams] = useUrlParams(URL_DEFAULTS);
  const filter = params.q;
  const setFilter = (q: string) => setParams({ q });
  const returnState = useListReturnState();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<'card' | 'compact'>(
    (localStorage.getItem(VIEW_MODE_KEY) as 'card' | 'compact') || 'card'
  );

  const loadPromoters = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await promotersAPI.list();
      setPromoters(data);
    } catch (err) {
      const apiError = err as APIError;
      setError(
        typeof apiError.detail === 'string' ? apiError.detail : 'Failed to load promoters'
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadPromoters();
  }, [loadPromoters]);

  const handleViewMode = (mode: 'card' | 'compact') => {
    setViewMode(mode);
    localStorage.setItem(VIEW_MODE_KEY, mode);
  };

  if (loading) {
    return <div className="loading">Loading promoters...</div>;
  }

  if (error) {
    return (
      <div className="error">
        <p>Error: {error}</p>
        <button onClick={loadPromoters} className="btn-primary">Retry</button>
      </div>
    );
  }

  const filtered = filter.trim()
    ? promoters.filter((p) => p.name.toLowerCase().includes(filter.toLowerCase()))
    : promoters;

  return (
    <div className="venue-list">
      <div className="venue-list-header">
        <h2>Promoters</h2>
        <Link to="/promotions/promoters/new" state={returnState} className="btn-primary">
          New Promoter
        </Link>
      </div>

      <div className="venue-filter">
        <input
          type="text"
          placeholder="Filter promoters by name..."
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          className="venue-filter-input"
        />
        {filter && (
          <button onClick={() => setFilter('')} className="btn-secondary btn-small">
            Clear
          </button>
        )}

        <div className="view-toggle">
          <button
            className={viewMode === 'card' ? 'active' : ''}
            onClick={() => handleViewMode('card')}
            title="Card view"
          >
            Cards
          </button>
          <button
            className={viewMode === 'compact' ? 'active' : ''}
            onClick={() => handleViewMode('compact')}
            title="Compact list view"
          >
            List
          </button>
        </div>
      </div>

      {filtered.length === 0 ? (
        <p className="empty-message">
          {filter ? 'No promoters match your filter.' : 'No promoters found. Create your first promoter!'}
        </p>
      ) : viewMode === 'compact' ? (
        <div className="venues-list">
          <table className="venues-list-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>KALX Promotions Reps</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((promoter) => (
                <tr key={promoter.id}>
                  <td>{promoter.name}</td>
                  <td>
                    <VenueRepList
                      reps={promoter.owner_emails.map((email) => ({ email, name: null, phone: null }))}
                    />
                  </td>
                  <td>
                    <Link
                      to={`/promotions/promoters/${promoter.id}/edit`}
                      state={returnState}
                      className="btn-primary btn-small"
                    >
                      Edit
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="venue-grid">
          {filtered.map((promoter) => (
            <div key={promoter.id} className="venue-card">
              <h3>{promoter.name}</h3>
              {promoter.owner_emails.length > 0 && (
                <p className="venue-address">
                  {promoter.owner_emails.length === 1
                    ? '1 KALX rep'
                    : `${promoter.owner_emails.length} KALX reps`}
                </p>
              )}
              <Link
                to={`/promotions/promoters/${promoter.id}/edit`}
                state={returnState}
                className="btn-primary"
              >
                Edit
              </Link>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

export default PromoterList;
