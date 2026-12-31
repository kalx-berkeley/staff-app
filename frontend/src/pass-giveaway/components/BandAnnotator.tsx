import { useState, useRef, useEffect, useLayoutEffect, useCallback } from 'react';
import { showsAPI } from '../api';
import { MAX_ATTEMPTS, MusicBrainzBusyError, retryWhileBusy } from '../musicBrainzRetry';
import type { ShowBand, MusicBrainzArtist } from '../types';

interface SelectionState {
  start: number;
  end: number;
  text: string;
  anchorRect: DOMRect;
}

interface BandAnnotatorProps {
  id?: string;
  eventName: string;
  bands: ShowBand[];
  onEventNameChange: (name: string) => void;
  onChange: (bands: ShowBand[]) => void;
  onBandAdded?: (artist: MusicBrainzArtist) => void;
  onBlur?: () => void;
  hasError?: boolean;
  disabled?: boolean;
  placeholder?: string;
}

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

function buildHTML(text: string, bands: ShowBand[]): string {
  const sorted = [...bands].sort((a, b) => a.start_pos - b.start_pos);
  let html = '';
  let cursor = 0;
  for (const band of sorted) {
    if (band.start_pos > cursor) {
      html += escapeHtml(text.slice(cursor, band.start_pos));
    }
    const bandText = escapeHtml(text.slice(band.start_pos, band.end_pos));
    html += `<span class="band-highlight" data-mbid="${band.musicbrainz_id}" data-start="${band.start_pos}" data-end="${band.end_pos}" title="${escapeHtml(band.band_name)}">${bandText}</span>`;
    cursor = band.end_pos;
  }
  if (cursor < text.length) {
    html += escapeHtml(text.slice(cursor));
  }
  return html;
}

function getCursorOffset(container: HTMLElement): number {
  const sel = window.getSelection();
  if (!sel || sel.rangeCount === 0) return 0;
  const range = sel.getRangeAt(0);
  let offset = 0;
  const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT);
  let node: Node | null = walker.nextNode();
  while (node) {
    if (node === range.startContainer) {
      offset += range.startOffset;
      break;
    }
    offset += (node as Text).length;
    node = walker.nextNode();
  }
  return offset;
}

function restoreCursorOffset(container: HTMLElement, targetOffset: number): void {
  const sel = window.getSelection();
  if (!sel) return;
  let remaining = targetOffset;
  const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT);
  let node: Node | null = walker.nextNode();
  while (node) {
    const len = (node as Text).length;
    if (remaining <= len) {
      const range = document.createRange();
      range.setStart(node, remaining);
      range.collapse(true);
      sel.removeAllRanges();
      sel.addRange(range);
      return;
    }
    remaining -= len;
    node = walker.nextNode();
  }
  // fallback: move to end
  const range = document.createRange();
  range.selectNodeContents(container);
  range.collapse(false);
  sel.removeAllRanges();
  sel.addRange(range);
}

function getSelectionOffsets(
  container: HTMLElement,
  selection: Selection
): { start: number; end: number } | null {
  const range = selection.getRangeAt(0);
  if (range.collapsed) return null;

  const getOffset = (node: Node, nodeOffset: number): number => {
    let total = 0;
    const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT);
    let current: Node | null = walker.nextNode();
    while (current) {
      if (current === node) return total + nodeOffset;
      total += (current as Text).length;
      current = walker.nextNode();
    }
    return total + nodeOffset;
  };

  const start = getOffset(range.startContainer, range.startOffset);
  const end = getOffset(range.endContainer, range.endOffset);
  return start < end ? { start, end } : { start: end, end: start };
}

export default function BandAnnotator({
  id,
  eventName,
  bands,
  onEventNameChange,
  onChange,
  onBandAdded,
  onBlur,
  hasError,
  disabled,
}: BandAnnotatorProps) {
  const [selection, setSelection] = useState<SelectionState | null>(null);
  const [searching, setSearching] = useState(false);
  // Which attempt a search is on, once MusicBrainz has turned one away
  const [retryAttempt, setRetryAttempt] = useState<number | null>(null);
  // MusicBrainz was still busy after the last attempt
  const [searchFailed, setSearchFailed] = useState(false);
  const searchAbortRef = useRef<AbortController | null>(null);
  const [results, setResults] = useState<MusicBrainzArtist[]>([]);
  const [pasteUrl, setPasteUrl] = useState('');
  const [pasteError, setPasteError] = useState('');
  const [showNoMbInput, setShowNoMbInput] = useState(false);
  const [noMbName, setNoMbName] = useState('');
  // A selection made without a mouse (a touch long-press, or Shift+arrow
  // keys). Phones and tablets don't fire mouseup when you finish adjusting a
  // selection, so instead of opening the search straight away we offer a
  // "Tag" button for it.
  const [pendingSelection, setPendingSelection] = useState<SelectionState | null>(null);
  const editableRef = useRef<HTMLDivElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const tagButtonRef = useRef<HTMLButtonElement>(null);
  const isComposingRef = useRef(false);
  const mouseDownRef = useRef(false);

  // Sync innerHTML when eventName or bands change from outside
  useEffect(() => {
    const el = editableRef.current;
    if (!el) return;
    const expected = buildHTML(eventName, bands);
    if (el.innerHTML !== expected) {
      const offset = getCursorOffset(el);
      el.innerHTML = expected;
      if (document.activeElement === el) {
        restoreCursorOffset(el, offset);
      }
    }
  }, [eventName, bands]);

  // Close panel on outside click
  useEffect(() => {
    const handleClick = (e: MouseEvent) => {
      const target = e.target as Node;
      if (
        tagButtonRef.current?.contains(target) ||
        editableRef.current?.contains(target)
      ) {
        return;
      }
      setPendingSelection(null);
      if (panelRef.current && !panelRef.current.contains(target)) {
        setSelection(null);
        setResults([]);
        setPasteUrl('');
        setPasteError('');
        setShowNoMbInput(false);
        setNoMbName('');
      }
    };
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, []);

  const handleInput = useCallback(() => {
    const el = editableRef.current;
    if (!el || isComposingRef.current) return;
    const newText = (el.innerText ?? el.textContent ?? '').replace(/\n/g, '');
    // Revalidate band positions — drop any that no longer fit
    const validBands = bands.filter(
      (b) =>
        b.end_pos <= newText.length &&
        newText.slice(b.start_pos, b.end_pos) === eventName.slice(b.start_pos, b.end_pos)
    );
    onEventNameChange(newText);
    if (validBands.length !== bands.length) {
      onChange(validBands);
    }
  }, [bands, eventName, onEventNameChange, onChange]);

  const handleKeyDown = useCallback((e: React.KeyboardEvent<HTMLDivElement>) => {
    if (e.key === 'Enter') {
      e.preventDefault();
    }
  }, []);

  const handlePaste = useCallback((e: React.ClipboardEvent<HTMLDivElement>) => {
    e.preventDefault();
    const text = e.clipboardData.getData('text/plain').replace(/\n/g, ' ');
    document.execCommand('insertText', false, text);
  }, []);

  /** The current selection in the event name, if it can be tagged as a band. */
  const readSelection = useCallback((): SelectionState | null => {
    const sel = window.getSelection();
    if (!sel || sel.rangeCount === 0 || sel.isCollapsed || !editableRef.current) return null;
    if (!editableRef.current.contains(sel.anchorNode)) return null;

    const offsets = getSelectionOffsets(editableRef.current, sel);
    if (!offsets) return null;

    const selectedText = eventName.slice(offsets.start, offsets.end).trim();
    if (!selectedText) return null;

    const overlaps = bands.some(
      (b) => offsets.start < b.end_pos && offsets.end > b.start_pos
    );
    if (overlaps) return null;

    const anchorRect = sel.getRangeAt(0).getBoundingClientRect();
    return { start: offsets.start, end: offsets.end, text: selectedText, anchorRect };
  }, [eventName, bands]);

  // Watch for selections made without a mouse. A selection that moves out of
  // the event name (for example when tapping the "Tag" button moves focus)
  // keeps the pending one, so the tap still has something to tag.
  useEffect(() => {
    if (disabled) return;
    const handleSelectionChange = () => {
      if (mouseDownRef.current) return;
      const sel = window.getSelection();
      if (!sel || sel.rangeCount === 0) {
        setPendingSelection(null);
        return;
      }
      if (!editableRef.current?.contains(sel.anchorNode)) return;
      setPendingSelection(readSelection());
    };
    // A mouse drag can end outside the event name, where its onMouseUp
    // doesn't fire.
    const handleMouseUp = () => {
      mouseDownRef.current = false;
    };
    document.addEventListener('selectionchange', handleSelectionChange);
    document.addEventListener('mouseup', handleMouseUp);
    return () => {
      document.removeEventListener('selectionchange', handleSelectionChange);
      document.removeEventListener('mouseup', handleMouseUp);
    };
  }, [disabled, readSelection]);

  // Stop searching once the panel closes or the form goes away
  useEffect(() => {
    if (!selection) searchAbortRef.current?.abort();
  }, [selection]);
  useEffect(() => () => searchAbortRef.current?.abort(), []);

  const runSearch = useCallback(async (text: string) => {
    searchAbortRef.current?.abort();
    const controller = new AbortController();
    searchAbortRef.current = controller;
    const { signal } = controller;

    setResults([]);
    setSearchFailed(false);
    setRetryAttempt(null);
    setSearching(true);
    try {
      const artists = await retryWhileBusy(
        () => showsAPI.searchMusicBrainz(text, signal),
        signal,
        setRetryAttempt
      );
      if (!signal.aborted) setResults(artists);
    } catch (error) {
      if (!signal.aborted) setSearchFailed(error instanceof MusicBrainzBusyError);
    }
    // A newer search has its own progress to show
    if (!signal.aborted) setSearching(false);
  }, []);

  const openSearch = useCallback((selected: SelectionState) => {
    setPendingSelection(null);
    setSelection(selected);
    setPasteUrl('');
    setPasteError('');
    setShowNoMbInput(false);
    setNoMbName('');
    void runSearch(selected.text);
  }, [runSearch]);

  const handleMouseDown = useCallback(() => {
    mouseDownRef.current = true;
  }, []);

  const handleMouseUp = useCallback(() => {
    mouseDownRef.current = false;
    if (disabled) return;
    const selected = readSelection();
    if (selected) {
      openSearch(selected);
    }
  }, [disabled, readSelection, openSearch]);

  const addBand = (artist: MusicBrainzArtist) => {
    if (!selection) return;
    const newBand: ShowBand = {
      id: -(Date.now()),
      show_id: 0,
      musicbrainz_id: artist.id,
      band_name: artist.name,
      start_pos: selection.start,
      end_pos: selection.end,
      artist_type: artist.type ?? null,
      artist_country: artist.country ?? null,
      artist_disambiguation: artist.disambiguation ?? null,
      artist_tags: artist.tags ?? null,
    };
    onChange([...bands, newBand]);
    onBandAdded?.(artist);
    setSelection(null);
    setResults([]);
    setPasteUrl('');
    setPasteError('');
    setShowNoMbInput(false);
    setNoMbName('');
    window.getSelection()?.removeAllRanges();
  };

  const addManualBand = () => {
    if (!selection) return;
    const trimmedName = noMbName.trim();
    if (!trimmedName) return;
    const newBand: ShowBand = {
      id: -(Date.now()),
      show_id: 0,
      musicbrainz_id: null,
      band_name: trimmedName,
      start_pos: selection.start,
      end_pos: selection.end,
      artist_type: null,
      artist_country: null,
      artist_disambiguation: null,
      artist_tags: null,
    };
    onChange([...bands, newBand]);
    setSelection(null);
    setResults([]);
    setPasteUrl('');
    setPasteError('');
    setShowNoMbInput(false);
    setNoMbName('');
    window.getSelection()?.removeAllRanges();
  };

  const removeBand = (band: ShowBand) => {
    onChange(bands.filter((b) => b !== band));
  };

  const handlePasteUrl = async () => {
    setPasteError('');
    const mbidMatch = pasteUrl.match(
      /musicbrainz\.org\/artist\/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/i
    );
    if (!mbidMatch) {
      setPasteError('Could not find a MusicBrainz artist ID in that URL.');
      return;
    }
    const mbid = mbidMatch[1];
    const listed = results.find((a) => a.id === mbid);
    if (listed) {
      addBand(listed);
      return;
    }
    // The link is all we need, so look up the details once without retrying
    searchAbortRef.current?.abort();
    setSearchFailed(false);
    setRetryAttempt(null);
    setSearching(true);
    try {
      const artists = await showsAPI.searchMusicBrainz(selection?.text ?? '');
      const match = artists.find((a) => a.id === mbid);
      if (match) {
        addBand(match);
      } else {
        addBand({ id: mbid, name: selection?.text ?? mbid });
      }
    } catch {
      addBand({ id: mbid, name: selection?.text ?? mbid });
    } finally {
      setSearching(false);
    }
  };

  useLayoutEffect(() => {
    const el = panelRef.current;
    if (!el || !selection) return;
    const position = () => {
      const h = el.offsetHeight;
      const { anchorRect } = selection;
      const left = Math.max(8, Math.min(anchorRect.left, window.innerWidth - 420));
      const top =
        window.innerHeight - anchorRect.bottom - 8 >= h
          ? anchorRect.bottom + 8
          : Math.max(8, anchorRect.top - h - 8);
      el.style.top = `${top}px`;
      el.style.left = `${left}px`;
      el.style.visibility = 'visible';
    };
    position();
    const ro = new ResizeObserver(position);
    ro.observe(el);
    return () => ro.disconnect();
  }, [selection]);

  return (
    <div className="band-annotator">
      <div
        ref={editableRef}
        id={id}
        role="textbox"
        aria-multiline="false"
        aria-label="Event name — select text to tag a band"
        contentEditable={!disabled}
        suppressContentEditableWarning
        className={`band-annotator-text band-annotator-editable${hasError ? ' input-error' : ''}${disabled ? ' band-annotator-text--disabled' : ''}`}
        onInput={handleInput}
        onKeyDown={handleKeyDown}
        onPaste={handlePaste}
        onMouseDown={handleMouseDown}
        onMouseUp={handleMouseUp}
        onBlur={onBlur}
        onCompositionStart={() => { isComposingRef.current = true; }}
        onCompositionEnd={() => { isComposingRef.current = false; handleInput(); }}
      />

      {pendingSelection && !selection && !disabled && (
        <button
          ref={tagButtonRef}
          type="button"
          className="btn-secondary btn-small band-annotator-tag-button"
          // Keep the selection from collapsing before the click lands.
          onMouseDown={(e) => e.preventDefault()}
          onClick={() => openSearch(pendingSelection)}
        >
          Tag &ldquo;{pendingSelection.text}&rdquo; as an artist
        </button>
      )}

      {/* Floating search results panel */}
      {selection && (
        <div
          ref={panelRef}
          className="band-search-panel"
          style={{ position: 'fixed', zIndex: 2000, visibility: 'hidden' }}
        >
          <div className="band-search-panel__header">
            <span className="band-search-panel__query">"{selection.text}"</span>
            <button
              className="btn-close"
              onClick={() => { setSelection(null); setResults([]); }}
              aria-label="Close"
            >
              ×
            </button>
          </div>

          {searching && (
            <div className="band-search-panel__loading" role="status">
              {retryAttempt === null
                ? 'Searching MusicBrainz'
                : `MusicBrainz is busy. Trying again (attempt ${retryAttempt} of ${MAX_ATTEMPTS})`}
              <span className="loading-dots" aria-hidden="true">
                <span></span>
                <span></span>
                <span></span>
              </span>
            </div>
          )}

          {!searching && searchFailed && (
            <div className="band-search-panel__busy" role="status">
              <p>
                MusicBrainz is too busy to answer right now, so we can&rsquo;t tell if it has
                this artist.
              </p>
              <button
                type="button"
                className="btn-secondary btn-small"
                onClick={() => void runSearch(selection.text)}
              >
                Try again
              </button>
            </div>
          )}

          {!searching && !searchFailed && results.length === 0 && (
            <div className="band-search-panel__empty">No matches found.</div>
          )}

          {results.map((artist) => (
            <div key={artist.id} className="band-search-result">
              <div className="band-search-result__info">
                <strong className="band-search-result__name">{artist.name}</strong>
                {(artist.type || artist.country) && (
                  <span className="band-search-result__meta">
                    {[artist.type, artist.country].filter(Boolean).join(' · ')}
                  </span>
                )}
                {artist.disambiguation && (
                  <span className="band-search-result__disambiguation">
                    ({artist.disambiguation})
                  </span>
                )}
                {artist.tags && artist.tags.length > 0 && (
                  <div className="band-search-result__tags">
                    {artist.tags.slice(0, 5).map((tag) => (
                      <span key={tag} className="genre-tag">{tag}</span>
                    ))}
                  </div>
                )}
              </div>
              <div className="band-search-result__actions">
                <button
                  className="btn-primary btn-small"
                  onClick={() => addBand(artist)}
                >
                  Select
                </button>
                <a
                  href={`https://musicbrainz.org/artist/${artist.id}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn-secondary btn-small"
                >
                  Open ↗
                </a>
              </div>
            </div>
          ))}

          <div className="band-search-panel__paste">
            <label className="band-search-panel__paste-label">
              Paste a MusicBrainz artist URL:
            </label>
            <div className="band-search-panel__paste-row">
              <input
                type="text"
                value={pasteUrl}
                onChange={(e) => { setPasteUrl(e.target.value); setPasteError(''); }}
                placeholder="https://musicbrainz.org/artist/…"
                className="band-search-panel__paste-input"
                onKeyDown={(e) => { if (e.key === 'Enter') handlePasteUrl(); }}
              />
              <button
                className="btn-secondary btn-small"
                onClick={handlePasteUrl}
                disabled={!pasteUrl.trim()}
              >
                Use
              </button>
            </div>
            {pasteError && <div className="field-error">{pasteError}</div>}
            <a
              href={`https://musicbrainz.org/search?query=${encodeURIComponent(selection.text)}&type=artist`}
              target="_blank"
              rel="noopener noreferrer"
              className="band-search-panel__mb-link"
            >
              Search "{selection.text}" on MusicBrainz ↗
            </a>
          </div>

          <div className="band-search-panel__no-match">
            {!showNoMbInput ? (
              <button
                type="button"
                className="band-search-panel__no-match-toggle"
                onClick={() => { setShowNoMbInput(true); setNoMbName(selection.text); }}
              >
                Can't find this artist on MusicBrainz? Tag it without a MusicBrainz match
              </button>
            ) : (
              <>
                <label className="band-search-panel__no-match-label" htmlFor="no-mb-name">
                  Artist name:
                </label>
                <div className="band-search-panel__no-match-row">
                  <input
                    id="no-mb-name"
                    type="text"
                    value={noMbName}
                    onChange={(e) => setNoMbName(e.target.value)}
                    className="band-search-panel__no-match-input"
                    onKeyDown={(e) => { if (e.key === 'Enter') addManualBand(); }}
                  />
                  <button
                    type="button"
                    className="btn-primary btn-small"
                    onClick={addManualBand}
                    disabled={!noMbName.trim()}
                  >
                    Tag artist
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* Tagged bands list */}
      {bands.length > 0 && (
        <div className="band-annotator-list">
          <span className="band-annotator-list__label">Tagged artists:</span>
          {bands.map((band) => (
            <span key={`${band.musicbrainz_id ?? 'no-mb'}-${band.start_pos}`} className="band-chip">
              {band.musicbrainz_id ? (
                <a
                  href={`https://musicbrainz.org/artist/${band.musicbrainz_id}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="band-chip__name"
                >
                  {band.band_name}
                </a>
              ) : (
                <span className="band-chip__name" title="No MusicBrainz match">
                  {band.band_name}
                </span>
              )}
              {!disabled && (
                <button
                  type="button"
                  className="band-chip__remove"
                  onClick={() => removeBand(band)}
                  aria-label={`Remove ${band.band_name}`}
                >
                  ×
                </button>
              )}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
