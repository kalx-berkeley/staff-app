import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import MetricTable from './MetricTable';

describe('MetricTable links', () => {
  it('links outside the analytics site with encoded values', () => {
    render(
      <MemoryRouter initialEntries={['/?preset=all_time']}>
        <MetricTable
          label="Similar names"
          columns={[
            {
              key: 'name',
              label: 'Name',
              format: 'text',
              link: '/pass-giveaway/promotions/admin?caller={name}#linked-callers',
              external: true,
            },
          ]}
          rows={[{ name: 'Jane & Jon Doe' }]}
        />
      </MemoryRouter>
    );
    expect(screen.getByRole('link', { name: 'Jane & Jon Doe' })).toHaveAttribute(
      'href',
      '/pass-giveaway/promotions/admin?caller=Jane%20%26%20Jon%20Doe#linked-callers'
    );
  });
});

describe('MetricTable expanding columns', () => {
  it("shows and hides a row's details when its value is clicked", () => {
    render(
      <MemoryRouter>
        <MetricTable
          label="Abusive callers"
          columns={[
            { key: 'number', label: 'Number', format: 'phone', link: null, expands: true },
          ]}
          rows={[
            {
              number: '4155555555',
              _details: {
                columns: [{ key: 'called_at', label: 'Called', format: 'datetime', link: null }],
                rows: [{ called_at: '2026-12-08T04:15:00+00:00' }],
              },
            },
            { number: '5105550000' },
          ]}
        />
      </MemoryRouter>
    );
    const number = screen.getByRole('button', { name: '(415) 555-5555' });
    expect(screen.queryByText(/8:15/)).not.toBeInTheDocument();
    fireEvent.click(number);
    expect(number).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText(/8:15/)).toBeInTheDocument();
    fireEvent.click(number);
    expect(screen.queryByText(/8:15/)).not.toBeInTheDocument();
    // Nothing to show for a number with no call times
    expect(screen.queryByRole('button', { name: '(510) 555-0000' })).not.toBeInTheDocument();
  });
});
