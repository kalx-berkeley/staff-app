import { describe, expect, it } from 'vitest';
import { fireEvent, screen } from '@testing-library/react';
import { renderAndSettle } from '../../../test/render';
import StaffCallerToasts from './StaffCallerToasts';
import { pageCall, withCallerId } from './testAgent';

const alex = [{ name: 'Alex Kim', dj_names: ['DJ Alexa', 'Lexi'] }];

describe('StaffCallerToasts', () => {
  it('names a ringing staff caller and their line', async () => {
    await renderAndSettle(
      withCallerId(<StaffCallerToasts />, {
        calls: [pageCall({ id: 'a', line: 2 }, alex), pageCall({ id: 'b' }, [])],
      }),
    );
    expect(screen.getByRole('status')).toHaveTextContent('👤 Line 2: Alex Kim (DJ Alexa, Lexi), KALX staff');
    expect(screen.getAllByRole('button', { name: 'Dismiss' })).toHaveLength(1);
    expect(screen.queryByRole('button', { name: /as abusive/ })).not.toBeInTheDocument();
  });

  it('goes away when the call stops ringing', async () => {
    const { container } = await renderAndSettle(
      withCallerId(<StaffCallerToasts />, {
        calls: [pageCall({ id: 'a', ended_at: new Date().toISOString() }, alex)],
      }),
    );
    expect(container).toBeEmptyDOMElement();
  });

  it('can be dismissed', async () => {
    await renderAndSettle(withCallerId(<StaffCallerToasts />, { calls: [pageCall({ id: 'a' }, alex)] }));
    fireEvent.click(screen.getByRole('button', { name: 'Dismiss' }));
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });
});
