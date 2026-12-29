import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { renderAndSettle } from '../../test/render';
import { useScrollToSection } from './useScrollToSection';

function Page({ ready, showSection }: { ready: boolean; showSection: boolean }) {
  const ref = useScrollToSection(ready);
  if (!ready) return <p>Loading…</p>;
  return <div ref={ref}>{showSection && <section id="late">Late</section>}</div>;
}

const page = (ready: boolean, showSection: boolean) => (
  <MemoryRouter initialEntries={['/#late']}>
    <Page ready={ready} showSection={showSection} />
  </MemoryRouter>
);

describe('useScrollToSection', () => {
  const scrollIntoView = vi.fn();
  let resized: () => void;
  const disconnect = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    Element.prototype.scrollIntoView = scrollIntoView;
    vi.stubGlobal(
      'ResizeObserver',
      class {
        constructor(callback: () => void) {
          resized = callback;
        }
        observe() {}
        disconnect = disconnect;
      },
    );
  });

  afterEach(() => {
    delete (Element.prototype as Partial<Element>).scrollIntoView;
    vi.unstubAllGlobals();
  });

  it('waits for the page to be ready', async () => {
    const { rerender } = await renderAndSettle(page(false, true));
    expect(scrollIntoView).not.toHaveBeenCalled();
    rerender(page(true, true));
    expect(scrollIntoView).toHaveBeenCalledTimes(1);
  });

  it('scrolls to a section that appears after the rest of the page', async () => {
    const { rerender } = await renderAndSettle(page(true, false));
    expect(scrollIntoView).not.toHaveBeenCalled();
    rerender(page(true, true));
    act(() => resized());
    expect(scrollIntoView).toHaveBeenCalledTimes(1);
  });

  it('stops once the user scrolls', async () => {
    await renderAndSettle(page(true, true));
    expect(disconnect).not.toHaveBeenCalled();
    fireEvent.wheel(window);
    expect(disconnect).toHaveBeenCalled();
  });
});
