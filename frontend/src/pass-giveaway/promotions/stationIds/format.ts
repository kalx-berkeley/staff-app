/** A recording's length as DAD shows it, minus the hours: "0:04.7". */
export function formatLength(seconds: number): string {
  const minutes = Math.floor(seconds / 60);
  const rest = (seconds - minutes * 60).toFixed(1).padStart(4, '0');
  return `${minutes}:${rest}`;
}

/** A MusicBrainz artist's page. */
export const musicBrainzUrl = (id: string) => `https://musicbrainz.org/artist/${id}`;

/** One name per line, blank lines dropped. */
export const namesFromLines = (text: string) =>
  text
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean);
