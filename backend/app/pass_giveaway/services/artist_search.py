"""
The show form's MusicBrainz artist search, for tagging bands and suggesting genres.

Goes through `ServerFetch`, so a slow or failing MusicBrainz holds up one
search for seconds, never everyone's for minutes. The browser only keeps about
six requests open at once, so searches that hang also stop the rest of the page
from loading or saving.
"""

import logging
import re

import httpx2 as httpx
from sqlalchemy.orm import Session

from app.pass_giveaway.services.musicbrainz_fetch import ServerFetch
from app.pass_giveaway.services.station_id_lookup import search_url

logger = logging.getLogger(__name__)

SEARCH_LIMIT = 10

_LUCENE_SPECIAL = re.compile(r'([+\-&|!(){}\[\]^"~*?:\\/])')


class MusicBrainzBusy(Exception):
    """MusicBrainz turned the search away or didn't answer."""


def search_artists(db: Session, name: str) -> list[dict]:
    """
    Search MusicBrainz for artists matching *name*, best match first.

    MusicBrainz often answers 503 because of limits it shares between everyone
    who uses it. This tries only once: the page retries, so it can say so.

    :param db: Database session, for the cache.
    :param name: What to search for, such as an event name or part of one.
    :returns: MusicBrainz's artist objects, at most `SEARCH_LIMIT`.
    :raises MusicBrainzBusy: When MusicBrainz fails or can't be reached.
    """
    # Lower case so that "and" and "or" in a name aren't search operators
    terms = _LUCENE_SPECIAL.sub(r"\\\1", name.strip()).lower()
    if not terms:
        return []
    try:
        data = ServerFetch(db)(search_url(f"artist:({terms})", SEARCH_LIMIT)) or {}
    except (httpx.HTTPError, ValueError) as error:
        # ValueError is an error page where the JSON should be
        logger.warning("MusicBrainz search failed for '%s': %s", name, error)
        raise MusicBrainzBusy from error
    return data.get("artists", [])
