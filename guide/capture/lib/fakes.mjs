// Answers for the outside services the app asks during a recording, which
// the sandbox and CI can't reach (MusicBrainz, through the backend). Capture
// scripts install the ones they need before s.open().

/** MusicBrainz artist search results, by the name searched for. */
export async function fakeMusicBrainz(page, artists) {
  await page.route(/\/api\/shows\/musicbrainz\/search/, (route) => {
    const query = new URL(route.request().url()).searchParams.get('name') ?? '';
    const found = artists.filter((artist) => artist.name.toLowerCase().includes(query.toLowerCase()));
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(found) });
  });
}
