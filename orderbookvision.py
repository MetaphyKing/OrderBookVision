#!/usr/bin/env python3
"""
OrderBookVision v1.0.0 - LOB Heatmap Generator & Anomaly Detector
==================================================================
Transforms Level 2 order book data into heatmap images and detects
manipulation patterns: layering, spoofing, quote stuffing, wash trading.

Usage:
    python orderbookvision.py demo
    python orderbookvision.py analyze --input lob_data.csv
    python orderbookvision.py heatmap --input lob_data.csv --output-dir ./output
    python orderbookvision.py detect --input lob_data.csv --threshold 40.0

Author: ATLAS (Team Brain Implementation Lead)
Credits: Logan Smith, Metaphy LLC, Team Brain
License: MIT
Version: 1.0.0
Date: 2026-03-10

FINAI FORENSIC SUITE - PRIVATE TOOL
"""

from __future__ import annotations

import argparse
import base64
import csv
import io
import json
import math
import os
import random
import statistics
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple

__version__ = "1.0.0"
__author__ = "ATLAS / Logan Smith / Metaphy LLC"
__tool__ = "OrderBookVision"


# ---------------------------------------------------------------------------
# Core Data Structures
# ---------------------------------------------------------------------------

@dataclass
class LOBSnapshot:
    """One order book event row."""
    timestamp: float
    price: float
    quantity: float
    side: str            # 'BID' or 'ASK'
    action: str          # 'ADD', 'CANCEL', 'MODIFY', 'FILL'
    order_id: str = ""
    bid_qty: float = 0.0
    ask_qty: float = 0.0


@dataclass
class HeatmapConfig:
    """All configurable thresholds and rendering settings."""
    # Heatmap rendering
    time_bins: int = 100
    price_bins: int = 50
    colormap: str = "hot"
    fig_width: int = 16
    fig_height: int = 10
    dpi: int = 150

    # Layering detector
    layering_cancel_ratio: float = 0.7
    layering_min_orders: int = 5
    layering_window_seconds: float = 30.0

    # Spoofing detector
    spoofing_size_multiplier: float = 3.0
    spoofing_cancel_ticks: int = 5

    # Quote stuffing detector
    quote_stuff_burst_multiplier: float = 5.0
    quote_stuff_window_seconds: float = 1.0

    # Wash trading detector
    wash_time_window: float = 2.0
    wash_price_tolerance: float = 0.001

    # Reporting
    min_score: float = 40.0

    @classmethod
    def from_dict(cls, d: dict) -> "HeatmapConfig":
        valid = {f for f in cls.__dataclass_fields__}
        filtered = {k: v for k, v in d.items() if k in valid}
        return cls(**filtered)

    @classmethod
    def from_file(cls, path: str) -> "HeatmapConfig":
        with open(path, encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))


@dataclass
class AnomalyResult:
    """One detected manipulation instance."""
    pattern_type: str
    score: float
    timestamp_start: float
    timestamp_end: float
    price_level: float
    order_ids: List[str] = field(default_factory=list)
    description: str = ""
    evidence: Dict = field(default_factory=dict)


@dataclass
class HeatmapResult:
    """Complete result from one analysis run."""
    image_bytes: bytes
    image_path: str
    matrix: List[List[float]]
    time_axis: List[float]
    price_axis: List[float]
    anomalies: List[AnomalyResult]
    summary_score: float
    metadata: Dict
    input_path: str = ""


# ---------------------------------------------------------------------------
# LOB Parser
# ---------------------------------------------------------------------------

TIMESTAMP_COLS = {"timestamp", "ts", "time", "datetime", "date", "time_ns"}
PRICE_COLS = {"price", "px", "level", "price_level", "p"}
QTY_COLS = {"qty", "quantity", "size", "volume", "amount", "q", "shares"}
SIDE_COLS = {"side", "direction", "type", "order_side"}
ACTION_COLS = {"action", "event", "msg_type", "event_type", "msg"}
ORDER_ID_COLS = {"order_id", "orderid", "id", "oid", "order_key", "ref"}


def _detect_column(headers: List[str], targets: set) -> Optional[int]:
    """Find column index by checking header against known aliases (case-insensitive)."""
    lower = [h.lower().strip() for h in headers]
    for i, h in enumerate(lower):
        if h in targets:
            return i
    for i, h in enumerate(lower):
        for t in targets:
            if t in h:
                return i
    return None


def _parse_timestamp(value: str) -> float:
    """Parse various timestamp formats to Unix float."""
    value = value.strip()
    if not value:
        return 0.0
    # Already a float/int Unix timestamp
    try:
        ts = float(value)
        # Nanosecond timestamps: if value is > 1e12, treat as nanoseconds
        if ts > 1e12:
            return ts / 1e9
        return ts
    except ValueError:
        pass
    # ISO 8601 formats
    for fmt in (
        "%Y-%m-%dT%H:%M:%S.%f%z",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S.%f",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d %H:%M:%S",
        "%Y%m%d%H%M%S",
        "%H:%M:%S.%f",
        "%H:%M:%S",
    ):
        try:
            dt = datetime.strptime(value, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.timestamp()
        except ValueError:
            continue
    return 0.0


def _normalize_side(value: str) -> str:
    v = value.strip().upper()
    if v in {"B", "BUY", "BID", "1", "LONG"}:
        return "BID"
    if v in {"S", "SELL", "ASK", "OFFER", "-1", "SHORT", "0"}:
        return "ASK"
    return v


def _normalize_action(value: str) -> str:
    v = value.strip().upper()
    if v in {"A", "ADD", "NEW", "INSERT", "N", "0"}:
        return "ADD"
    if v in {"C", "CANCEL", "DEL", "DELETE", "REMOVE", "D", "2"}:
        return "CANCEL"
    if v in {"M", "MODIFY", "MOD", "UPDATE", "U", "1"}:
        return "MODIFY"
    if v in {"F", "FILL", "TRADE", "EXEC", "MATCH", "T", "3"}:
        return "FILL"
    return v if v else "ADD"


def parse_csv(path: str) -> List[LOBSnapshot]:
    """Parse CSV file into LOBSnapshot list with flexible column mapping."""
    snapshots: List[LOBSnapshot] = []
    bad_rows = 0

    with open(path, newline="", encoding="utf-8-sig") as fh:
        # Sniff first line to detect headers vs pure data
        sample = fh.read(4096)
        fh.seek(0)
        if not sample.strip():
            return []
        sniffer = csv.Sniffer()
        try:
            has_header = sniffer.has_header(sample)
            dialect = sniffer.sniff(sample)
        except csv.Error:
            return []
        reader = csv.reader(fh, dialect)

        headers: Optional[List[str]] = None
        col_ts = col_price = col_qty = col_side = col_action = col_oid = None

        for row_num, row in enumerate(reader):
            if not row:
                continue
            # First row
            if row_num == 0:
                if has_header:
                    headers = row
                    col_ts = _detect_column(headers, TIMESTAMP_COLS)
                    col_price = _detect_column(headers, PRICE_COLS)
                    col_qty = _detect_column(headers, QTY_COLS)
                    col_side = _detect_column(headers, SIDE_COLS)
                    col_action = _detect_column(headers, ACTION_COLS)
                    col_oid = _detect_column(headers, ORDER_ID_COLS)
                    # Positional fallback if critical columns not found
                    if col_ts is None and len(row) > 0:
                        col_ts = 0
                    if col_price is None and len(row) > 1:
                        col_price = 1
                    if col_qty is None and len(row) > 2:
                        col_qty = 2
                    continue
                else:
                    # No header: positional mapping
                    col_ts, col_price, col_qty = 0, 1, 2
                    col_side = 3 if len(row) > 3 else None
                    col_action = 4 if len(row) > 4 else None
                    col_oid = 5 if len(row) > 5 else None

            try:
                ts = _parse_timestamp(row[col_ts]) if col_ts is not None and col_ts < len(row) else float(row_num)
                price = float(row[col_price]) if col_price is not None and col_price < len(row) else 0.0
                qty = float(row[col_qty]) if col_qty is not None and col_qty < len(row) else 0.0
                side = _normalize_side(row[col_side]) if col_side is not None and col_side < len(row) else "BID"
                action = _normalize_action(row[col_action]) if col_action is not None and col_action < len(row) else "ADD"
                oid = str(row[col_oid]).strip() if col_oid is not None and col_oid < len(row) else f"ORD_{row_num}"

                snapshots.append(LOBSnapshot(
                    timestamp=ts, price=price, quantity=qty,
                    side=side, action=action, order_id=oid,
                ))
            except (ValueError, IndexError):
                bad_rows += 1

    if bad_rows:
        print(f"[WARN] Skipped {bad_rows} malformed rows in {path}", file=sys.stderr)

    return snapshots


def parse_json_lob(path: str) -> List[LOBSnapshot]:
    """Parse JSON or JSON Lines LOB data."""
    snapshots: List[LOBSnapshot] = []

    with open(path, encoding="utf-8") as fh:
        content = fh.read().strip()

    # Try JSON Lines first
    if content.startswith("{") and "\n{" in content:
        rows = [json.loads(line) for line in content.splitlines() if line.strip()]
    else:
        data = json.loads(content)
        rows = data if isinstance(data, list) else [data]

    def _find(d: dict, keys: set) -> str:
        for k in keys:
            if k in d:
                return str(d[k])
            # case-insensitive
            for dk in d:
                if dk.lower() == k.lower():
                    return str(d[dk])
        return ""

    for i, row in enumerate(rows):
        try:
            ts = _parse_timestamp(_find(row, TIMESTAMP_COLS)) or float(i)
            price = float(_find(row, PRICE_COLS) or 0)
            qty = float(_find(row, QTY_COLS) or 0)
            side = _normalize_side(_find(row, SIDE_COLS) or "BID")
            action = _normalize_action(_find(row, ACTION_COLS) or "ADD")
            oid = _find(row, ORDER_ID_COLS) or f"ORD_{i}"
            snapshots.append(LOBSnapshot(
                timestamp=ts, price=price, quantity=qty,
                side=side, action=action, order_id=oid,
            ))
        except (ValueError, KeyError, TypeError):
            pass

    return snapshots


def parse_stdin() -> List[LOBSnapshot]:
    """Parse CSV from stdin."""
    tmpfile = io.StringIO(sys.stdin.read())
    snapshots: List[LOBSnapshot] = []
    reader = csv.DictReader(tmpfile)
    for i, row in enumerate(reader):
        try:
            def get_col(targets: set) -> str:
                for k in row:
                    if k.lower().strip() in targets:
                        return row[k]
                return ""
            ts = _parse_timestamp(get_col(TIMESTAMP_COLS)) or float(i)
            price = float(get_col(PRICE_COLS) or 0)
            qty = float(get_col(QTY_COLS) or 0)
            side = _normalize_side(get_col(SIDE_COLS) or "BID")
            action = _normalize_action(get_col(ACTION_COLS) or "ADD")
            oid = get_col(ORDER_ID_COLS) or f"ORD_{i}"
            snapshots.append(LOBSnapshot(
                timestamp=ts, price=price, quantity=qty,
                side=side, action=action, order_id=oid,
            ))
        except (ValueError, KeyError):
            pass
    return snapshots


def load_snapshots(input_path: Optional[str]) -> List[LOBSnapshot]:
    """Auto-detect format and load LOB data."""
    if input_path is None or input_path == "-":
        return parse_stdin()
    p = Path(input_path)
    if not p.exists():
        print(f"[ERROR] Input file not found: {input_path}", file=sys.stderr)
        sys.exit(1)
    suffix = p.suffix.lower()
    if suffix == ".json" or suffix == ".jsonl":
        return parse_json_lob(input_path)
    return parse_csv(input_path)


# ---------------------------------------------------------------------------
# Heatmap Builder
# ---------------------------------------------------------------------------

def _build_matrix(
    snapshots: List[LOBSnapshot],
    time_bins: int,
    price_bins: int,
) -> Tuple[List[List[float]], List[float], List[float]]:
    """Build price×time volume matrix using delta philosophy (pure accumulation)."""
    if not snapshots:
        return [], [], []

    ts_min = min(s.timestamp for s in snapshots)
    ts_max = max(s.timestamp for s in snapshots)
    p_min = min(s.price for s in snapshots)
    p_max = max(s.price for s in snapshots)

    # Avoid zero-range
    if ts_max == ts_min:
        ts_max = ts_min + 1.0
    if p_max == p_min:
        p_min = p_min * 0.999
        p_max = p_max * 1.001

    t_step = (ts_max - ts_min) / time_bins
    p_step = (p_max - p_min) / price_bins

    matrix = [[0.0] * time_bins for _ in range(price_bins)]

    for s in snapshots:
        ti = min(int((s.timestamp - ts_min) / t_step), time_bins - 1)
        pi = min(int((s.price - p_min) / p_step), price_bins - 1)
        # Accumulate: ADD/MODIFY add volume; CANCEL/FILL subtract
        if s.action in ("ADD", "MODIFY"):
            matrix[pi][ti] += s.quantity
        elif s.action in ("CANCEL", "FILL"):
            matrix[pi][ti] = max(0.0, matrix[pi][ti] - s.quantity)

    time_axis = [ts_min + i * t_step for i in range(time_bins)]
    price_axis = [p_min + i * p_step for i in range(price_bins)]

    return matrix, time_axis, price_axis


def _log_normalize(matrix: List[List[float]]) -> List[List[float]]:
    """Apply log1p normalization to handle volume extremes."""
    return [[math.log1p(v) for v in row] for row in matrix]


def _render_heatmap_matplotlib(
    matrix: List[List[float]],
    time_axis: List[float],
    price_axis: List[float],
    anomalies: List["AnomalyResult"],
    config: HeatmapConfig,
    title: str = "Level 2 Order Book Heatmap",
) -> bytes:
    """Render heatmap PNG using matplotlib. Returns PNG bytes."""
    try:
        import matplotlib
        matplotlib.use("Agg")  # Non-interactive backend
        import matplotlib.pyplot as plt
        import matplotlib.patches as mpatches
        from matplotlib.colors import Normalize
    except ImportError:
        return b""

    normed = _log_normalize(matrix)
    fig, ax = plt.subplots(figsize=(config.fig_width, config.fig_height), dpi=config.dpi)

    # imshow: rows = price (y-axis), cols = time (x-axis)
    im = ax.imshow(
        normed,
        aspect="auto",
        origin="lower",
        cmap=config.colormap,
        interpolation="nearest",
    )

    # Set axis labels using actual timestamps and prices
    n_time_ticks = min(10, len(time_axis))
    n_price_ticks = min(10, len(price_axis))

    t_tick_idx = [int(i * (len(time_axis) - 1) / max(1, n_time_ticks - 1)) for i in range(n_time_ticks)]
    p_tick_idx = [int(i * (len(price_axis) - 1) / max(1, n_price_ticks - 1)) for i in range(n_price_ticks)]

    ax.set_xticks(t_tick_idx)
    ax.set_xticklabels(
        [datetime.fromtimestamp(time_axis[i], tz=timezone.utc).strftime("%H:%M:%S") for i in t_tick_idx],
        rotation=30, ha="right", fontsize=8,
    )
    ax.set_yticks(p_tick_idx)
    ax.set_yticklabels([f"${price_axis[i]:.4f}" for i in p_tick_idx], fontsize=8)

    ax.set_xlabel("Time (UTC)", fontsize=10)
    ax.set_ylabel("Price Level", fontsize=10)
    ax.set_title(title, fontsize=12, fontweight="bold")

    plt.colorbar(im, ax=ax, label="Volume Intensity (log scale)")

    # Overlay anomaly markers
    for anomaly in anomalies:
        if anomaly.score < config.min_score:
            continue
        # Find closest time bin
        if time_axis:
            t_range = time_axis[-1] - time_axis[0]
            if t_range > 0:
                ti = int((anomaly.timestamp_start - time_axis[0]) / (t_range / len(time_axis)))
                ti = max(0, min(ti, len(time_axis) - 1))
            else:
                ti = 0
        else:
            ti = 0

        # Find closest price bin
        if price_axis:
            p_range = price_axis[-1] - price_axis[0]
            if p_range > 0 and anomaly.price_level > 0:
                pi = int((anomaly.price_level - price_axis[0]) / (p_range / len(price_axis)))
                pi = max(0, min(pi, len(price_axis) - 1))
            else:
                pi = len(price_axis) // 2
        else:
            pi = 0

        marker_size = 50 + anomaly.score * 2
        pattern_colors = {
            "LAYERING": "cyan",
            "SPOOFING": "magenta",
            "QUOTE_STUFFING": "yellow",
            "WASH_TRADING": "lime",
        }
        color = pattern_colors.get(anomaly.pattern_type, "white")
        ax.scatter(ti, pi, s=marker_size, c=color, marker="o",
                   alpha=0.8, zorder=5, linewidths=1.5, edgecolors="white")

    # Legend for anomaly markers
    legend_handles = []
    pattern_colors_all = {
        "LAYERING": "cyan",
        "SPOOFING": "magenta",
        "QUOTE_STUFFING": "yellow",
        "WASH_TRADING": "lime",
    }
    detected_types = {a.pattern_type for a in anomalies if a.score >= config.min_score}
    for ptype in sorted(detected_types):
        legend_handles.append(mpatches.Patch(color=pattern_colors_all.get(ptype, "white"), label=ptype))
    if legend_handles:
        ax.legend(handles=legend_handles, loc="upper right", fontsize=8, framealpha=0.7)

    plt.tight_layout()
    buf = io.BytesIO()
    plt.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf.read()


def _render_ascii_heatmap(
    matrix: List[List[float]],
    time_axis: List[float],
    price_axis: List[float],
    anomalies: List["AnomalyResult"],
    config: HeatmapConfig,
) -> str:
    """ASCII fallback when matplotlib unavailable."""
    normed = _log_normalize(matrix)
    max_val = max(max(row) for row in normed) if normed else 1.0

    chars = " .,:;+*#@"  # Low to high volume

    lines = ["OrderBookVision - ASCII Heatmap (install matplotlib for PNG)", ""]
    # Header: time axis
    n_cols = min(len(matrix[0]), 40) if matrix else 0
    n_rows = min(len(matrix), 20)
    col_step = max(1, len(matrix[0]) // n_cols) if n_cols > 0 else 1
    row_step = max(1, len(matrix) // n_rows) if n_rows > 0 else 1

    for ri in range(n_rows - 1, -1, -1):
        real_ri = ri * row_step
        if real_ri >= len(matrix):
            continue
        row = matrix[real_ri]
        price = price_axis[real_ri] if real_ri < len(price_axis) else 0.0
        line_chars = []
        for ci in range(n_cols):
            real_ci = ci * col_step
            if real_ci >= len(row):
                break
            v = normed[real_ri][real_ci] / max_val if max_val > 0 else 0
            char_idx = min(int(v * (len(chars) - 1)), len(chars) - 1)
            line_chars.append(chars[char_idx])
        lines.append(f"${price:8.4f} | {''.join(line_chars)}")

    lines.append("")
    lines.append("Legend: (space)=empty . , : ; + * # @ = low→high volume")

    if anomalies:
        lines.append("")
        lines.append("Detected Anomalies:")
        for a in anomalies[:10]:
            ts_str = datetime.fromtimestamp(a.timestamp_start, tz=timezone.utc).strftime("%H:%M:%S")
            lines.append(f"  [{a.pattern_type}] Score={a.score:.0f} @ ${a.price_level:.4f} t={ts_str}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Anomaly Engine
# ---------------------------------------------------------------------------

class AnomalyEngine:
    """Statistical manipulation pattern detectors (no ML)."""

    def __init__(self, config: HeatmapConfig):
        self.config = config

    def detect_all(self, snapshots: List[LOBSnapshot]) -> List[AnomalyResult]:
        if not snapshots:
            return []
        results = []
        results.extend(self._detect_layering(snapshots))
        results.extend(self._detect_spoofing(snapshots))
        results.extend(self._detect_quote_stuffing(snapshots))
        results.extend(self._detect_wash_trading(snapshots))
        return sorted(results, key=lambda x: x.score, reverse=True)

    def _detect_layering(self, snapshots: List[LOBSnapshot]) -> List[AnomalyResult]:
        """High cancel/add ratio at same price level = layering."""
        results = []
        cfg = self.config
        window = cfg.layering_window_seconds

        if not snapshots:
            return results

        ts_min = min(s.timestamp for s in snapshots)
        ts_max = max(s.timestamp for s in snapshots)
        total_seconds = ts_max - ts_min
        if total_seconds <= 0:
            total_seconds = window

        n_windows = max(1, int(total_seconds / window))

        for w in range(n_windows):
            win_start = ts_min + w * window
            win_end = win_start + window
            win_snaps = [s for s in snapshots if win_start <= s.timestamp < win_end]
            if not win_snaps:
                continue

            # Group by price level (rounded to 4 decimal places)
            by_price: Dict[float, List[LOBSnapshot]] = {}
            for s in win_snaps:
                key = round(s.price, 4)
                by_price.setdefault(key, []).append(s)

            for price, events in by_price.items():
                adds = sum(1 for e in events if e.action == "ADD")
                cancels = sum(1 for e in events if e.action == "CANCEL")

                if adds < cfg.layering_min_orders:
                    continue
                if adds == 0:
                    continue

                ratio = cancels / adds
                if ratio >= cfg.layering_cancel_ratio:
                    score = min(100.0, ratio * 80.0 + (adds / 10.0))
                    oids = list({e.order_id for e in events if e.order_id})[:10]
                    results.append(AnomalyResult(
                        pattern_type="LAYERING",
                        score=score,
                        timestamp_start=win_start,
                        timestamp_end=win_end,
                        price_level=price,
                        order_ids=oids,
                        description=(
                            f"Layering: cancel ratio {ratio:.2f} at ${price:.4f} "
                            f"({adds} adds, {cancels} cancels) in {window}s window"
                        ),
                        evidence={"cancel_ratio": ratio, "add_count": adds, "cancel_count": cancels},
                    ))

        return results

    def _detect_spoofing(self, snapshots: List[LOBSnapshot]) -> List[AnomalyResult]:
        """Large order near BBO that cancels quickly = spoofing."""
        results = []
        cfg = self.config

        if len(snapshots) < 2:
            return results

        all_qty = [s.quantity for s in snapshots if s.quantity > 0]
        if not all_qty:
            return results
        avg_qty = statistics.mean(all_qty)
        threshold_qty = avg_qty * cfg.spoofing_size_multiplier

        # Index snapshots by order_id for fast cancellation lookup
        add_events = [s for s in snapshots if s.action == "ADD" and s.quantity >= threshold_qty]
        cancel_events = {s.order_id: s for s in snapshots if s.action == "CANCEL"}

        for add in add_events:
            if add.order_id in cancel_events:
                cancel = cancel_events[add.order_id]
                time_gap = cancel.timestamp - add.timestamp
                if 0 < time_gap <= cfg.spoofing_cancel_ticks * 1.0:  # 1 sec per tick
                    size_ratio = add.quantity / avg_qty
                    score = min(100.0, size_ratio * 15.0 + (1.0 / max(time_gap, 0.001)) * 5.0)
                    results.append(AnomalyResult(
                        pattern_type="SPOOFING",
                        score=score,
                        timestamp_start=add.timestamp,
                        timestamp_end=cancel.timestamp,
                        price_level=add.price,
                        order_ids=[add.order_id],
                        description=(
                            f"Spoofing: {add.quantity:.0f} units ({size_ratio:.1f}x avg) "
                            f"at ${add.price:.4f}, cancelled in {time_gap:.2f}s"
                        ),
                        evidence={
                            "order_qty": add.quantity,
                            "avg_qty": avg_qty,
                            "size_ratio": size_ratio,
                            "cancel_time_gap": time_gap,
                        },
                    ))

        return results

    def _detect_quote_stuffing(self, snapshots: List[LOBSnapshot]) -> List[AnomalyResult]:
        """Order burst significantly above baseline rate = quote stuffing."""
        results = []
        cfg = self.config
        window = cfg.quote_stuff_window_seconds

        if not snapshots:
            return results

        ts_min = min(s.timestamp for s in snapshots)
        ts_max = max(s.timestamp for s in snapshots)
        total_seconds = max(ts_max - ts_min, 1.0)
        baseline_rate = len(snapshots) / total_seconds  # orders/second

        # Slide window (add +1 to cover tail of data)
        n_windows = max(1, int(math.ceil(total_seconds / window)))
        for w in range(n_windows):
            win_start = ts_min + w * window
            win_end = win_start + window
            count = sum(1 for s in snapshots if win_start <= s.timestamp < win_end)
            rate = count / window
            if rate > cfg.quote_stuff_burst_multiplier * baseline_rate and count > 5:
                burst_ratio = rate / max(baseline_rate, 0.001)
                score = min(100.0, burst_ratio * 12.0)
                results.append(AnomalyResult(
                    pattern_type="QUOTE_STUFFING",
                    score=score,
                    timestamp_start=win_start,
                    timestamp_end=win_end,
                    price_level=0.0,
                    description=(
                        f"Quote stuffing: {count} orders in {window}s window "
                        f"({burst_ratio:.1f}x baseline rate of {baseline_rate:.1f} orders/s)"
                    ),
                    evidence={"window_count": count, "baseline_rate": baseline_rate, "burst_ratio": burst_ratio},
                ))

        return results

    def _detect_wash_trading(self, snapshots: List[LOBSnapshot]) -> List[AnomalyResult]:
        """Offsetting buy+sell at same price in short time = wash trading.

        Uses a FILL-priority approach: only match FILL actions or order_ids that
        appear on both sides (same actor). Falls back to near-simultaneous ADD pairs
        at same price with matching quantity when order_ids are available.
        """
        results = []
        cfg = self.config
        seen_pairs: set = set()

        # Strategy 1: Order IDs that appear on both BID and ASK sides (same actor)
        bid_oids = {s.order_id: s for s in snapshots if s.side == "BID" and s.order_id}
        ask_oids = {s.order_id: s for s in snapshots if s.side == "ASK" and s.order_id}
        cross_oids = set(bid_oids.keys()) & set(ask_oids.keys())

        for oid in cross_oids:
            bid = bid_oids[oid]
            ask = ask_oids[oid]
            time_gap = abs(bid.timestamp - ask.timestamp)
            if time_gap <= cfg.wash_time_window:
                price_diff = abs(bid.price - ask.price) / max(bid.price, 0.0001)
                score = 75.0 + min(20.0, (1.0 / max(time_gap, 0.001)) * 5.0)
                pair_key = (oid, "self")
                if pair_key not in seen_pairs:
                    seen_pairs.add(pair_key)
                    results.append(AnomalyResult(
                        pattern_type="WASH_TRADING",
                        score=score,
                        timestamp_start=min(bid.timestamp, ask.timestamp),
                        timestamp_end=max(bid.timestamp, ask.timestamp),
                        price_level=round((bid.price + ask.price) / 2, 4),
                        order_ids=[bid.order_id, ask.order_id],
                        description=(
                            f"Wash trading: same order ID '{oid}' appears on both BID and ASK side "
                            f"at ${bid.price:.4f}/{ask.price:.4f} within {time_gap:.3f}s"
                        ),
                        evidence={
                            "same_order_id": oid,
                            "bid_price": bid.price,
                            "ask_price": ask.price,
                            "time_gap": time_gap,
                            "price_diff_pct": price_diff * 100,
                        },
                    ))

        # Strategy 2: FILL-only pairs (executed trades that offset each other)
        # Only match FILL actions with matching price/quantity — much stricter
        fill_bids = [s for s in snapshots if s.side == "BID" and s.action == "FILL"]
        fill_asks = [s for s in snapshots if s.side == "ASK" and s.action == "FILL"]

        # Sort by timestamp for efficient windowed matching
        fill_bids.sort(key=lambda s: s.timestamp)
        fill_asks.sort(key=lambda s: s.timestamp)

        ask_pointer = 0
        for bid in fill_bids:
            # Advance pointer to window start
            while ask_pointer < len(fill_asks) and fill_asks[ask_pointer].timestamp < bid.timestamp - cfg.wash_time_window:
                ask_pointer += 1
            # Check asks in window
            for ask in fill_asks[ask_pointer:]:
                if ask.timestamp > bid.timestamp + cfg.wash_time_window:
                    break
                time_gap = abs(bid.timestamp - ask.timestamp)
                price_diff = abs(bid.price - ask.price) / max(bid.price, 0.0001)
                qty_diff = abs(bid.quantity - ask.quantity) / max(bid.quantity, 0.0001)
                # Strict matching: same price tolerance AND very close quantities
                if price_diff > cfg.wash_price_tolerance:
                    continue
                if qty_diff > 0.02:  # Within 2% quantity match
                    continue
                pair_key = frozenset([bid.order_id, ask.order_id])
                if pair_key in seen_pairs:
                    continue
                seen_pairs.add(pair_key)
                score = 60.0 + min(30.0, (1.0 / max(time_gap, 0.001)) * 5.0)
                results.append(AnomalyResult(
                    pattern_type="WASH_TRADING",
                    score=score,
                    timestamp_start=min(bid.timestamp, ask.timestamp),
                    timestamp_end=max(bid.timestamp, ask.timestamp),
                    price_level=round((bid.price + ask.price) / 2, 4),
                    order_ids=[bid.order_id, ask.order_id],
                    description=(
                        f"Wash trading: matched FILL buy+sell {bid.quantity:.0f} units "
                        f"at ~${bid.price:.4f} within {time_gap:.3f}s"
                    ),
                    evidence={
                        "bid_order": bid.order_id,
                        "ask_order": ask.order_id,
                        "time_gap": time_gap,
                        "price_diff_pct": price_diff * 100,
                        "qty_diff_pct": qty_diff * 100,
                    },
                ))

        return results


# ---------------------------------------------------------------------------
# Demo Data Generator
# ---------------------------------------------------------------------------

def generate_demo_data(n_normal: int = 500, seed: int = 42) -> List[LOBSnapshot]:
    """Generate synthetic LOB data with injected manipulation patterns."""
    rng = random.Random(seed)
    snapshots: List[LOBSnapshot] = []
    base_ts = 1_700_000_000.0
    base_price = 100.0
    price = base_price

    # Normal baseline
    order_counter = 0
    for i in range(n_normal):
        price += rng.gauss(0, 0.05)
        price = max(95.0, min(105.0, price))
        ts = base_ts + i * 0.2  # 5 orders/sec
        side = rng.choice(["BID", "ASK"])
        action = rng.choices(["ADD", "CANCEL", "FILL"], weights=[6, 3, 1])[0]
        qty = abs(rng.gauss(50, 15))
        order_counter += 1
        snapshots.append(LOBSnapshot(
            timestamp=ts, price=round(price, 4), quantity=round(qty, 2),
            side=side, action=action, order_id=f"ORD_{order_counter:05d}",
        ))

    t_offset = base_ts + n_normal * 0.2

    # Inject LAYERING: 12 adds at same price, 10 cancels
    for i in range(12):
        order_counter += 1
        snapshots.append(LOBSnapshot(
            timestamp=t_offset + i * 0.1, price=100.25, quantity=50.0,
            side="BID", action="ADD", order_id=f"LAYER_{order_counter:05d}",
        ))
    for i in range(10):
        snapshots.append(LOBSnapshot(
            timestamp=t_offset + 1.5 + i * 0.1, price=100.25, quantity=50.0,
            side="BID", action="CANCEL", order_id=f"LAYER_{order_counter - 10 + i:05d}",
        ))
    t_offset += 5.0

    # Inject SPOOFING: huge order, then cancel quickly
    order_counter += 1
    spoof_id = f"SPOOF_{order_counter:05d}"
    snapshots.append(LOBSnapshot(
        timestamp=t_offset, price=100.50, quantity=2000.0,
        side="ASK", action="ADD", order_id=spoof_id,
    ))
    snapshots.append(LOBSnapshot(
        timestamp=t_offset + 1.5, price=100.50, quantity=2000.0,
        side="ASK", action="CANCEL", order_id=spoof_id,
    ))
    t_offset += 10.0

    # Inject QUOTE STUFFING: 60 orders in 0.5s
    for i in range(60):
        order_counter += 1
        snapshots.append(LOBSnapshot(
            timestamp=t_offset + i * (0.5 / 60), price=100.0 + rng.uniform(-0.1, 0.1),
            quantity=10.0, side=rng.choice(["BID", "ASK"]),
            action="ADD", order_id=f"QS_{order_counter:05d}",
        ))
    t_offset += 15.0

    # Inject WASH TRADING: matching buy+sell same price
    order_counter += 1
    wash_price = 100.75
    wash_qty = 100.0
    snapshots.append(LOBSnapshot(
        timestamp=t_offset, price=wash_price, quantity=wash_qty,
        side="BID", action="FILL", order_id=f"WASH_BUY_{order_counter:05d}",
    ))
    snapshots.append(LOBSnapshot(
        timestamp=t_offset + 0.3, price=wash_price, quantity=wash_qty,
        side="ASK", action="FILL", order_id=f"WASH_SELL_{order_counter:05d}",
    ))

    # Sort by timestamp
    snapshots.sort(key=lambda s: s.timestamp)
    return snapshots


# ---------------------------------------------------------------------------
# Exporters
# ---------------------------------------------------------------------------

def export_json_report(result: HeatmapResult, output_dir: str, prefix: str) -> str:
    """Export full analysis report as JSON."""
    path = os.path.join(output_dir, f"{prefix}_report.json")

    anomalies_data = []
    for a in result.anomalies:
        d = asdict(a)
        # Convert timestamp to ISO8601 for readability
        d["timestamp_start_iso"] = datetime.fromtimestamp(a.timestamp_start, tz=timezone.utc).isoformat()
        d["timestamp_end_iso"] = datetime.fromtimestamp(a.timestamp_end, tz=timezone.utc).isoformat()
        anomalies_data.append(d)

    report = {
        "version": "1.0",
        "tool": "OrderBookVision",
        "tool_version": __version__,
        "generated": datetime.now(tz=timezone.utc).isoformat(),
        "input_file": result.input_path,
        "summary": {
            "total_snapshots": len(result.matrix[0]) if result.matrix else 0,
            "time_range": {
                "start": result.time_axis[0] if result.time_axis else 0,
                "end": result.time_axis[-1] if result.time_axis else 0,
                "start_iso": datetime.fromtimestamp(result.time_axis[0], tz=timezone.utc).isoformat() if result.time_axis else "",
                "end_iso": datetime.fromtimestamp(result.time_axis[-1], tz=timezone.utc).isoformat() if result.time_axis else "",
            },
            "price_range": {
                "min": result.price_axis[0] if result.price_axis else 0,
                "max": result.price_axis[-1] if result.price_axis else 0,
            },
            "overall_suspicion_score": result.summary_score,
            "anomaly_count": len(result.anomalies),
            "anomaly_types": list({a.pattern_type for a in result.anomalies}),
        },
        "anomalies": anomalies_data,
        "heatmap_file": result.image_path if result.image_path else None,
        "metadata": result.metadata,
    }

    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    return path


def export_csv_timeline(result: HeatmapResult, output_dir: str, prefix: str) -> str:
    """Export anomaly timeline as CSV."""
    path = os.path.join(output_dir, f"{prefix}_anomalies.csv")

    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "pattern_type", "score", "timestamp_start", "timestamp_end",
            "timestamp_start_iso", "price_level", "description", "order_ids",
        ])
        for a in result.anomalies:
            writer.writerow([
                a.pattern_type, f"{a.score:.2f}",
                a.timestamp_start, a.timestamp_end,
                datetime.fromtimestamp(a.timestamp_start, tz=timezone.utc).isoformat(),
                a.price_level, a.description,
                "|".join(a.order_ids),
            ])
    return path


def export_iw3d(result: HeatmapResult, output_dir: str, prefix: str) -> str:
    """Export InvestigationWeb3D compatible EVIDENCE nodes."""
    path = os.path.join(output_dir, f"{prefix}_iw3d.json")

    nodes = []
    for i, a in enumerate(result.anomalies):
        node_id = f"OBV_{a.pattern_type}_{int(a.timestamp_start)}"
        ts_iso = datetime.fromtimestamp(a.timestamp_start, tz=timezone.utc).isoformat()

        # Embed heatmap as base64 if available and this is a high-score anomaly
        heatmap_b64 = ""
        if result.image_bytes and a.score >= 70.0:
            heatmap_b64 = base64.b64encode(result.image_bytes).decode()[:500] + "..."  # Truncated for IW3D

        nodes.append({
            "id": node_id,
            "type": "EVIDENCE",
            "label": f"{a.pattern_type} (Score: {a.score:.0f})",
            "properties": {
                "pattern": a.pattern_type,
                "score": a.score,
                "price_level": a.price_level,
                "time_window": f"{ts_iso} to {datetime.fromtimestamp(a.timestamp_end, tz=timezone.utc).isoformat()}",
                "description": a.description,
                "order_ids": a.order_ids,
                "evidence": a.evidence,
                "source_tool": "OrderBookVision",
                "source_version": __version__,
                "heatmap_thumbnail": heatmap_b64,
            },
        })

    export_data = {
        "iw3d_version": "1.0",
        "source_tool": "OrderBookVision",
        "generated": datetime.now(tz=timezone.utc).isoformat(),
        "overall_score": result.summary_score,
        "nodes": nodes,
        "edges": [],
        "note": "Import into InvestigationWeb3D to add EVIDENCE nodes to your investigation graph",
    }

    with open(path, "w", encoding="utf-8") as fh:
        json.dump(export_data, fh, indent=2)
    return path


def export_temporal_forensics(result: HeatmapResult, output_dir: str, prefix: str) -> str:
    """Export TemporalForensics compatible pattern timestamps."""
    path = os.path.join(output_dir, f"{prefix}_tf.json")

    patterns = []
    for i, a in enumerate(result.anomalies):
        patterns.append({
            "pattern_id": f"{a.pattern_type}_{i+1:03d}",
            "pattern_type": a.pattern_type,
            "timestamps": [a.timestamp_start, a.timestamp_end],
            "score": a.score,
            "metadata": {
                "price_level": a.price_level,
                "description": a.description,
                **a.evidence,
            },
        })

    tf_export = {
        "tf_version": "1.0",
        "source_tool": "OrderBookVision",
        "series_name": "LOB_Anomalies",
        "generated": datetime.now(tz=timezone.utc).isoformat(),
        "patterns": patterns,
        "note": "Import into TemporalForensics to scan for recurring manipulation patterns",
    }

    with open(path, "w", encoding="utf-8") as fh:
        json.dump(tf_export, fh, indent=2)
    return path


# ---------------------------------------------------------------------------
# Main Analysis Orchestrator
# ---------------------------------------------------------------------------

def analyze(
    snapshots: List[LOBSnapshot],
    config: HeatmapConfig,
    input_path: str = "",
    output_dir: str = "./output",
    prefix: str = "lob_analysis",
    generate_heatmap: bool = True,
    run_detection: bool = True,
    output_formats: Optional[List[str]] = None,
    verbose: bool = False,
) -> HeatmapResult:
    """Full analysis pipeline: parse → matrix → detect → export."""
    os.makedirs(output_dir, exist_ok=True)

    if not snapshots:
        print("[ERROR] No data to analyze", file=sys.stderr)
        sys.exit(0)

    if verbose:
        print(f"[INFO] Loaded {len(snapshots)} snapshots from {input_path or 'stdin'}")

    # Build matrix
    if verbose:
        print("[INFO] Building price×time volume matrix...")
    t0 = time.time()
    matrix, time_axis, price_axis = _build_matrix(snapshots, config.time_bins, config.price_bins)
    if verbose:
        print(f"[INFO] Matrix built in {time.time()-t0:.2f}s ({config.price_bins}×{config.time_bins})")

    # Run detection
    anomalies: List[AnomalyResult] = []
    if run_detection:
        if verbose:
            print("[INFO] Running anomaly detection (4 pattern types)...")
        engine = AnomalyEngine(config)
        all_anomalies = engine.detect_all(snapshots)
        anomalies = [a for a in all_anomalies if a.score >= config.min_score]
        if verbose:
            print(f"[INFO] Detected {len(anomalies)} anomalies above score {config.min_score}")

    # Calculate summary score
    summary_score = max((a.score for a in anomalies), default=0.0)

    # Generate heatmap
    image_bytes = b""
    image_path = ""
    ascii_output = ""

    if generate_heatmap:
        if verbose:
            print("[INFO] Rendering heatmap...")

        title = f"LOB Heatmap - Score: {summary_score:.0f}/100"
        if input_path:
            title += f" | {os.path.basename(input_path)}"

        image_bytes = _render_heatmap_matplotlib(matrix, time_axis, price_axis, anomalies, config, title)
        if image_bytes:
            image_path = os.path.join(output_dir, f"{prefix}_heatmap.png")
            with open(image_path, "wb") as fh:
                fh.write(image_bytes)
            if verbose:
                print(f"[INFO] Heatmap saved: {image_path}")
        else:
            # ASCII fallback
            ascii_output = _render_ascii_heatmap(matrix, time_axis, price_axis, anomalies, config)
            ascii_path = os.path.join(output_dir, f"{prefix}_heatmap.txt")
            with open(ascii_path, "w", encoding="utf-8") as fh:
                fh.write(ascii_output)
            image_path = ascii_path
            print("[WARN] matplotlib not available; ASCII heatmap generated instead", file=sys.stderr)
            print("[WARN] Install matplotlib: pip install matplotlib", file=sys.stderr)

    metadata = {
        "input_path": input_path,
        "snapshot_count": len(snapshots),
        "analysis_timestamp": datetime.now(tz=timezone.utc).isoformat(),
        "config": asdict(config),
        "has_matplotlib": bool(image_bytes),
        "build_by": "ATLAS / OrderBookVision v1.0.0",
    }

    result = HeatmapResult(
        image_bytes=image_bytes,
        image_path=image_path,
        matrix=matrix,
        time_axis=time_axis,
        price_axis=price_axis,
        anomalies=anomalies,
        summary_score=summary_score,
        metadata=metadata,
        input_path=input_path,
    )

    # Export
    formats = output_formats or ["all"]
    exported = []

    if "all" in formats or "json" in formats:
        p = export_json_report(result, output_dir, prefix)
        exported.append(p)

    if "all" in formats or "csv" in formats:
        p = export_csv_timeline(result, output_dir, prefix)
        exported.append(p)

    if "all" in formats or "iw3d" in formats:
        p = export_iw3d(result, output_dir, prefix)
        exported.append(p)

    if "all" in formats or "tf" in formats:
        p = export_temporal_forensics(result, output_dir, prefix)
        exported.append(p)

    if verbose:
        print(f"[INFO] Exported {len(exported)} files to {output_dir}")

    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _print_summary(result: HeatmapResult, quiet: bool = False) -> None:
    """Print analysis summary to stdout."""
    if quiet:
        return
    score = result.summary_score
    n_anomalies = len(result.anomalies)

    rating = "CLEAN" if score < 30 else ("SUSPICIOUS" if score < 60 else ("HIGH ALERT" if score < 80 else "CRITICAL"))

    print("\n" + "=" * 60)
    print(f"  OrderBookVision Analysis Complete")
    print("=" * 60)
    print(f"  Overall Suspicion Score: {score:.1f}/100  [{rating}]")
    print(f"  Anomalies Detected:      {n_anomalies}")

    if result.anomalies:
        counts: Dict[str, int] = {}
        for a in result.anomalies:
            counts[a.pattern_type] = counts.get(a.pattern_type, 0) + 1
        for ptype, count in sorted(counts.items()):
            print(f"    - {ptype}: {count} instance(s)")

    if result.image_path:
        print(f"  Heatmap:   {result.image_path}")
    print("=" * 60)

    if result.anomalies:
        print("\nTop Anomalies:")
        for a in result.anomalies[:5]:
            ts = datetime.fromtimestamp(a.timestamp_start, tz=timezone.utc).strftime("%H:%M:%S")
            price_str = f"@${a.price_level:.4f}" if a.price_level else ""
            print(f"  [{a.score:5.1f}] {a.pattern_type:<15} {price_str:<12} t={ts}  {a.description[:60]}")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="orderbookvision",
        description="OrderBookVision - LOB Heatmap Generator & Anomaly Detector",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python orderbookvision.py demo
  python orderbookvision.py analyze --input lob.csv --verbose
  python orderbookvision.py heatmap --input lob.csv --output-dir ./charts
  python orderbookvision.py detect --input lob.csv --threshold 50
  python orderbookvision.py validate --input lob.csv
  cat lob.csv | python orderbookvision.py analyze --input -
        """,
    )
    parser.add_argument("--version", action="version", version=f"OrderBookVision {__version__}")

    sub = parser.add_subparsers(dest="command")

    # Shared input/output arguments
    def add_io_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("--input", "-i", default=None, help="Input file (CSV or JSON). Use - for stdin.")
        p.add_argument("--output-dir", "-o", default="./output", help="Output directory (default: ./output)")
        p.add_argument("--prefix", "-p", default="lob_analysis", help="Output filename prefix")
        p.add_argument("--config", default=None, help="Path to JSON config file")
        p.add_argument("--verbose", "-v", action="store_true", help="Show progress")
        p.add_argument("--quiet", "-q", action="store_true", help="Suppress all output except errors")

    def add_heatmap_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("--time-bins", type=int, default=100, help="Time resolution (default: 100)")
        p.add_argument("--price-bins", type=int, default=50, help="Price resolution (default: 50)")
        p.add_argument("--colormap", default="hot", help="Matplotlib colormap (default: hot)")

    def add_detect_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("--threshold", type=float, default=40.0, help="Min anomaly score (default: 40.0)")
        p.add_argument("--layering-ratio", type=float, default=0.7, help="Layering cancel ratio threshold")
        p.add_argument("--spoof-multiplier", type=float, default=3.0, help="Spoof order size multiplier")

    # analyze command
    p_analyze = sub.add_parser("analyze", help="Full analysis: heatmap + anomaly detection")
    add_io_args(p_analyze)
    add_heatmap_args(p_analyze)
    add_detect_args(p_analyze)
    p_analyze.add_argument("--no-heatmap", action="store_true", help="Skip heatmap generation")
    p_analyze.add_argument("--no-detect", action="store_true", help="Skip anomaly detection")
    p_analyze.add_argument("--format", default="all", help="Output formats: all,json,csv,png,iw3d,tf")

    # heatmap command
    p_heatmap = sub.add_parser("heatmap", help="Generate heatmap only")
    add_io_args(p_heatmap)
    add_heatmap_args(p_heatmap)

    # detect command
    p_detect = sub.add_parser("detect", help="Run anomaly detection only")
    add_io_args(p_detect)
    add_detect_args(p_detect)

    # demo command
    p_demo = sub.add_parser("demo", help="Run analysis on synthetic LOB data")
    p_demo.add_argument("--output-dir", "-o", default="./output", help="Output directory")
    p_demo.add_argument("--prefix", "-p", default="demo_analysis", help="Output filename prefix")
    p_demo.add_argument("--rows", type=int, default=500, help="Normal rows to generate (default: 500)")
    p_demo.add_argument("--verbose", "-v", action="store_true")
    p_demo.add_argument("--quiet", "-q", action="store_true")

    # validate command
    p_validate = sub.add_parser("validate", help="Validate input file format")
    p_validate.add_argument("--input", "-i", required=True, help="Input file to validate")
    p_validate.add_argument("--verbose", "-v", action="store_true")

    return parser


def _config_from_args(args: argparse.Namespace) -> HeatmapConfig:
    """Build HeatmapConfig from parsed CLI args."""
    cfg = HeatmapConfig()

    # Load from file first
    if hasattr(args, "config") and args.config:
        cfg = HeatmapConfig.from_file(args.config)

    # CLI overrides
    if hasattr(args, "time_bins") and args.time_bins:
        cfg.time_bins = args.time_bins
    if hasattr(args, "price_bins") and args.price_bins:
        cfg.price_bins = args.price_bins
    if hasattr(args, "colormap") and args.colormap:
        cfg.colormap = args.colormap
    if hasattr(args, "threshold") and args.threshold is not None:
        cfg.min_score = args.threshold
    if hasattr(args, "layering_ratio") and args.layering_ratio is not None:
        cfg.layering_cancel_ratio = args.layering_ratio
    if hasattr(args, "spoof_multiplier") and args.spoof_multiplier is not None:
        cfg.spoofing_size_multiplier = args.spoof_multiplier

    return cfg


def cmd_analyze(args: argparse.Namespace) -> None:
    config = _config_from_args(args)
    snapshots = load_snapshots(args.input)
    if not snapshots:
        print("[ERROR] No valid data loaded.", file=sys.stderr)
        sys.exit(1)
    formats = args.format.split(",") if args.format else ["all"]
    result = analyze(
        snapshots=snapshots,
        config=config,
        input_path=args.input or "-",
        output_dir=args.output_dir,
        prefix=args.prefix,
        generate_heatmap=not args.no_heatmap,
        run_detection=not args.no_detect,
        output_formats=formats,
        verbose=args.verbose,
    )
    _print_summary(result, quiet=args.quiet)


def cmd_heatmap(args: argparse.Namespace) -> None:
    config = _config_from_args(args)
    snapshots = load_snapshots(args.input)
    result = analyze(
        snapshots=snapshots,
        config=config,
        input_path=args.input or "-",
        output_dir=args.output_dir,
        prefix=args.prefix,
        generate_heatmap=True,
        run_detection=False,
        verbose=args.verbose,
    )
    if not args.quiet and result.image_path:
        print(f"Heatmap saved: {result.image_path}")


def cmd_detect(args: argparse.Namespace) -> None:
    config = _config_from_args(args)
    snapshots = load_snapshots(args.input)
    result = analyze(
        snapshots=snapshots,
        config=config,
        input_path=args.input or "-",
        output_dir=args.output_dir,
        prefix=args.prefix,
        generate_heatmap=False,
        run_detection=True,
        verbose=args.verbose,
    )
    _print_summary(result, quiet=args.quiet)


def cmd_demo(args: argparse.Namespace) -> None:
    if not args.quiet:
        print(f"Generating synthetic LOB data ({args.rows} normal rows + 4 manipulation patterns)...")
    snapshots = generate_demo_data(n_normal=args.rows)
    config = HeatmapConfig()
    result = analyze(
        snapshots=snapshots,
        config=config,
        input_path="[SYNTHETIC_DEMO]",
        output_dir=args.output_dir,
        prefix=args.prefix,
        generate_heatmap=True,
        run_detection=True,
        verbose=args.verbose,
    )
    _print_summary(result, quiet=args.quiet)
    if not args.quiet:
        print(f"\nDemo complete! {len(result.anomalies)} anomalies detected in synthetic data.")
        print(f"Output directory: {args.output_dir}")


def cmd_validate(args: argparse.Namespace) -> None:
    path = args.input
    if not os.path.exists(path):
        print(f"[ERROR] File not found: {path}", file=sys.stderr)
        sys.exit(1)
    try:
        snapshots = load_snapshots(path)
        print(f"[OK] Loaded {len(snapshots)} snapshots from {path}")
        if snapshots:
            first = snapshots[0]
            print(f"  First row: ts={first.timestamp:.3f} price={first.price} "
                  f"qty={first.quantity} side={first.side} action={first.action}")
            ts_range = snapshots[-1].timestamp - snapshots[0].timestamp
            prices = [s.price for s in snapshots]
            print(f"  Time range: {ts_range:.1f}s")
            print(f"  Price range: ${min(prices):.4f} - ${max(prices):.4f}")
            print(f"  Actions: " + ", ".join(f"{a}: {sum(1 for s in snapshots if s.action==a)}"
                                             for a in ["ADD", "CANCEL", "MODIFY", "FILL"]))
        else:
            print("[WARN] File loaded but no rows parsed", file=sys.stderr)
            sys.exit(1)
    except Exception as exc:
        print(f"[ERROR] Validation failed: {exc}", file=sys.stderr)
        sys.exit(1)


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    dispatch = {
        "analyze": cmd_analyze,
        "heatmap": cmd_heatmap,
        "detect": cmd_detect,
        "demo": cmd_demo,
        "validate": cmd_validate,
    }

    handler = dispatch.get(args.command)
    if handler:
        handler(args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
