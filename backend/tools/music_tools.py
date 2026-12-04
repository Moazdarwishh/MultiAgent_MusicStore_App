"""Music catalog tools. The agent calls these by name; the docstrings tell it
what each one does, so keep them descriptive."""
from __future__ import annotations

from langchain_core.tools import tool

from database.db import run_query
from utils.config import GENRE_SAMPLE_SIZE, MUSIC_MAX_ROWS, SONG_SEARCH_LIMIT

@tool
def get_albums_by_artist(artist: str) -> str:
    """Look up albums by an artist. Accepts partial/approximate names."""
    rows = run_query(
        """
        SELECT al.Title AS album, ar.Name AS artist
        FROM Album AS al
        JOIN Artist AS ar ON al.ArtistId = ar.ArtistId
        WHERE ar.Name LIKE ?
        ORDER BY ar.Name, al.Title
        """,
        (f"%{artist.strip()}%",),
    )
    if not rows:
        return (
            f"No albums found for an artist matching '{artist}'. "
            "The artist may not be in our catalog, or try a different spelling."
        )
    lines = [f"- \"{r['album']}\" by {r['artist']}" for r in rows[:MUSIC_MAX_ROWS]]
    header = f"Found {len(rows)} album(s) for '{artist}':"
    return header + "\n" + "\n".join(lines)

@tool
def get_tracks_by_artist(artist: str) -> str:
    """List individual tracks/songs by an artist. Accepts partial names."""
    rows = run_query(
        """
        SELECT t.Name AS track, al.Title AS album, ar.Name AS artist
        FROM Track AS t
        JOIN Album AS al ON t.AlbumId = al.AlbumId
        JOIN Artist AS ar ON al.ArtistId = ar.ArtistId
        WHERE ar.Name LIKE ?
        ORDER BY ar.Name, al.Title, t.Name
        """,
        (f"%{artist.strip()}%",),
    )
    if not rows:
        return (
            f"No tracks found for an artist matching '{artist}'. "
            "Try a different spelling or ask about another artist."
        )
    lines = [f"- \"{r['track']}\" (album: {r['album']})" for r in rows[:MUSIC_MAX_ROWS]]
    header = f"Found {len(rows)} track(s) by '{rows[0]['artist']}':"
    return header + "\n" + "\n".join(lines)

@tool
def get_songs_by_genre(genre: str) -> str:
    """Recommend songs from a genre (e.g. Rock, Jazz, Metal, Pop). Partial names ok."""
    rows = run_query(
        """
        SELECT t.Name AS track, ar.Name AS artist, g.Name AS genre
        FROM Track AS t
        JOIN Genre AS g ON t.GenreId = g.GenreId
        LEFT JOIN Album AS al ON t.AlbumId = al.AlbumId
        LEFT JOIN Artist AS ar ON al.ArtistId = ar.ArtistId
        WHERE g.Name LIKE ?
        ORDER BY RANDOM()
        LIMIT ?
        """,
        (f"%{genre.strip()}%", GENRE_SAMPLE_SIZE),
    )
    if not rows:
        return (
            f"No songs found for a genre matching '{genre}'. "
            "Available genres include Rock, Jazz, Metal, Pop, Blues, and more."
        )
    g_name = rows[0]["genre"]
    lines = [
        f"- \"{r['track']}\"" + (f" by {r['artist']}" if r["artist"] else "")
        for r in rows
    ]
    return f"Here are some {g_name} songs you might enjoy:\n" + "\n".join(lines)

@tool
def check_for_songs(song_title: str) -> str:
    """Check whether a specific song exists in the catalog by title."""
    rows = run_query(
        """
        SELECT t.Name AS track, ar.Name AS artist, al.Title AS album
        FROM Track AS t
        LEFT JOIN Album AS al ON t.AlbumId = al.AlbumId
        LEFT JOIN Artist AS ar ON al.ArtistId = ar.ArtistId
        WHERE t.Name LIKE ?
        ORDER BY t.Name
        LIMIT ?
        """,
        (f"%{song_title.strip()}%", SONG_SEARCH_LIMIT),
    )
    if not rows:
        return f"Sorry, we don't have any song matching '{song_title}' in the catalog."
    lines = [
        f"- \"{r['track']}\""
        + (f" by {r['artist']}" if r["artist"] else "")
        + (f" (album: {r['album']})" if r["album"] else "")
        for r in rows
    ]
    return f"Yes! Found {len(rows)} match(es) for '{song_title}':\n" + "\n".join(lines)

MUSIC_TOOLS = [
    get_albums_by_artist,
    get_tracks_by_artist,
    get_songs_by_genre,
    check_for_songs,
]
