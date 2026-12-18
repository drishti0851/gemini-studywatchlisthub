                                                                                                            from contextlib import asynccontextmanager
from datetime import date, datetime
import os
from pathlib import Path
import random
import sqlite3
from typing import Any, Literal, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from google import genai
from google.genai import types
from pydantic import BaseModel, Field, field_validator
import requests

try:
    from backend.database import get_db, init_db
except ImportError:
    from database import get_db, init_db

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH, override=True)

OPENLIBRARY_SEARCH_URL = "https://openlibrary.org/search.json"
TVMAZE_SEARCH_URL = "https://api.tvmaze.com/search/shows"
TMDB_SEARCH_URL = "https://api.themoviedb.org/3/search/movie"
TMDB_DISCOVER_URL = "https://api.themoviedb.org/3/discover/movie"
TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p/w500"
OPENLIBRARY_HEADERS = {
    "User-Agent": "StudyWatchlistHub/1.0 (https://localhost; personal-study-tracker)"
}

MediaType = Literal["movie", "show", "book"]
ItemStatus = Literal["planned", "in_progress", "completed"]
ExplainMode = Literal["explain_easy", "summarize"]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Study & Watchlist Hub API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _get_configured_key(env_name: str) -> Optional[str]:
    """Return an API key from environment if configured and non-placeholder."""
    value = os.getenv(env_name, "").strip()
    if not value or value.lower().startswith("your_"):
        return None
    return value


def _row_to_dict(row: Optional[sqlite3.Row]) -> Optional[dict[str, Any]]:
    return dict(row) if row is not None else None


def _get_item_or_404(conn: sqlite3.Connection, item_id: int) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Item {item_id} not found.")
    return dict(row)


def _get_note_or_404(conn: sqlite3.Connection, note_id: int) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Note {note_id} not found.")
    return dict(row)


def _fetch_revision_by_id(conn: sqlite3.Connection, revision_id: int) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT
            dr.id,
            dr.revision_date,
            dr.note_id,
            dr.quick_points,
            dr.created_at,
            n.title AS note_title,
            n.subject AS note_subject
        FROM daily_revisions dr
        JOIN notes n ON n.id = dr.note_id
        WHERE dr.id = ?
        """,
        (revision_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Revision {revision_id} not found.")
    return dict(row)


def _safe_http_get(
    url: str,
    params: Optional[dict[str, Any]] = None,
    headers: Optional[dict[str, str]] = None,
    service_name: str = "External API",
) -> Any:
    try:
        resp = requests.get(url, params=params, headers=headers, timeout=12)
        resp.raise_for_status()
        return resp.json()
    except requests.Timeout as exc:
        raise HTTPException(
            status_code=504,
            detail=f"{service_name} request timed out. Please try again.",
        ) from exc
    except requests.HTTPError as exc:
        status_code = exc.response.status_code if exc.response is not None else 502
        if status_code in (401, 403):
            raise HTTPException(
                status_code=502,
                detail=f"{service_name} rejected the configured API key (HTTP {status_code}).",
            ) from exc
        raise HTTPException(
            status_code=502,
            detail=f"{service_name} returned HTTP {status_code}.",
        ) from exc
    except requests.RequestException as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to reach {service_name}: {exc}",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"{service_name} returned invalid JSON.",
        ) from exc


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------


class ItemCreate(BaseModel):
    external_id: Optional[str] = None
    media_type: MediaType
    title: str = Field(..., min_length=1, max_length=300)
    subtitle: Optional[str] = None
    cover_url: Optional[str] = None
    status: ItemStatus = "planned"
    total_runtime_mins: Optional[int] = Field(default=None, ge=0)
    resume_position: Optional[str] = None
    resume_percent: int = Field(default=0, ge=0, le=100)
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    notes: Optional[str] = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Title cannot be blank.")
        return cleaned


class ItemUpdate(BaseModel):
    status: Optional[ItemStatus] = None
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    notes: Optional[str] = None
    total_runtime_mins: Optional[int] = Field(default=None, ge=0)
    title: Optional[str] = Field(default=None, min_length=1, max_length=300)
    subtitle: Optional[str] = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Title cannot be blank.")
        return cleaned


class ItemResumeUpdate(BaseModel):
    resume_position: Optional[str] = None
    resume_percent: int = Field(..., ge=0, le=100)


class NoteCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    subject: str = Field(default="General", max_length=120)
    content: str = Field(..., min_length=1)
    studied_today: bool = False

    @field_validator("title", "content")
    @classmethod
    def validate_non_blank(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("subject")
    @classmethod
    def validate_subject(cls, v: str) -> str:
        cleaned = v.strip()
        return cleaned or "General"


class NoteUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=300)
    subject: Optional[str] = Field(default=None, max_length=120)
    content: Optional[str] = Field(default=None, min_length=1)
    ai_summary: Optional[str] = None
    studied_today: Optional[bool] = None

    @field_validator("title", "content")
    @classmethod
    def validate_non_blank(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("subject")
    @classmethod
    def validate_subject(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or "General"


class ExplainRequest(BaseModel):
    text: str = Field(..., min_length=1)
    mode: ExplainMode

    @field_validator("text")
    @classmethod
    def validate_text(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Text to explain cannot be blank.")
        return cleaned


class RevisionCreate(BaseModel):
    note_id: int
    quick_points: str = Field(..., min_length=1)
    revision_date: Optional[str] = None

    @field_validator("quick_points")
    @classmethod
    def validate_quick_points(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Quick revision points cannot be blank.")
        return cleaned

    @field_validator("revision_date")
    @classmethod
    def validate_revision_date(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        cleaned = v.strip()
        try:
            datetime.strptime(cleaned, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError("revision_date must be in YYYY-MM-DD format.") from exc
        return cleaned


# ---------------------------------------------------------------------------
# Health Check
# ---------------------------------------------------------------------------


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "tmdb_configured": _get_configured_key("TMDB_API_KEY") is not None,
        "gemini_configured": _get_configured_key("GEMINI_API_KEY") is not None,
    }


# ---------------------------------------------------------------------------
# 1. Media Search & Suggestions
# ---------------------------------------------------------------------------


@app.get("/api/search")
def search_media(
    media_type: MediaType = Query(..., alias="type"),
    q: str = Query(..., min_length=1),
) -> dict[str, Any]:
    query = q.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Search query 'q' cannot be empty.")

    if media_type == "book":
        data = _safe_http_get(
            OPENLIBRARY_SEARCH_URL,
            params={"q": query, "limit": 12},
            headers=OPENLIBRARY_HEADERS,
            service_name="Open Library API",
        )
        results = []
        for idx, doc in enumerate(data.get("docs", [])[:12]):
            authors = ", ".join(doc.get("author_name", [])[:2])
            year = doc.get("first_publish_year")
            subtitle_parts = [p for p in [authors, str(year) if year else None] if p]
            cover_id = doc.get("cover_i")
            results.append(
                {
                    "external_id": doc.get("key") or f"ol-{idx}",
                    "media_type": "book",
                    "title": doc.get("title") or "Untitled Book",
                    "subtitle": " • ".join(subtitle_parts) if subtitle_parts else "Book",
                    "cover_url": (
                        f"https://covers.openlibrary.org/b/id/{cover_id}-M.jpg"
                        if cover_id
                        else None
                    ),
                }
            )
        return {"results": results, "source": "openlibrary", "message": None}

    if media_type == "show":
        data = _safe_http_get(
            TVMAZE_SEARCH_URL,
            params={"q": query},
            service_name="TVmaze API",
        )
        results = []
        for entry in data[:12]:
            show = entry.get("show") or {}
            premiered = (show.get("premiered") or "")[:4]
            genres = ", ".join((show.get("genres") or [])[:2])
            subtitle_parts = [p for p in [premiered or None, genres or None] if p]
            image_obj = show.get("image") or {}
            results.append(
                {
                    "external_id": str(show.get("id", "")),
                    "media_type": "show",
                    "title": show.get("name") or "Untitled Show",
                    "subtitle": " • ".join(subtitle_parts) if subtitle_parts else "TV Show",
                    "cover_url": image_obj.get("medium") or image_obj.get("original"),
                }
            )
        return {"results": results, "source": "tvmaze", "message": None}

    # media_type == "movie"
    tmdb_key = _get_configured_key("TMDB_API_KEY")
    if not tmdb_key:
        return {
            "results": [],
            "source": "tmdb",
            "message": (
                "TMDB_API_KEY is not configured in .env. Add a free TMDB API key to search "
                "movies, or use 'Add Custom Title Manually' below."
            ),
        }

    data = _safe_http_get(
        TMDB_SEARCH_URL,
        params={"api_key": tmdb_key, "query": query, "include_adult": "false"},
        service_name="TMDB API",
    )
    results = []
    for movie in data.get("results", [])[:12]:
        year = (movie.get("release_date") or "")[:4]
        vote = movie.get("vote_average")
        subtitle_parts = [
            p
            for p in [
                year or None,
                f"★ {vote:.1f}" if isinstance(vote, (int, float)) and vote > 0 else None,
            ]
            if p
        ]
        poster_path = movie.get("poster_path")
        results.append(
            {
                "external_id": str(movie.get("id", "")),
                "media_type": "movie",
                "title": movie.get("title") or "Untitled Movie",
                "subtitle": " • ".join(subtitle_parts) if subtitle_parts else "Movie",
                "cover_url": f"{TMDB_IMAGE_BASE}{poster_path}" if poster_path else None,
            }
        )
    return {"results": results, "source": "tmdb", "message": None}


@app.get("/api/recommendations")
def get_recommendations(genre_id: Optional[str] = Query(default=None)) -> dict[str, Any]:
    tmdb_key = _get_configured_key("TMDB_API_KEY")

    if not tmdb_key:
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM items WHERE status = 'planned' ORDER BY RANDOM() LIMIT 1"
            ).fetchone()
        if row is None:
            return {
                "results": [],
                "source": "local_planned",
                "message": (
                    "TMDB_API_KEY is not configured in .env, and your Planned shelf is currently "
                    "empty. Add titles to your Planned shelf or configure TMDB_API_KEY for movie "
                    "recommendations."
                ),
            }
        item = dict(row)
        return {
            "results": [
                {
                    "id": item["id"],
                    "external_id": item["external_id"],
                    "media_type": item["media_type"],
                    "title": item["title"],
                    "subtitle": item["subtitle"],
                    "cover_url": item["cover_url"],
                    "vote_average": item["rating"],
                    "overview": item["notes"] or "Picked randomly from your Planned shelf.",
                }
            ],
            "source": "local_planned",
            "message": (
                "TMDB_API_KEY is not configured in .env — showing a random pick from your own "
                "Planned shelf instead."
            ),
        }

    params: dict[str, Any] = {
        "api_key": tmdb_key,
        "sort_by": "vote_average.desc",
        "vote_count.gte": 500,
        "include_adult": "false",
        "language": "en-US",
        "page": random.randint(1, 3),
    }
    cleaned_genre = (genre_id or "").strip()
    if cleaned_genre and cleaned_genre.lower() not in ("any", "0"):
        params["with_genres"] = cleaned_genre

    data = _safe_http_get(
        TMDB_DISCOVER_URL,
        params=params,
        service_name="TMDB API",
    )
    movies = data.get("results", [])
    if not movies and params["page"] != 1:
        params["page"] = 1
        data = _safe_http_get(TMDB_DISCOVER_URL, params=params, service_name="TMDB API")
        movies = data.get("results", [])

    sample = random.sample(movies, min(6, len(movies))) if movies else []
    sample.sort(key=lambda m: m.get("vote_average") or 0, reverse=True)

    results = []
    for movie in sample:
        year = (movie.get("release_date") or "")[:4]
        vote = movie.get("vote_average")
        poster_path = movie.get("poster_path")
        results.append(
            {
                "external_id": str(movie.get("id", "")),
                "media_type": "movie",
                "title": movie.get("title") or "Untitled Movie",
                "subtitle": year or "Movie",
                "cover_url": f"{TMDB_IMAGE_BASE}{poster_path}" if poster_path else None,
                "vote_average": round(vote, 1) if isinstance(vote, (int, float)) else None,
                "overview": movie.get("overview") or "",
            }
        )

    return {"results": results, "source": "tmdb", "message": None}


# ---------------------------------------------------------------------------
# 2. Watchlist & Continue Watching
# ---------------------------------------------------------------------------


@app.get("/api/items")
def list_items(item_status: Optional[ItemStatus] = Query(default=None, alias="status")) -> list[dict[str, Any]]:
    with get_db() as conn:
        if item_status is not None:
            rows = conn.execute(
                """
                SELECT * FROM items
                WHERE status = ?
                ORDER BY COALESCE(last_watched_at, created_at) DESC, id DESC
                """,
                (item_status,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM items
                ORDER BY COALESCE(last_watched_at, created_at) DESC, id DESC
                """
            ).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/items", status_code=status.HTTP_201_CREATED)
def create_item(payload: ItemCreate) -> dict[str, Any]:
    last_watched = "CURRENT_TIMESTAMP" if payload.status == "in_progress" else None
    with get_db() as conn:
        if last_watched is not None:
            cursor = conn.execute(
                """
                INSERT INTO items (
                    external_id, media_type, title, subtitle, cover_url, status,
                    total_runtime_mins, resume_position, resume_percent, rating,
                    notes, last_watched_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                """,
                (
                    payload.external_id,
                    payload.media_type,
                    payload.title,
                    payload.subtitle,
                    payload.cover_url,
                    payload.status,
                    payload.total_runtime_mins,
                    payload.resume_position,
                    payload.resume_percent,
                    payload.rating,
                    payload.notes,
                ),
            )
        else:
            cursor = conn.execute(
                """
                INSERT INTO items (
                    external_id, media_type, title, subtitle, cover_url, status,
                    total_runtime_mins, resume_position, resume_percent, rating, notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.external_id,
                    payload.media_type,
                    payload.title,
                    payload.subtitle,
                    payload.cover_url,
                    payload.status,
                    payload.total_runtime_mins,
                    payload.resume_position,
                    payload.resume_percent,
                    payload.rating,
                    payload.notes,
                ),
            )
        return _get_item_or_404(conn, cursor.lastrowid)


@app.patch("/api/items/{item_id}")
def update_item(item_id: int, payload: ItemUpdate) -> dict[str, Any]:
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        with get_db() as conn:
            return _get_item_or_404(conn, item_id)

    with get_db() as conn:
        existing = _get_item_or_404(conn, item_id)
        set_clauses: list[str] = []
        values: list[Any] = []

        for field in ("status", "rating", "notes", "total_runtime_mins", "title", "subtitle"):
            if field in updates:
                set_clauses.append(f"{field} = ?")
                values.append(updates[field])

        if updates.get("status") == "in_progress" and existing["last_watched_at"] is None:
            set_clauses.append("last_watched_at = CURRENT_TIMESTAMP")

        if set_clauses:
            values.append(item_id)
            conn.execute(
                f"UPDATE items SET {', '.join(set_clauses)} WHERE id = ?",
                tuple(values),
            )
        return _get_item_or_404(conn, item_id)


@app.patch("/api/items/{item_id}/resume")
def update_item_resume(item_id: int, payload: ItemResumeUpdate) -> dict[str, Any]:
    new_status: ItemStatus = "completed" if payload.resume_percent == 100 else "in_progress"
    cleaned_position = payload.resume_position.strip() if payload.resume_position else None

    with get_db() as conn:
        _get_item_or_404(conn, item_id)
        conn.execute(
            """
            UPDATE items
            SET resume_position = ?,
                resume_percent = ?,
                status = ?,
                last_watched_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (cleaned_position, payload.resume_percent, new_status, item_id),
        )
        return _get_item_or_404(conn, item_id)


@app.delete("/api/items/{item_id}")
def delete_item(item_id: int) -> dict[str, Any]:
    with get_db() as conn:
        _get_item_or_404(conn, item_id)
        conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
    return {"deleted": True, "id": item_id}


# ---------------------------------------------------------------------------
# 3. Study Notes & AI Doubt Clearer
# ---------------------------------------------------------------------------


@app.get("/api/notes")
def list_notes(studied_today: Optional[bool] = Query(default=None)) -> list[dict[str, Any]]:
    today_str = date.today().isoformat()
    with get_db() as conn:
        if studied_today is True:
            rows = conn.execute(
                """
                SELECT * FROM notes
                WHERE studied_date = ?
                ORDER BY updated_at DESC, id DESC
                """,
                (today_str,),
            ).fetchall()
        elif studied_today is False:
            rows = conn.execute(
                """
                SELECT * FROM notes
                WHERE studied_date IS NULL OR studied_date != ?
                ORDER BY updated_at DESC, id DESC
                """,
                (today_str,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM notes ORDER BY updated_at DESC, id DESC"
            ).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/notes", status_code=status.HTTP_201_CREATED)
def create_note(payload: NoteCreate) -> dict[str, Any]:
    studied_date = date.today().isoformat() if payload.studied_today else None
    with get_db() as conn:
        cursor = conn.execute(
            """
            INSERT INTO notes (title, subject, content, studied_date)
            VALUES (?, ?, ?, ?)
            """,
            (payload.title, payload.subject, payload.content, studied_date),
        )
        return _get_note_or_404(conn, cursor.lastrowid)


@app.patch("/api/notes/{note_id}")
def update_note(note_id: int, payload: NoteUpdate) -> dict[str, Any]:
    updates = payload.model_dump(exclude_unset=True)
    with get_db() as conn:
        _get_note_or_404(conn, note_id)
        if not updates:
            return _get_note_or_404(conn, note_id)

        set_clauses: list[str] = []
        values: list[Any] = []

        for field in ("title", "subject", "content", "ai_summary"):
            if field in updates:
                set_clauses.append(f"{field} = ?")
                values.append(updates[field])

        if "studied_today" in updates and updates["studied_today"] is not None:
            set_clauses.append("studied_date = ?")
            values.append(date.today().isoformat() if updates["studied_today"] else None)

        if set_clauses:
            set_clauses.append("updated_at = CURRENT_TIMESTAMP")
            values.append(note_id)
            conn.execute(
                f"UPDATE notes SET {', '.join(set_clauses)} WHERE id = ?",
                tuple(values),
            )
        return _get_note_or_404(conn, note_id)


@app.delete("/api/notes/{note_id}")
def delete_note(note_id: int) -> dict[str, Any]:
    with get_db() as conn:
        _get_note_or_404(conn, note_id)
        conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
    return {"deleted": True, "id": note_id}


@app.post("/api/notes/explain")
def explain_note(payload: ExplainRequest) -> dict[str, Any]:
    gemini_key = _get_configured_key("GEMINI_API_KEY")
    if not gemini_key:
        raise HTTPException(
            status_code=503,
            detail=(
                "GEMINI_API_KEY is not configured in .env. Add your Google Gemini API key to "
                "enable AI explanations and summaries."
            ),
        )

    if payload.mode == "explain_easy":
        prompt = (
            "You are a friendly, clear tutor. Explain the following study note in simple "
            "everyday language without jargon (or define any necessary term simply), and include "
            "one quick, concrete real-world example at the end.\n\n"
            f"Study Note:\n{payload.text}"
        )
    else:
        prompt = (
            "Summarize the following study note into 3 to 5 short, crisp active-recall revision "
            "bullet points. Focus on the core concepts and key takeaways.\n\n"
            f"Study Note:\n{payload.text}"
        )

    preferred_model = os.getenv("GEMINI_MODEL", "").strip()
    candidate_models = list(
        dict.fromkeys(
            [m for m in [preferred_model, "gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.6-flash", "gemini-3.1-flash-lite"] if m]
        )
    )

    client = genai.Client(
        api_key=gemini_key,
        http_options=types.HttpOptions(
            timeout=15000,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )
    result_text = ""
    last_exc: Optional[Exception] = None
    for model_name in candidate_models:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
            )
            result_text = (response.text or "").strip()
            if result_text:
                break
        except Exception as exc:
            last_exc = exc
            err_msg = str(exc).lower()
            if any(
                token in err_msg
                for token in (
                    "404",
                    "503",
                    "unavailable",
                    "not_found",
                    "429",
                    "resource_exhausted",
                    "timeout",
                    "timed out",
                )
            ):
                continue
            raise HTTPException(
                status_code=502,
                detail=f"Gemini AI request failed: {exc}",
            ) from exc
    else:
        if last_exc is not None:
            raise HTTPException(
                status_code=502,
                detail=f"Gemini AI request failed: {last_exc}",
            ) from last_exc

    if not result_text:
        raise HTTPException(
            status_code=502,
            detail="Gemini AI returned an empty response. Please try again.",
        )

    return {"result": result_text, "mode": payload.mode}


# ---------------------------------------------------------------------------
# 4. End-of-Day Quick Revisions
# ---------------------------------------------------------------------------


@app.post("/api/revisions", status_code=status.HTTP_201_CREATED)
def create_revision(payload: RevisionCreate) -> dict[str, Any]:
    revision_date = payload.revision_date or date.today().isoformat()
    with get_db() as conn:
        _get_note_or_404(conn, payload.note_id)
        cursor = conn.execute(
            """
            INSERT INTO daily_revisions (revision_date, note_id, quick_points)
            VALUES (?, ?, ?)
            """,
            (revision_date, payload.note_id, payload.quick_points),
        )
        return _fetch_revision_by_id(conn, cursor.lastrowid)


@app.get("/api/revisions")
def list_revisions(revision_date: Optional[str] = Query(default=None)) -> list[dict[str, Any]]:
    with get_db() as conn:
        if revision_date is not None and revision_date.strip():
            rows = conn.execute(
                """
                SELECT
                    dr.id,
                    dr.revision_date,
                    dr.note_id,
                    dr.quick_points,
                    dr.created_at,
                    n.title AS note_title,
                    n.subject AS note_subject
                FROM daily_revisions dr
                JOIN notes n ON n.id = dr.note_id
                WHERE dr.revision_date = ?
                ORDER BY dr.revision_date DESC, dr.created_at DESC, dr.id DESC
                """,
                (revision_date.strip(),),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT
                    dr.id,
                    dr.revision_date,
                    dr.note_id,
                    dr.quick_points,
                    dr.created_at,
                    n.title AS note_title,
                    n.subject AS note_subject
                FROM daily_revisions dr
                JOIN notes n ON n.id = dr.note_id
                ORDER BY dr.revision_date DESC, dr.created_at DESC, dr.id DESC
                """
            ).fetchall()
    return [dict(row) for row in rows]
