export { formatRecordingLength as formatLength } from '../../utils';

/** A MusicBrainz artist's page. */
export const musicBrainzUrl = (id: string) => `https://musicbrainz.org/artist/${id}`;

/** One name per line, blank lines dropped. */
export const namesFromLines = (text: string) =>
  text
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean);
