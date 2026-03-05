#!/usr/bin/env python3
"""
sample_sonics.py
~~~~~~~~~~~~~~~~
Sample a balanced subset from the SONICS dataset metadata for a listening study.

Selects exactly 6 songs per genre (pop / electronic / classical) from Full-Fake
AI-generated songs, balanced across algorithms (Suno v3.5, Udio 130, Suno v3,
Suno v2 / Udio 32) as evenly as possible.

Usage
-----
    python sample_sonics.py \\
        --meta  sonics_metadata.csv \\
        --out   selected_songs.csv  \\
        --seed  42                  \\
        --min_dur 120 --max_dur 240
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s  %(message)s",
    stream=sys.stdout,
)
log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

TARGET_GENRES: list[str] = ["pop", "electronic", "classical"]
SONGS_PER_GENRE: int = 6

# Canonical algorithm names used throughout the pipeline
ALGO_PRIORITY: list[str] = [
    "suno_v3_5", "udio_130", "suno_v3", "suno_v2", "udio_32", "other",
]

# Ideal per-genre distribution: 2+2+1+1 = 6
# The 4th slot (suno_v2 OR udio_32) is resolved dynamically in rebalance_targets()
_DEFAULT_IDEAL: dict[str, int] = {
    "suno_v3_5": 2,
    "udio_130":  2,
    "suno_v3":   1,
    # 1 slot for flex_algo → resolved at runtime
}

# Normalised fake-type labels that are unambiguously "Full Fake"
# (values are produced by _normalise_fake_type, i.e. lower-snake-case)
FULL_FAKE_LABELS: frozenset[str] = frozenset({
    "full_fake",    # "Full Fake", "full-fake", "Full_Fake"
    "fullfake",     # "FullFake"
    "full",         # short label variant
    "end_to_end",   # "end-to-end"
    "end_to_end_fake",
})

# Ordered regex patterns for algorithm inference (most-specific first)
_ALGO_PATTERNS: list[tuple[str, str]] = [
    # Suno v3.5 — must appear before the generic v3 pattern
    (r"suno[_\s\-]*(v\s*)?3[\s_\-]?\.?5",          "suno_v3_5"),
    # Udio 130 / 1.30
    (r"udio[_\s\-]*(v\s*)?(1[\s_]?\.?3[0-9]?|130)", "udio_130"),
    # Udio 32 (\b prevents matching 320/321 etc.)
    (r"udio[_\s\-]*(v\s*)?0?[\s_]?\.?32\b",          "udio_32"),
    # Suno v3 (plain; v3.5 already handled above)
    (r"suno[_\s\-]*(v\s*)?3\b",                      "suno_v3"),
    # Suno v2
    (r"suno[_\s\-]*(v\s*)?2\b",                      "suno_v2"),
]

# Candidate raw column names per logical field (first match wins, case-insensitive)
# NOTE: SONICS fake_songs.csv uses "label" for fake-type and "id" for song id.
_COLUMN_CANDIDATES: dict[str, list[str]] = {
    "genre":     ["genre", "genre_top", "genre_name"],
    "fake_type": ["fake_type", "faketype", "subset_type", "label", "type"],
    "algorithm": ["algorithm", "model", "generator", "source"],
    "duration":  ["duration", "duration_sec", "length", "seconds"],
    "song_id":   ["song_id", "track_id", "uid", "id"],
    "pair_id":   ["pair_id", "prompt_id", "generation_pair_id", "lyrics_style_id"],
}

# Substrings that identify link / path columns (preserved in output as-is)
_LINK_SUBSTRINGS: frozenset[str] = frozenset({
    "url", "path", "file", "link", "download", "audio", "youtube",
})


# ---------------------------------------------------------------------------
# Step 1 — Load & normalise
# ---------------------------------------------------------------------------

def _find_column(df: pd.DataFrame, candidates: list[str]) -> str | None:
    """Return the first matching column name from *candidates* (case-insensitive).

    Parameters
    ----------
    df:
        DataFrame whose columns are searched.
    candidates:
        Candidate column names to try in order.

    Returns
    -------
    The actual column name in *df*, or ``None`` if none matched.
    """
    lower_map: dict[str, str] = {c.lower(): c for c in df.columns}
    for cand in candidates:
        hit = lower_map.get(cand.lower())
        if hit is not None:
            return hit
    return None


def _normalise_algorithm(raw: Any) -> str:
    """Map a raw algorithm / model string to a canonical identifier.

    Returns one of ``suno_v3_5``, ``udio_130``, ``udio_32``, ``suno_v3``,
    ``suno_v2``, or ``other``.
    """
    s = str(raw).lower().strip()
    for pattern, canonical in _ALGO_PATTERNS:
        if re.search(pattern, s):
            return canonical
    return "other"


def _normalise_genre(raw: Any) -> str:
    """Lower-case and strip a genre label."""
    return str(raw).lower().strip()


def _normalise_fake_type(raw: Any) -> str:
    """Return a lower-snake-case version of a fake-type label."""
    return str(raw).lower().strip().replace(" ", "_").replace("-", "_")


def load_and_normalize(
    meta_path: str,
) -> tuple[pd.DataFrame, dict[str, str], list[str]]:
    """Load the metadata CSV and annotate it with normalised helper columns.

    Detects logical field columns with a flexible name-matching strategy
    (case-insensitive first-match from ``_COLUMN_CANDIDATES``).  Exits with a
    human-readable error if any of the three *required* fields (``genre``,
    ``fake_type``, ``algorithm``) cannot be found.

    Additionally synthesises a composite ``_pair_id_composite`` column from
    ``(lyrics_id, style_id)`` when no explicit pair column is detected.

    Parameters
    ----------
    meta_path:
        File-system path to the SONICS metadata CSV.

    Returns
    -------
    df:
        Original data augmented with ``norm_genre``, ``norm_fake_type``,
        ``norm_algorithm``, and ``norm_duration``.
    col_map:
        Maps logical fields (``"genre"``, ``"fake_type"``, …) to the actual
        column names found in *df*.
    warnings:
        Advisory messages for non-fatal issues (missing optional columns, etc.).
    """
    df = pd.read_csv(meta_path, low_memory=False)
    log.info(
        "Loaded %d rows × %d columns from '%s'.", len(df), len(df.columns), meta_path
    )

    col_map: dict[str, str] = {}
    warnings: list[str] = []
    errors: list[str] = []

    # ── Detect columns ─────────────────────────────────────────────────────
    for field, candidates in _COLUMN_CANDIDATES.items():
        hit = _find_column(df, candidates)
        if hit is not None:
            col_map[field] = hit
            log.info("  %-12s → '%s'", field, hit)
        else:
            if field in {"genre", "fake_type", "algorithm"}:
                errors.append(
                    f"Required column '{field}' not found.\n"
                    f"  Tried      : {candidates}\n"
                    f"  Available  : {sorted(df.columns.tolist())}"
                )
            else:
                msg = f"Optional column '{field}' not found (tried: {candidates})."
                warnings.append(msg)
                log.warning(msg)

    if errors:
        for err in errors:
            log.error(err)
        sys.exit(1)

    # ── Composite pair_id from (lyrics_id, style_id) if no explicit pair column ──
    lyrics_col = _find_column(df, ["lyrics_id"])
    style_col  = _find_column(df, ["style_id"])
    if lyrics_col and style_col and "pair_id" not in col_map:
        df["_pair_id_composite"] = (
            df[lyrics_col].astype(str) + "__" + df[style_col].astype(str)
        )
        col_map["pair_id"] = "_pair_id_composite"
        log.info(
            "Composite pair_id synthesised from ('%s', '%s').", lyrics_col, style_col
        )

    # ── Add normalised columns ──────────────────────────────────────────────
    df["norm_genre"]     = df[col_map["genre"]].map(_normalise_genre)
    df["norm_fake_type"] = df[col_map["fake_type"]].map(_normalise_fake_type)
    df["norm_algorithm"] = df[col_map["algorithm"]].map(_normalise_algorithm)

    if "duration" in col_map:
        df["norm_duration"] = pd.to_numeric(df[col_map["duration"]], errors="coerce")
    else:
        df["norm_duration"] = np.nan

    # Diagnostics — helps quickly identify mapping issues
    log.info(
        "norm_fake_type distribution:\n%s",
        df["norm_fake_type"].value_counts().to_string(),
    )
    log.info(
        "norm_algorithm distribution:\n%s",
        df["norm_algorithm"].value_counts().to_string(),
    )

    for w in warnings:
        log.warning(w)

    return df, col_map, warnings


# ---------------------------------------------------------------------------
# Step 2 — Filter candidates
# ---------------------------------------------------------------------------

def filter_candidates(
    df: pd.DataFrame,
    col_map: dict[str, str],
    min_dur: float,
    max_dur: float,
    warnings_log: list[str],
) -> pd.DataFrame:
    """Return rows that pass all hard constraints.

    Hard filters (applied in order):

    1. ``norm_fake_type`` ∈ ``FULL_FAKE_LABELS``
    2. ``norm_genre`` ∈ ``TARGET_GENRES``
    3. ``norm_duration`` ∈ [min_dur, max_dur]  (skipped with a warning if absent)

    Parameters
    ----------
    df:
        Normalised DataFrame from :func:`load_and_normalize`.
    col_map:
        Logical-to-raw column mapping.
    min_dur / max_dur:
        Duration window in seconds.
    warnings_log:
        Mutable list; advisory messages are appended in-place.
    """
    n_total = len(df)

    # ── Filter 1: Full Fake ────────────────────────────────────────────────
    mask_ff = df["norm_fake_type"].isin(FULL_FAKE_LABELS)
    if not mask_ff.any():
        log.error(
            "No rows matched Full-Fake labels %s.\n"
            "  Actual norm_fake_type values: %s",
            sorted(FULL_FAKE_LABELS),
            df["norm_fake_type"].unique().tolist(),
        )
        sys.exit(1)
    log.info("Full-Fake filter   : %d / %d rows.", mask_ff.sum(), n_total)

    # ── Filter 2: Target genres ────────────────────────────────────────────
    mask_genre = df["norm_genre"].isin(TARGET_GENRES)
    log.info(
        "Genre filter %s: %d rows.",
        TARGET_GENRES,
        (mask_ff & mask_genre).sum(),
    )

    # ── Filter 3: Duration band ────────────────────────────────────────────
    has_dur = df["norm_duration"].notna()
    if "duration" not in col_map or not has_dur.any():
        msg = (
            "Duration column absent or fully missing — "
            "duration constraint skipped entirely."
        )
        warnings_log.append(msg)
        log.warning(msg)
        mask_dur = pd.Series(True, index=df.index)
    else:
        mask_dur = has_dur & df["norm_duration"].between(
            min_dur, max_dur, inclusive="both"
        )
        n_missing = int((~has_dur & mask_ff & mask_genre).sum())
        if n_missing:
            msg = (
                f"{n_missing} Full-Fake / target-genre row(s) have missing duration "
                "and are excluded from the candidate pool."
            )
            warnings_log.append(msg)
            log.warning(msg)
        log.info(
            "Duration [%.0f, %.0f] s filter: %d rows remain.",
            min_dur,
            max_dur,
            int((mask_ff & mask_genre & mask_dur).sum()),
        )

    candidates = df[mask_ff & mask_genre & mask_dur].copy()
    log.info("Total candidates after all hard filters: %d.", len(candidates))

    if candidates.empty:
        log.error(
            "No candidates survived filtering.  "
            "Check metadata content and filter parameters."
        )
        sys.exit(1)

    return candidates


# ---------------------------------------------------------------------------
# Step 3 — Duplicate / near-duplicate enforcement
# ---------------------------------------------------------------------------

def enforce_no_duplicates(
    df: pd.DataFrame,
    col_map: dict[str, str],
    random_state: int,
) -> pd.DataFrame:
    """Keep at most one random representative per generation pair.

    A "pair" is identified by the ``pair_id`` logical column (could be an
    explicit ``pair_id``/``prompt_id`` field, or a synthesised composite from
    ``lyrics_id`` + ``style_id``).

    Parameters
    ----------
    df:
        Candidate rows (already genre-filtered).
    col_map:
        Column mapping from :func:`load_and_normalize`.
    random_state:
        Seed for the shuffle step that determines which representative is kept.
    """
    if "pair_id" not in col_map:
        return df

    pair_col = col_map["pair_id"]
    if pair_col not in df.columns:
        return df

    before = len(df)
    df = (
        df.sample(frac=1, random_state=random_state)
          .reset_index(drop=True)
          .drop_duplicates(subset=[pair_col], keep="first")
    )
    removed = before - len(df)
    if removed:
        log.info(
            "  Dedup (pair_col='%s'): removed %d near-duplicate(s), %d remain.",
            pair_col, removed, len(df),
        )
    return df


# ---------------------------------------------------------------------------
# Step 4 — Compute balanced per-algorithm targets
# ---------------------------------------------------------------------------

def rebalance_targets(
    available_counts: dict[str, int],
    total: int = SONGS_PER_GENRE,
) -> tuple[dict[str, int], list[str]]:
    """Derive a per-algorithm slot allocation given real availability.

    Starts from the ideal pattern ``2 × suno_v3_5, 2 × udio_130, 1 × suno_v3,
    1 × (suno_v2 | udio_32)`` and gracefully reallocates deficit slots to the
    algorithms with the most remaining surplus capacity.

    Parameters
    ----------
    available_counts:
        Candidate count per normalised algorithm name (e.g. ``{"suno_v3_5": 5, …}``).
    total:
        Desired total number of selected songs (default ``SONGS_PER_GENRE``).

    Returns
    -------
    targets:
        Final per-algorithm slot counts; values sum to ≤ total.
    fallback_notes:
        Human-readable descriptions of every reallocation performed.
    """
    fallback_notes: list[str] = []

    # ── Resolve the flexible "suno_v2 OR udio_32" slot ─────────────────────
    v2_cnt  = available_counts.get("suno_v2", 0)
    u32_cnt = available_counts.get("udio_32", 0)

    if v2_cnt > 0 or u32_cnt > 0:
        flex_algo = "suno_v2" if v2_cnt >= u32_cnt else "udio_32"
    else:
        flex_algo = None
        fallback_notes.append(
            "Neither suno_v2 nor udio_32 available; "
            "the 4th ideal slot will be reallocated."
        )

    # ── Build ideal target dict ─────────────────────────────────────────────
    ideal: dict[str, int] = {**_DEFAULT_IDEAL}
    if flex_algo is not None:
        ideal[flex_algo] = 1

    # ── Clamp each ideal count to availability; track deficit ───────────────
    targets: dict[str, int] = {}
    deficit = 0
    for algo, want in ideal.items():
        have = available_counts.get(algo, 0)
        give = min(want, have)
        targets[algo] = give
        shortfall = want - give
        deficit += shortfall
        if shortfall:
            fallback_notes.append(
                f"  {algo}: wanted {want}, available {have} "
                f"→ assigned {give} (deficit +{shortfall})."
            )

    # ── Reallocate deficit to algorithms with the most spare capacity ────────
    if deficit > 0:
        spare: list[tuple[int, str]] = []
        for algo, have in available_counts.items():
            already = targets.get(algo, 0)
            s = have - already
            if s > 0:
                spare.append((s, algo))
        # Sort by descending spare, then alphabetically for determinism
        spare.sort(key=lambda x: (-x[0], x[1]))

        for s, algo in spare:
            if deficit == 0:
                break
            add = min(s, deficit)
            targets[algo] = targets.get(algo, 0) + add
            deficit -= add
            fallback_notes.append(
                f"  Reallocated {add} slot(s) to '{algo}' (spare capacity: {s})."
            )

    if deficit > 0:
        fallback_notes.append(
            f"  WARNING: {deficit} slot(s) could not be filled from available "
            "candidates — genre will have fewer than the target number of songs."
        )

    # ── Safety cap (guard against floating-point / logic edge cases) ─────────
    assigned = sum(targets.values())
    if assigned > total:
        excess = assigned - total
        for algo in sorted(targets, key=lambda a: -targets[a]):
            cut = min(targets[algo], excess)
            targets[algo] -= cut
            excess -= cut
            if excess == 0:
                break

    return {k: v for k, v in targets.items() if v > 0}, fallback_notes


# ---------------------------------------------------------------------------
# Step 5 — Select songs for a single genre
# ---------------------------------------------------------------------------

def select_for_genre(
    candidates: pd.DataFrame,
    genre: str,
    col_map: dict[str, str],
    rng: np.random.Generator,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Select exactly ``SONGS_PER_GENRE`` songs for *genre*.

    Selection pipeline
    ------------------
    1. Subset to *genre*.
    2. Apply soft vocal preference (if a vocal column exists).
    3. Deduplicate by pair_id (reproducible).
    4. Compute per-algorithm candidate counts.
    5. Compute balanced targets via :func:`rebalance_targets`.
    6. Sample per algorithm bucket.
    7. Top-up from the pool remainder if still short (with a note).

    Exits with a diagnostic table if the genre cannot reach ``SONGS_PER_GENRE``
    even after all fallbacks.

    Parameters
    ----------
    candidates:
        All genres combined, already hard-filtered.
    genre:
        One of ``TARGET_GENRES``.
    col_map:
        Column mapping from :func:`load_and_normalize`.
    rng:
        Seeded NumPy Generator for reproducible sampling.

    Returns
    -------
    selected:
        DataFrame with exactly ``SONGS_PER_GENRE`` rows.
    log_entry:
        Diagnostic dict for the JSON log.
    """
    genre_df = candidates[candidates["norm_genre"] == genre].copy()
    fallback_notes: list[str] = []

    if genre_df.empty:
        log.error("No candidates found for genre '%s' after filtering.", genre)
        sys.exit(1)

    log.info("[%s] %d candidates before soft filters.", genre, len(genre_df))

    # ── Soft vocal preference ───────────────────────────────────────────────
    vocal_col = _find_column(
        genre_df, ["has_vocal", "vocal", "has_vocals", "vocals", "is_vocal"]
    )
    if vocal_col:
        vocal_mask = genre_df[vocal_col].astype(str).str.lower().isin(
            {"1", "true", "yes", "y"}
        )
        vocal_df = genre_df[vocal_mask]
        if len(vocal_df) >= SONGS_PER_GENRE:
            genre_df = vocal_df.copy()
            log.info(
                "[%s] Vocal preference applied: %d candidates remain.",
                genre, len(genre_df),
            )
        else:
            note = (
                f"Vocal songs ({len(vocal_df)}) < {SONGS_PER_GENRE}; "
                "non-vocal songs included as fallback."
            )
            fallback_notes.append(note)
            log.info("[%s] %s", genre, note)
    else:
        log.info("[%s] No vocal column detected; vocal constraint skipped.", genre)

    # ── Deduplicate by pair_id ──────────────────────────────────────────────
    dedup_seed = int(rng.integers(1 << 31))
    genre_df = enforce_no_duplicates(genre_df, col_map, random_state=dedup_seed)

    if len(genre_df) < SONGS_PER_GENRE:
        log.error(
            "[%s] Only %d unique candidate(s) after deduplication (need %d).",
            genre, len(genre_df), SONGS_PER_GENRE,
        )
        _print_diagnostic(genre, genre_df)
        sys.exit(1)

    # ── Per-algorithm availability counts ───────────────────────────────────
    avail_counts: dict[str, int] = (
        genre_df.groupby("norm_algorithm").size().to_dict()
    )
    log.info("[%s] Available per algorithm: %s", genre, avail_counts)

    # ── Balanced target allocation ──────────────────────────────────────────
    targets, rebalance_notes = rebalance_targets(avail_counts)
    fallback_notes.extend(rebalance_notes)
    log.info("[%s] Rebalanced targets: %s", genre, targets)

    # ── Sample per algorithm bucket ─────────────────────────────────────────
    selected_parts: list[pd.DataFrame] = []
    used_idx: set[int] = set()

    # Iterate in priority order so higher-preference algos are sampled first
    all_target_algos = [a for a in ALGO_PRIORITY if a in targets]
    all_target_algos += [a for a in targets if a not in ALGO_PRIORITY]

    for algo in all_target_algos:
        n = targets.get(algo, 0)
        if n == 0:
            continue
        pool = genre_df[
            (genre_df["norm_algorithm"] == algo)
            & (~genre_df.index.isin(used_idx))
        ]
        sample_n = min(n, len(pool))
        if sample_n == 0:
            continue
        sampled = pool.sample(n=sample_n, random_state=int(rng.integers(1 << 31)))
        selected_parts.append(sampled)
        used_idx.update(sampled.index)

    selected = (
        pd.concat(selected_parts)
        if selected_parts
        else pd.DataFrame(columns=genre_df.columns)
    )

    # ── Top-up from remaining pool if still short ───────────────────────────
    if len(selected) < SONGS_PER_GENRE:
        remaining = genre_df[~genre_df.index.isin(used_idx)]
        shortfall = SONGS_PER_GENRE - len(selected)
        if len(remaining) < shortfall:
            log.error(
                "[%s] Cannot reach %d songs even with top-up "
                "(%d remaining after algo sampling).",
                genre, SONGS_PER_GENRE, len(remaining),
            )
            _print_diagnostic(genre, genre_df)
            sys.exit(1)
        extra = remaining.sample(n=shortfall, random_state=int(rng.integers(1 << 31)))
        note = f"Top-up sampled {shortfall} additional song(s) from pool remainder."
        fallback_notes.append(note)
        log.info("[%s] %s", genre, note)
        selected = pd.concat([selected, extra])

    log_entry: dict[str, Any] = {
        "genre":               genre,
        "candidate_counts":    avail_counts,
        "target_used":         targets,
        "fallback_notes":      fallback_notes,
        "selected_algorithms": selected["norm_algorithm"].value_counts().to_dict(),
        "selected_count":      int(len(selected)),
    }
    return selected.reset_index(drop=True), log_entry


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _print_diagnostic(genre: str, df: pd.DataFrame) -> None:
    """Print a concise algorithm-distribution table before a fatal exit."""
    sep = "─" * 62
    print(f"\n{sep}")
    print(f"  DIAGNOSTIC: genre = '{genre}'  (total unique candidates: {len(df)})")
    print(sep)
    if not df.empty:
        print(df["norm_algorithm"].value_counts().rename("count").to_string())
    else:
        print("  (empty)")
    print(f"{sep}\n")


# ---------------------------------------------------------------------------
# Step 6 — Write outputs
# ---------------------------------------------------------------------------

def write_outputs(
    selected: pd.DataFrame,
    out_path: str,
    col_map: dict[str, str],
    json_log: dict[str, Any],
) -> None:
    """Write the selected-songs CSV and the JSON diagnostic log.

    Column ordering in the CSV:

    1. Normalised columns (``norm_genre``, ``norm_fake_type``, ``norm_algorithm``,
       ``norm_duration``)
    2. ID columns (``song_id``, ``pair_id`` if present)
    3. Link / path columns
    4. All remaining original columns (nothing is dropped)

    Parameters
    ----------
    selected:
        18-row DataFrame (6 per genre).
    out_path:
        Desired path for the output CSV.
    col_map:
        Logical-to-raw column mapping.
    json_log:
        Full diagnostic dictionary to serialise alongside the CSV.
    """
    out = Path(out_path)

    # Priority columns first
    priority: list[str] = [
        "norm_genre", "norm_fake_type", "norm_algorithm", "norm_duration",
    ]
    for field in ("song_id", "pair_id"):
        raw = col_map.get(field)
        if raw and raw in selected.columns:
            priority.append(raw)

    for col in selected.columns:
        if any(sub in col.lower() for sub in _LINK_SUBSTRINGS):
            if col not in priority:
                priority.append(col)

    ordered = priority + [c for c in selected.columns if c not in priority]
    ordered = [c for c in ordered if c in selected.columns]

    out.parent.mkdir(parents=True, exist_ok=True)
    selected[ordered].to_csv(out, index=False)
    log.info("Wrote %d rows to '%s'.", len(selected), out)

    json_out = out.with_suffix(".json")
    with open(json_out, "w", encoding="utf-8") as f:
        json.dump(json_log, f, indent=2, default=str)
    log.info("Wrote JSON log to '%s'.", json_out)


def print_summary(all_log_entries: list[dict[str, Any]]) -> None:
    """Print a compact per-genre / per-algorithm summary to stdout."""
    width = 66
    print("\n" + "═" * width)
    print("  SELECTION SUMMARY")
    print("═" * width)
    grand_total = 0
    for entry in all_log_entries:
        genre    = entry["genre"]
        algo_d   = entry["selected_algorithms"]
        n        = sum(algo_d.values())
        grand_total += n
        algo_str = "  ".join(f"{a}={v}" for a, v in sorted(algo_d.items()))
        print(f"  {genre:<14} {n:>2} songs   {algo_str}")
        for note in entry.get("fallback_notes", []):
            stripped = note.strip()
            if stripped:
                print(f"  {'':14}   ↳ {stripped}")
    print("─" * width)
    print(f"  {'TOTAL':<14} {grand_total:>2} songs")
    print("═" * width + "\n")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    """Return the CLI argument parser."""
    p = argparse.ArgumentParser(
        prog="sample_sonics",
        description=(
            "Sample a balanced subset from SONICS metadata for a listening study.\n"
            "Selects 6 Full-Fake songs per genre "
            "(pop / electronic / classical), balanced across algorithms."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument(
        "--meta",
        required=True,
        metavar="PATH",
        help="Path to the SONICS metadata CSV.",
    )
    p.add_argument(
        "--out",
        required=True,
        metavar="PATH",
        help=(
            "Output CSV path (e.g. selected_songs.csv). "
            "A JSON log is written alongside with the same basename."
        ),
    )
    p.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for full reproducibility (default: 42).",
    )
    p.add_argument(
        "--min_dur",
        type=float,
        default=120.0,
        metavar="SEC",
        help="Minimum song duration in seconds (default: 120).",
    )
    p.add_argument(
        "--max_dur",
        type=float,
        default=240.0,
        metavar="SEC",
        help="Maximum song duration in seconds (default: 240).",
    )
    return p


def main() -> None:
    """Script entry point."""
    args = build_parser().parse_args()

    # Seed the global NumPy state and create a dedicated Generator
    np.random.seed(args.seed)
    rng = np.random.default_rng(args.seed)

    warnings_log: list[str] = []

    # 1. Load & normalise ────────────────────────────────────────────────────
    df, col_map, load_warnings = load_and_normalize(args.meta)
    warnings_log.extend(load_warnings)

    # 2. Apply hard filters ──────────────────────────────────────────────────
    candidates = filter_candidates(
        df, col_map, args.min_dur, args.max_dur, warnings_log
    )

    # 3. Select per genre ────────────────────────────────────────────────────
    all_selected:    list[pd.DataFrame]   = []
    all_log_entries: list[dict[str, Any]] = []

    for genre in TARGET_GENRES:
        selected, log_entry = select_for_genre(candidates, genre, col_map, rng)
        all_selected.append(selected)
        all_log_entries.append(log_entry)
        log.info(
            "[%s] Final selection (%d songs): %s",
            genre,
            len(selected),
            selected["norm_algorithm"].value_counts().to_dict(),
        )

    final_df = pd.concat(all_selected, ignore_index=True)

    # 4. Write CSV + JSON log ────────────────────────────────────────────────
    json_log: dict[str, Any] = {
        "seed":      args.seed,
        "min_dur":   args.min_dur,
        "max_dur":   args.max_dur,
        "meta_path": str(args.meta),
        "warnings":  warnings_log,
        "genres":    all_log_entries,
    }
    write_outputs(final_df, args.out, col_map, json_log)

    # 5. Console summary ─────────────────────────────────────────────────────
    print_summary(all_log_entries)


if __name__ == "__main__":
    main()
