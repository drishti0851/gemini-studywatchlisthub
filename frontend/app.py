from collections import defaultdict
from datetime import date
import html
import os
from typing import Any, Optional

import requests
import streamlit as st

BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")

MEDIA_BADGES = {
    "movie": "🎬 Movie",
    "show": "📺 TV Show",
    "book": "📖 Book",
}

MEDIA_SHORT = {
    "movie": "Movie",
    "show": "TV Show",
    "book": "Book",
}

STATUS_LABELS = {
    "planned": "📌 Planned",
    "in_progress": "▶️ In Progress",
    "completed": "✅ Completed",
}

GENRE_OPTIONS = {
    "Any": "",
    "Sci-Fi": "878",
    "Thriller": "53",
    "Comedy": "35",
    "Drama": "18",
    "Action": "28",
}

st.set_page_config(
    page_title="Study & Watchlist Hub",
    page_icon="🩷",
    layout="wide",
    initial_sidebar_state="expanded",
)


PINK_LOGO_SVG = """
<svg width="42" height="42" viewBox="0 0 42 42" fill="none" xmlns="http://www.w3.org/2000/svg" aria-label="Study & Watchlist Hub Logo">
  <defs>
    <linearGradient id="hubPinkGrad" x1="0" y1="0" x2="42" y2="42" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#ec4899"/>
      <stop offset="100%" stop-color="#db2777"/>
    </linearGradient>
  </defs>
  <rect width="42" height="42" rx="12" fill="url(#hubPinkGrad)"/>
  <path d="M11 14.5C11 13.3954 11.8954 12.5 13 12.5H19.5C20.3284 12.5 21 13.1716 21 14V29.5C21 28.6716 20.3284 28 19.5 28H13C11.8954 28 11 27.1046 11 26V14.5Z" stroke="white" stroke-width="2" stroke-linejoin="round"/>
  <path d="M31 14.5C31 13.3954 30.1046 12.5 29 12.5H22.5C21.6716 12.5 21 13.1716 21 14V29.5C21 28.6716 21.6716 28 22.5 28H29C30.1046 28 31 27.1046 31 26V14.5Z" stroke="white" stroke-width="2" stroke-linejoin="round"/>
  <path d="M24.5 18.2L28 20.25L24.5 22.3V18.2Z" fill="white"/>
</svg>
""".strip()


# ---------------------------------------------------------------------------
# Styling & Visual Helpers
# ---------------------------------------------------------------------------


def inject_custom_css() -> None:
    """Apply custom typography, pink brand accents, and theme-adaptive workspace styling."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

        html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stSidebar"] {
            font-family: 'Plus Jakarta Sans', 'Segoe UI', system-ui, -apple-system, sans-serif;
        }
        .stMarkdown p, .stMarkdown li, label, input, textarea, select, button {
            font-family: 'Plus Jakarta Sans', 'Segoe UI', system-ui, -apple-system, sans-serif;
        }
        h1, h2, h3, h4, .hub-title {
            font-family: 'Outfit', 'Plus Jakarta Sans', system-ui, sans-serif !important;
        }
        .block-container {
            padding-top: 1.5rem;
            padding-bottom: 2.5rem;
            max-width: 1320px;
        }
        /* Header banner */
        .hub-header {
            display: flex;
            align-items: center;
            gap: 1rem;
            padding: 1.15rem 1.45rem;
            border-radius: 14px;
            border: 1px solid rgba(236, 72, 153, 0.28);
            background: linear-gradient(135deg, rgba(236, 72, 153, 0.12), rgba(244, 114, 182, 0.04));
            margin-bottom: 1rem;
        }
        .hub-logo-wrap {
            flex-shrink: 0;
            display: flex;
            align-items: center;
            justify-content: center;
            filter: drop-shadow(0 4px 10px rgba(236, 72, 153, 0.28));
        }
        .hub-brand-row {
            display: flex;
            align-items: center;
            gap: 0.65rem;
            margin-bottom: 0.35rem;
        }
        .hub-title {
            font-size: 1.7rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            margin: 0 0 0.18rem 0;
            line-height: 1.15;
        }
        .hub-subtitle {
            font-size: 0.92rem;
            opacity: 0.82;
            margin: 0;
        }
        /* Pill badges */
        .hub-pill {
            display: inline-block;
            padding: 0.16rem 0.55rem;
            border-radius: 999px;
            font-size: 0.74rem;
            font-weight: 600;
            border: 1px solid rgba(148, 163, 184, 0.3);
            background: rgba(148, 163, 184, 0.12);
            margin-right: 0.35rem;
            vertical-align: middle;
        }
        .hub-pill-accent {
            border-color: rgba(236, 72, 153, 0.42);
            background: rgba(236, 72, 153, 0.13);
            color: #f472b6;
        }
        .hub-pill-success {
            border-color: rgba(16, 185, 129, 0.4);
            background: rgba(16, 185, 129, 0.12);
        }
        /* Section headers */
        .section-kicker {
            font-size: 0.74rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            color: #ec4899;
            margin-bottom: 0.15rem;
        }
        /* Tab bar polish */
        .stTabs [data-baseweb="tab-list"] {
            gap: 0.5rem;
            border-bottom: 1px solid rgba(148, 163, 184, 0.22);
            padding-bottom: 0.25rem;
        }
        .stTabs [data-baseweb="tab"] {
            border-radius: 8px 8px 0 0;
            padding: 0.5rem 1rem;
            font-weight: 600;
        }
        /* Metric cards */
        [data-testid="stMetric"] {
            border: 1px solid rgba(148, 163, 184, 0.22);
            background: rgba(148, 163, 184, 0.05);
            padding: 0.75rem 1rem;
            border-radius: 12px;
        }
        /* Cover image framing */
        .cover-placeholder {
            border-radius: 10px;
            border: 1px solid rgba(148, 163, 184, 0.24);
            background: linear-gradient(145deg, rgba(30, 41, 59, 0.85), rgba(15, 23, 42, 0.9));
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 2rem;
            color: #cbd5e1;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_pill(text: str, variant: str = "default") -> str:
    cls = "hub-pill"
    if variant == "accent":
        cls += " hub-pill-accent"
    elif variant == "success":
        cls += " hub-pill-success"
    return f"<span class='{cls}'>{html.escape(text)}</span>"


def render_cover(cover_url: Optional[str], media_type: str, width: int = 100) -> None:
    if cover_url:
        st.image(cover_url, width=width)
    else:
        icon = {"movie": "🎬", "show": "📺", "book": "📖"}.get(media_type, "🎞️")
        height = int(width * 1.42)
        st.markdown(
            f"<div class='cover-placeholder' style='width:{width}px;height:{height}px;'>"
            f"{icon}</div>",
            unsafe_allow_html=True,
        )


# ---------------------------------------------------------------------------
# API Client Helpers
# ---------------------------------------------------------------------------


def api_request(
    method: str,
    path: str,
    timeout: int = 20,
    **kwargs: Any,
) -> tuple[bool, Any]:
    """Send an HTTP request to the FastAPI backend and return (success, data_or_error)."""
    url = f"{BACKEND_URL}{path}"
    try:
        resp = requests.request(method, url, timeout=timeout, **kwargs)
    except requests.ConnectionError:
        return (
            False,
            f"Cannot connect to the backend at {BACKEND_URL}. Make sure FastAPI is running.",
        )
    except requests.Timeout:
        return False, "Request timed out while waiting for the backend."
    except requests.RequestException as exc:
        return False, f"Network error communicating with backend: {exc}"

    try:
        payload = resp.json() if resp.content else None
    except ValueError:
        payload = resp.text

    if resp.status_code >= 400:
        if isinstance(payload, dict) and "detail" in payload:
            return False, str(payload["detail"])
        return False, f"Backend returned HTTP {resp.status_code}: {payload}"

    return True, payload


def toggle_studied_today(note_id: int) -> None:
    key = f"studied_chk_{note_id}"
    new_val = bool(st.session_state.get(key, False))
    ok, res = api_request("PATCH", f"/api/notes/{note_id}", json={"studied_today": new_val})
    if not ok:
        st.session_state["flash_error"] = res


# ---------------------------------------------------------------------------
# App Initialization & Sidebar
# ---------------------------------------------------------------------------

inject_custom_css()

health_ok, health_data = api_request("GET", "/api/health", timeout=5)
if not health_ok:
    st.error(health_data)
    st.stop()

ok_items, all_items = api_request("GET", "/api/items")
if not ok_items:
    st.error(all_items)
    all_items = []

ok_all_notes, all_notes = api_request("GET", "/api/notes")
if not ok_all_notes:
    st.error(all_notes)
    all_notes = []

ok_all_revs, all_revisions = api_request("GET", "/api/revisions")
if not ok_all_revs:
    st.error(all_revisions)
    all_revisions = []

today_str = date.today().isoformat()
in_progress_items = [item for item in all_items if item["status"] == "in_progress"]
planned_items = [item for item in all_items if item["status"] == "planned"]
completed_items = [item for item in all_items if item["status"] == "completed"]
studied_today_notes = [n for n in all_notes if n.get("studied_date") == today_str]

gemini_ok = isinstance(health_data, dict) and bool(health_data.get("gemini_configured"))
tmdb_ok = isinstance(health_data, dict) and bool(health_data.get("tmdb_configured"))

with st.sidebar:
    st.markdown(
        f"<div class='hub-brand-row'>{PINK_LOGO_SVG}"
        "<div><div style='font-weight:700;font-size:1.02rem;'>Workspace Status</div>"
        f"<div style='font-size:0.8rem;opacity:0.75;'>{today_str}</div></div></div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        f"{render_pill('API Online', 'success')}<br/><br/>"
        f"**Gemini AI:** {'🟢 Ready' if gemini_ok else '🟡 Not configured'}<br/>"
        f"**TMDB Movies:** {'🟢 Connected' if tmdb_ok else '🟡 Planned-shelf fallback'}",
        unsafe_allow_html=True,
    )

    if not gemini_ok or not tmdb_ok:
        missing = []
        if not gemini_ok:
            missing.append("`GEMINI_API_KEY` (AI Explain & Summarize)")
        if not tmdb_ok:
            missing.append("`TMDB_API_KEY` (Movie Search & Discovery)")
        st.info("Optional keys missing in `.env`:\n- " + "\n- ".join(missing))

    st.divider()
    st.markdown("#### 🧭 Daily Study Loop")
    st.markdown(
        "1. Capture concepts in **Study Notes & AI**.\n"
        "2. Check **Mark as Studied Today**.\n"
        "3. Summarize from memory in **End-of-Day Revision**."
    )
    st.divider()
    st.caption("Open Library & TVmaze work with zero API keys.")

# Top Executive Header
st.markdown(
    f"""
    <div class="hub-header">
        <div class="hub-logo-wrap">{PINK_LOGO_SVG}</div>
        <div>
            <div class="hub-title">Study &amp; Watchlist Hub</div>
            <p class="hub-subtitle">
                Personal media progress tracker, AI-assisted study notes, and end-of-day active recall workspace.
            </p>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# Top KPI Summary Strip
k1, k2, k3, k4 = st.columns(4)
with k1:
    st.metric("In Progress", len(in_progress_items), f"{len(completed_items)} completed")
with k2:
    st.metric("Planned Queue", len(planned_items), f"{len(all_items)} total items")
with k3:
    st.metric("Studied Today", len(studied_today_notes), f"{len(all_notes)} total notes")
with k4:
    st.metric("Recall Cards", len(all_revisions), "Active recall log")

if "flash_error" in st.session_state:
    st.error(st.session_state.pop("flash_error"))

tab1, tab2, tab3, tab4 = st.tabs(
    [
        "🎬 Watchlist & Continue",
        "✨ Suggestions",
        "📝 Study Notes & AI",
        "🔁 End-of-Day Revision",
    ]
)


# ---------------------------------------------------------------------------
# TAB 1: Watchlist & Continue Watching
# ---------------------------------------------------------------------------
with tab1:
    st.markdown("<div class='section-kicker'>Active Media</div>", unsafe_allow_html=True)
    st.subheader("▶️ Continue Where You Left Off")

    if not in_progress_items:
        st.info(
            "Nothing is currently in progress. Search below or switch a Planned item to "
            "**In Progress** to track your timestamp, episode, or page."
        )
    else:
        cols = st.columns(2, gap="medium")
        for idx, item in enumerate(in_progress_items):
            with cols[idx % 2]:
                with st.container(border=True):
                    c_img, c_body = st.columns([1, 3.2], gap="medium")
                    with c_img:
                        render_cover(item.get("cover_url"), item["media_type"], width=95)
                    with c_body:
                        badge_txt = MEDIA_BADGES.get(item["media_type"], item["media_type"])
                        subtitle = item.get("subtitle") or ""
                        st.markdown(
                            f"{render_pill(badge_txt, 'accent')}"
                            + (
                                f"<span style='opacity:0.75;font-size:0.84rem;'>{html.escape(subtitle)}</span>"
                                if subtitle
                                else ""
                            ),
                            unsafe_allow_html=True,
                        )
                        st.markdown(f"#### {item['title']}")

                        pct = int(item.get("resume_percent") or 0)
                        pos = item.get("resume_position") or "Not set yet"
                        st.progress(pct / 100.0)
                        st.caption(f"**{pct}%** complete • Last position: **{pos}**")

                    with st.form(key=f"resume_form_{item['id']}"):
                        f_col1, f_col2, f_col3 = st.columns([2.2, 2.2, 1.3])
                        with f_col1:
                            new_pos = st.text_input(
                                "Position",
                                value=item.get("resume_position") or "",
                                placeholder="01:14:20 / S2 E4 / Page 120",
                            )
                        with f_col2:
                            new_pct = st.slider(
                                "Progress %",
                                min_value=0,
                                max_value=100,
                                value=pct,
                            )
                        with f_col3:
                            st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                            submitted = st.form_submit_button(
                                "Save Progress",
                                type="primary",
                                use_container_width=True,
                            )

                        if submitted:
                            ok_res, res_data = api_request(
                                "PATCH",
                                f"/api/items/{item['id']}/resume",
                                json={
                                    "resume_position": new_pos,
                                    "resume_percent": new_pct,
                                },
                            )
                            if ok_res:
                                if new_pct == 100:
                                    st.toast(f"Completed '{item['title']}'! 🎉")
                                else:
                                    st.toast(f"Saved progress for '{item['title']}'.")
                                st.rerun()
                            else:
                                st.error(res_data)

    st.divider()

    # Unified Search & Quick Add
    st.markdown("<div class='section-kicker'>Catalog Lookup</div>", unsafe_allow_html=True)
    st.subheader("🔍 Search & Add to Watchlist")

    search_type_label_to_api = {
        "TV Show": "show",
        "Book": "book",
        "Movie": "movie",
    }
    with st.container(border=True):
        s_col1, s_col2, s_col3, s_col4 = st.columns([1.3, 3.2, 1.0, 0.9])
        with s_col1:
            selected_type_label = st.selectbox(
                "Media Type",
                options=list(search_type_label_to_api.keys()),
                key="search_media_type",
            )
        with s_col2:
            search_query = st.text_input(
                "Search title",
                placeholder="Search TV shows, books, or movies...",
                key="search_query_input",
            )
        with s_col3:
            st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
            do_search = st.button("Search", type="primary", use_container_width=True)
        with s_col4:
            st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
            clear_search = st.button("Clear", use_container_width=True)

    if clear_search:
        st.session_state.pop("search_results", None)
        st.session_state.pop("search_message", None)
        st.rerun()

    if do_search:
        if not search_query.strip():
            st.warning("Please enter a title to search.")
        else:
            api_type = search_type_label_to_api[selected_type_label]
            ok_s, s_data = api_request(
                "GET",
                "/api/search",
                params={"type": api_type, "q": search_query.strip()},
            )
            if ok_s:
                st.session_state["search_results"] = s_data.get("results", [])
                st.session_state["search_message"] = s_data.get("message")
            else:
                st.error(s_data)

    if st.session_state.get("search_message"):
        st.warning(st.session_state["search_message"])

    search_results = st.session_state.get("search_results", [])
    if search_results:
        st.caption(f"Showing {len(search_results)} search result(s)")
        r_cols = st.columns(3, gap="medium")
        for idx, res_item in enumerate(search_results):
            with r_cols[idx % 3]:
                with st.container(border=True):
                    c1, c2 = st.columns([1, 2.3], gap="small")
                    with c1:
                        render_cover(
                            res_item.get("cover_url"),
                            res_item["media_type"],
                            width=78,
                        )
                    with c2:
                        st.markdown(f"**{res_item['title']}**")
                        st.caption(
                            f"{MEDIA_SHORT.get(res_item['media_type'], '')} • "
                            f"{res_item.get('subtitle') or ''}"
                        )
                        if st.button(
                            "➕ Add to Planned",
                            key=f"add_search_{idx}_{res_item.get('external_id')}",
                            use_container_width=True,
                        ):
                            ok_add, add_res = api_request(
                                "POST",
                                "/api/items",
                                json={
                                    "external_id": res_item.get("external_id"),
                                    "media_type": res_item["media_type"],
                                    "title": res_item["title"],
                                    "subtitle": res_item.get("subtitle"),
                                    "cover_url": res_item.get("cover_url"),
                                    "status": "planned",
                                },
                            )
                            if ok_add:
                                st.toast(f"Added '{res_item['title']}' to Planned!")
                                st.rerun()
                            else:
                                st.error(add_res)

    with st.expander("➕ Add Custom Title Manually"):
        with st.form("manual_item_form", clear_on_submit=True):
            m1, m2, m3 = st.columns([2.2, 1, 1])
            with m1:
                m_title = st.text_input("Title *")
            with m2:
                m_type = st.selectbox("Type", ["book", "show", "movie"])
            with m3:
                m_status = st.selectbox("Initial Status", ["planned", "in_progress", "completed"])
            m4, m5 = st.columns(2)
            with m4:
                m_sub = st.text_input("Subtitle (author, year, genre)")
            with m5:
                m_notes = st.text_input("Short note (optional)")
            if st.form_submit_button("Add Item", type="primary"):
                if not m_title.strip():
                    st.warning("Title is required.")
                else:
                    ok_m, m_res = api_request(
                        "POST",
                        "/api/items",
                        json={
                            "media_type": m_type,
                            "title": m_title.strip(),
                            "subtitle": m_sub.strip() or None,
                            "status": m_status,
                            "notes": m_notes.strip() or None,
                        },
                    )
                    if ok_m:
                        st.toast(f"Added '{m_title.strip()}'!")
                        st.rerun()
                    else:
                        st.error(m_res)

    st.divider()

    # Full Shelf
    st.markdown("<div class='section-kicker'>Library</div>", unsafe_allow_html=True)
    st.subheader("📚 Full Shelf")
    f1, f2, f3 = st.columns([1.4, 1.4, 2.2])
    with f1:
        shelf_status_filter = st.selectbox(
            "Status",
            options=["all", "planned", "in_progress", "completed"],
            format_func=lambda s: "All Statuses" if s == "all" else STATUS_LABELS[s],
        )
    with f2:
        shelf_type_filter = st.selectbox(
            "Media Type",
            options=["all", "movie", "show", "book"],
            format_func=lambda t: "All Types" if t == "all" else MEDIA_BADGES[t],
        )
    with f3:
        shelf_search = st.text_input(
            "Filter shelf",
            placeholder="Search by title or subtitle...",
        ).strip().lower()

    filtered_items = [
        item
        for item in all_items
        if (shelf_status_filter == "all" or item["status"] == shelf_status_filter)
        and (shelf_type_filter == "all" or item["media_type"] == shelf_type_filter)
        and (
            not shelf_search
            or shelf_search in (item.get("title") or "").lower()
            or shelf_search in (item.get("subtitle") or "").lower()
        )
    ]

    if not filtered_items:
        st.caption("No items match the selected filter.")
    else:
        st.caption(f"Showing {len(filtered_items)} item(s)")
        for item in filtered_items:
            rating_str = f" • {'⭐' * item['rating']}" if item.get("rating") else ""
            header = (
                f"{MEDIA_BADGES.get(item['media_type'], '')} | **{item['title']}** — "
                f"{STATUS_LABELS.get(item['status'], item['status'])}{rating_str}"
            )
            with st.expander(header):
                e_col1, e_col2 = st.columns([1, 4.2], gap="medium")
                with e_col1:
                    render_cover(item.get("cover_url"), item["media_type"], width=90)
                    if item.get("subtitle"):
                        st.caption(item["subtitle"])
                    if item.get("resume_position"):
                        st.caption(f"Last: {item['resume_position']} ({item.get('resume_percent', 0)}%)")
                with e_col2:
                    with st.form(key=f"shelf_form_{item['id']}"):
                        u1, u2 = st.columns(2)
                        with u1:
                            status_choices = ["planned", "in_progress", "completed"]
                            new_status = st.selectbox(
                                "Status",
                                options=status_choices,
                                index=status_choices.index(item["status"]),
                                format_func=lambda s: STATUS_LABELS[s],
                            )
                        with u2:
                            rating_choices = [None, 1, 2, 3, 4, 5]
                            cur_rating = item.get("rating")
                            new_rating = st.selectbox(
                                "Rating (1–5)",
                                options=rating_choices,
                                index=rating_choices.index(cur_rating)
                                if cur_rating in rating_choices
                                else 0,
                                format_func=lambda r: "No rating" if r is None else f"{'⭐' * r} ({r}/5)",
                            )
                        new_notes = st.text_area(
                            "Personal notes",
                            value=item.get("notes") or "",
                            height=80,
                        )
                        b1, b2 = st.columns([3, 1])
                        with b1:
                            save_btn = st.form_submit_button(
                                "💾 Save Changes",
                                type="primary",
                                use_container_width=True,
                            )
                        with b2:
                            del_btn = st.form_submit_button("🗑️ Delete", use_container_width=True)

                        if save_btn:
                            ok_upd, upd_res = api_request(
                                "PATCH",
                                f"/api/items/{item['id']}",
                                json={
                                    "status": new_status,
                                    "rating": new_rating,
                                    "notes": new_notes,
                                },
                            )
                            if ok_upd:
                                st.toast(f"Updated '{item['title']}'.")
                                st.rerun()
                            else:
                                st.error(upd_res)

                        if del_btn:
                            ok_del, del_res = api_request("DELETE", f"/api/items/{item['id']}")
                            if ok_del:
                                st.toast(f"Deleted '{item['title']}'.")
                                st.rerun()
                            else:
                                st.error(del_res)


# ---------------------------------------------------------------------------
# TAB 2: Suggestions
# ---------------------------------------------------------------------------
with tab2:
    st.markdown("<div class='section-kicker'>Curated Discovery</div>", unsafe_allow_html=True)
    st.subheader("✨ Mood & Genre Suggestions")
    st.caption(
        "Pick a mood or genre to get top-rated movie recommendations from TMDB — or a random "
        "pick from your Planned shelf when TMDB_API_KEY is not configured."
    )

    with st.container(border=True):
        g_col1, g_col2 = st.columns([3.2, 1.2])
        with g_col1:
            selected_genre = st.selectbox(
                "Mood / Genre",
                options=list(GENRE_OPTIONS.keys()),
                key="suggest_genre_select",
            )
        with g_col2:
            st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
            suggest_clicked = st.button(
                "🎲 Suggest Something",
                type="primary",
                use_container_width=True,
            )

    if suggest_clicked:
        genre_id = GENRE_OPTIONS[selected_genre]
        ok_rec, rec_data = api_request(
            "GET",
            "/api/recommendations",
            params={"genre_id": genre_id} if genre_id else None,
        )
        if ok_rec:
            st.session_state["rec_results"] = rec_data.get("results", [])
            st.session_state["rec_source"] = rec_data.get("source")
            st.session_state["rec_message"] = rec_data.get("message")
        else:
            st.error(rec_data)

    if st.session_state.get("rec_message"):
        st.info(st.session_state["rec_message"])

    rec_results = st.session_state.get("rec_results", [])
    rec_source = st.session_state.get("rec_source")
    if rec_results:
        s_cols = st.columns(3, gap="medium")
        for idx, rec in enumerate(rec_results):
            with s_cols[idx % 3]:
                with st.container(border=True):
                    c_poster, c_meta = st.columns([1.1, 2], gap="medium")
                    with c_poster:
                        render_cover(rec.get("cover_url"), rec.get("media_type", "movie"), width=110)
                    with c_meta:
                        st.markdown(f"#### {rec['title']}")
                        rating_val = rec.get("vote_average")
                        rating_txt = f"★ {rating_val}" if rating_val else "Unrated"
                        st.markdown(
                            f"{render_pill(rec.get('subtitle') or 'Movie')} "
                            f"{render_pill(rating_txt, 'accent')}",
                            unsafe_allow_html=True,
                        )
                    overview = rec.get("overview") or ""
                    if overview:
                        st.write(overview[:165] + ("..." if len(overview) > 165 else ""))

                    if rec_source == "local_planned" and rec.get("id"):
                        if st.button(
                            "▶️ Move to In Progress",
                            key=f"start_rec_{rec['id']}",
                            type="primary",
                            use_container_width=True,
                        ):
                            ok_up, up_res = api_request(
                                "PATCH",
                                f"/api/items/{rec['id']}",
                                json={"status": "in_progress"},
                            )
                            if ok_up:
                                st.toast(f"Moved '{rec['title']}' to In Progress!")
                                st.rerun()
                            else:
                                st.error(up_res)
                    else:
                        if st.button(
                            "➕ Add to Planned",
                            key=f"add_rec_{idx}_{rec.get('external_id')}",
                            use_container_width=True,
                        ):
                            ok_add, add_res = api_request(
                                "POST",
                                "/api/items",
                                json={
                                    "external_id": rec.get("external_id"),
                                    "media_type": rec.get("media_type", "movie"),
                                    "title": rec["title"],
                                    "subtitle": rec.get("subtitle"),
                                    "cover_url": rec.get("cover_url"),
                                    "status": "planned",
                                    "notes": overview[:250] if overview else None,
                                },
                            )
                            if ok_add:
                                st.toast(f"Added '{rec['title']}' to Planned!")
                                st.rerun()
                            else:
                                st.error(add_res)


# ---------------------------------------------------------------------------
# TAB 3: Study Notes & AI Doubt Clearer
# ---------------------------------------------------------------------------
with tab3:
    st.markdown("<div class='section-kicker'>Knowledge Workspace</div>", unsafe_allow_html=True)
    st.subheader("📝 Study Notes & AI Doubt Clearer")

    col_composer, col_feed = st.columns([1.15, 1.85], gap="large")

    with col_composer:
        with st.container(border=True):
            st.markdown("#### ➕ New Study Note")
            st.caption("Capture concepts cleanly, then simplify or summarize with Gemini AI.")
            with st.form("create_note_form", clear_on_submit=True):
                note_title = st.text_input(
                    "Title *",
                    placeholder="e.g. Backpropagation & Chain Rule",
                )
                note_subject = st.text_input(
                    "Subject Tag",
                    value="General",
                    placeholder="e.g. Machine Learning",
                )
                note_content = st.text_area(
                    "Note Content *",
                    height=180,
                    placeholder="Write your study notes, formulas, or concepts you find confusing...",
                )
                note_studied_today = st.checkbox("Mark as Studied Today", value=True)
                create_note_btn = st.form_submit_button(
                    "💾 Save Note",
                    type="primary",
                    use_container_width=True,
                )
                if create_note_btn:
                    if not note_title.strip() or not note_content.strip():
                        st.warning("Both title and content are required.")
                    else:
                        ok_n, n_res = api_request(
                            "POST",
                            "/api/notes",
                            json={
                                "title": note_title.strip(),
                                "subject": note_subject.strip() or "General",
                                "content": note_content.strip(),
                                "studied_today": note_studied_today,
                            },
                        )
                        if ok_n:
                            st.toast(f"Saved note '{note_title.strip()}'.")
                            st.rerun()
                        else:
                            st.error(n_res)

    with col_feed:
        nf1, nf2 = st.columns([1.3, 2.2])
        with nf1:
            notes_filter = st.selectbox(
                "View",
                options=["all", "studied_today"],
                format_func=lambda v: "All Notes" if v == "all" else "Studied Today Only",
            )
        with nf2:
            subject_search = st.text_input(
                "Filter by subject or keyword",
                placeholder="Type subject or title...",
            ).strip().lower()

        notes_list = (
            list(studied_today_notes)
            if notes_filter == "studied_today"
            else list(all_notes)
        )

        if subject_search:
            notes_list = [
                n
                for n in notes_list
                if subject_search in (n.get("subject") or "").lower()
                or subject_search in (n.get("title") or "").lower()
            ]

        st.caption(f"Showing {len(notes_list)} study note(s)")
        if not notes_list:
            st.info("No study notes match your filter. Create a note on the left to get started.")
        else:
            for note in notes_list:
                is_studied_today = note.get("studied_date") == today_str
                with st.container(border=True):
                    h_col1, h_col2 = st.columns([3.2, 1.5])
                    with h_col1:
                        subject_txt = note.get("subject") or "General"
                        studied_pill = (
                            render_pill("Studied Today", "success")
                            if is_studied_today
                            else ""
                        )
                        st.markdown(
                            f"{render_pill(subject_txt, 'accent')}{studied_pill}",
                            unsafe_allow_html=True,
                        )
                        st.markdown(f"#### {note['title']}")
                        st.caption(f"Updated: {note.get('updated_at') or ''}")
                    with h_col2:
                        st.checkbox(
                            "Mark as Studied Today",
                            value=is_studied_today,
                            key=f"studied_chk_{note['id']}",
                            on_change=toggle_studied_today,
                            args=(note["id"],),
                        )

                    st.write(note["content"])

                    ai_col1, ai_col2, _ = st.columns([1.4, 1.4, 1.6])
                    with ai_col1:
                        explain_clicked = st.button(
                            "🧠 Explain Simply (AI)",
                            key=f"explain_btn_{note['id']}",
                            use_container_width=True,
                        )
                    with ai_col2:
                        summarize_clicked = st.button(
                            "📋 Summarize (AI)",
                            key=f"summarize_btn_{note['id']}",
                            use_container_width=True,
                        )

                    if explain_clicked or summarize_clicked:
                        mode = "explain_easy" if explain_clicked else "summarize"
                        with st.spinner("Asking Gemini AI..."):
                            ok_ai, ai_res = api_request(
                                "POST",
                                "/api/notes/explain",
                                timeout=60,
                                json={"text": note["content"], "mode": mode},
                            )
                        if ok_ai:
                            ai_text = ai_res.get("result", "")
                            ok_save, save_res = api_request(
                                "PATCH",
                                f"/api/notes/{note['id']}",
                                json={"ai_summary": ai_text},
                            )
                            if ok_save:
                                st.toast("AI explanation saved to note!")
                                st.rerun()
                            else:
                                st.error(save_res)
                        else:
                            st.warning(ai_res)

                    if note.get("ai_summary"):
                        st.info(f"**✨ AI Companion Note**\n\n{note['ai_summary']}")

                    with st.expander("✏️ Edit / Delete Note"):
                        with st.form(key=f"edit_note_form_{note['id']}"):
                            en1, en2 = st.columns([2.3, 1.3])
                            with en1:
                                upd_title = st.text_input("Title", value=note["title"])
                            with en2:
                                upd_subject = st.text_input(
                                    "Subject",
                                    value=note.get("subject") or "General",
                                )
                            upd_content = st.text_area(
                                "Content",
                                value=note["content"],
                                height=120,
                            )
                            eb1, eb2 = st.columns([3, 1])
                            with eb1:
                                save_note_btn = st.form_submit_button(
                                    "💾 Save Edits",
                                    type="primary",
                                    use_container_width=True,
                                )
                            with eb2:
                                del_note_btn = st.form_submit_button(
                                    "🗑️ Delete",
                                    use_container_width=True,
                                )

                            if save_note_btn:
                                if not upd_title.strip() or not upd_content.strip():
                                    st.warning("Title and content cannot be empty.")
                                else:
                                    ok_u, u_res = api_request(
                                        "PATCH",
                                        f"/api/notes/{note['id']}",
                                        json={
                                            "title": upd_title.strip(),
                                            "subject": upd_subject.strip() or "General",
                                            "content": upd_content.strip(),
                                        },
                                    )
                                    if ok_u:
                                        st.toast("Note updated.")
                                        st.rerun()
                                    else:
                                        st.error(u_res)

                            if del_note_btn:
                                ok_d, d_res = api_request("DELETE", f"/api/notes/{note['id']}")
                                if ok_d:
                                    st.toast("Note deleted.")
                                    st.rerun()
                                else:
                                    st.error(d_res)


# ---------------------------------------------------------------------------
# TAB 4: End-of-Day Revision (Active Recall)
# ---------------------------------------------------------------------------
with tab4:
    col_recall, col_archive = st.columns([1.45, 1.25], gap="large")

    with col_recall:
        st.markdown("<div class='section-kicker'>Active Recall</div>", unsafe_allow_html=True)
        st.subheader(f"🔁 Today's Active Recall ({today_str})")
        st.caption(
            "Recall before peeking: write 3–5 concise bullet points in your own words for "
            "each note marked **Studied Today**."
        )

        if not studied_today_notes:
            st.info(
                "No notes are marked **Studied Today** yet. Go to **Study Notes & AI** and check "
                "**Mark as Studied Today** on the notes you studied."
            )
        else:
            for note in studied_today_notes:
                with st.container(border=True):
                    subject_txt = note.get("subject") or "General"
                    st.markdown(
                        f"{render_pill(subject_txt, 'accent')}",
                        unsafe_allow_html=True,
                    )
                    st.markdown(f"#### {note['title']}")
                    with st.expander("👀 Peek at original note / AI summary"):
                        st.write(note["content"])
                        if note.get("ai_summary"):
                            st.info(note["ai_summary"])

                    with st.form(key=f"recall_form_{note['id']}", clear_on_submit=True):
                        quick_points = st.text_area(
                            "Write 3–5 quick bullet points in your own words:",
                            height=115,
                            placeholder="- Core idea in my own words...\n- Key formula or rule...\n- One example I remember...",
                        )
                        save_recall = st.form_submit_button(
                            "✅ Save Active Recall Points",
                            type="primary",
                            use_container_width=True,
                        )
                        if save_recall:
                            if not quick_points.strip():
                                st.warning("Please write at least one recall point before saving.")
                            else:
                                ok_rev, rev_res = api_request(
                                    "POST",
                                    "/api/revisions",
                                    json={
                                        "note_id": note["id"],
                                        "quick_points": quick_points.strip(),
                                    },
                                )
                                if ok_rev:
                                    st.toast(f"Saved active recall for '{note['title']}'!")
                                    st.rerun()
                                else:
                                    st.error(rev_res)

    with col_archive:
        st.markdown("<div class='section-kicker'>History</div>", unsafe_allow_html=True)
        st.subheader("🗂️ Past Revision Archive")

        with st.container(border=True):
            filter_col1, filter_col2 = st.columns([1.2, 1.5])
            with filter_col1:
                use_date_filter = st.checkbox("Filter by date", value=False)
            selected_archive_date = None
            with filter_col2:
                if use_date_filter:
                    selected_archive_date = st.date_input("Revision Date", value=date.today()).isoformat()

        if selected_archive_date:
            ok_revs, revisions = api_request(
                "GET",
                "/api/revisions",
                params={"revision_date": selected_archive_date},
            )
            if not ok_revs:
                st.error(revisions)
                revisions = []
        else:
            revisions = list(all_revisions)

        if not revisions:
            st.caption("No saved revision cards yet.")
        else:
            grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for rev in revisions:
                grouped[rev["revision_date"]].append(rev)

            for idx, (rev_date, cards) in enumerate(grouped.items()):
                with st.expander(
                    f"📅 {rev_date} — {len(cards)} card{'s' if len(cards) != 1 else ''}",
                    expanded=(idx == 0),
                ):
                    for card in cards:
                        with st.container(border=True):
                            st.markdown(
                                f"{render_pill(card['note_subject'], 'accent')} "
                                f"**{html.escape(card['note_title'])}**",
                                unsafe_allow_html=True,
                            )
                            st.markdown(card["quick_points"])
                            st.caption(f"Logged at {card['created_at']}")
