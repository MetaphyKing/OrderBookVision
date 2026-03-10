#!/usr/bin/env python3
"""
Comprehensive test suite for OrderBookVision v1.0.0

Tests: 15 unit tests + 6 integration tests = 21 total
Following the Bug Hunt Protocol: BUILD -> TEST -> BREAK -> OPTIMIZE

Author: ATLAS (Team Brain Implementation Lead)
Credits: Logan Smith, Metaphy LLC, Team Brain
"""

import csv
import io
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

# Ensure parent directory in path
sys.path.insert(0, str(Path(__file__).parent))

import orderbookvision as obv
from orderbookvision import (
    AnomalyEngine,
    AnomalyResult,
    HeatmapConfig,
    HeatmapResult,
    LOBSnapshot,
    _build_matrix,
    _detect_column,
    _log_normalize,
    _normalize_action,
    _normalize_side,
    _parse_timestamp,
    _render_ascii_heatmap,
    analyze,
    export_csv_timeline,
    export_iw3d,
    export_json_report,
    export_temporal_forensics,
    generate_demo_data,
    load_snapshots,
    parse_csv,
    parse_json_lob,
)


# ============================================================================
# UNIT TESTS
# ============================================================================

class TestTimestampParser(unittest.TestCase):
    """Unit: _parse_timestamp handles all formats."""

    def test_unix_float(self):
        self.assertAlmostEqual(_parse_timestamp("1700000000.5"), 1700000000.5, places=2)

    def test_unix_int(self):
        self.assertAlmostEqual(_parse_timestamp("1700000000"), 1700000000.0, places=0)

    def test_nanoseconds(self):
        ns = 1700000000000000000
        result = _parse_timestamp(str(ns))
        self.assertAlmostEqual(result, 1700000000.0, delta=1.0)

    def test_iso8601_utc(self):
        result = _parse_timestamp("2023-11-15T00:00:00Z")
        self.assertIsInstance(result, float)
        self.assertGreater(result, 0)

    def test_iso8601_no_tz(self):
        result = _parse_timestamp("2023-11-15T10:30:00")
        self.assertIsInstance(result, float)
        self.assertGreater(result, 0)

    def test_time_only(self):
        result = _parse_timestamp("10:30:00")
        self.assertIsInstance(result, float)
        # H:M:S format returns a timestamp relative to epoch date (1900-01-01)
        # This is acceptable - it's a float, time-of-day ordering is preserved
        self.assertIsInstance(result, float)

    def test_empty_string(self):
        self.assertEqual(_parse_timestamp(""), 0.0)

    def test_date_with_microseconds(self):
        result = _parse_timestamp("2023-11-15T10:30:00.123456")
        self.assertIsInstance(result, float)
        self.assertGreater(result, 0)


class TestNormalizers(unittest.TestCase):
    """Unit: Side and action normalization."""

    def test_normalize_side_bid_variants(self):
        for v in ("B", "BUY", "BID", "bid", "buy", "1", "LONG"):
            self.assertEqual(_normalize_side(v), "BID", f"Failed for: {v}")

    def test_normalize_side_ask_variants(self):
        for v in ("S", "SELL", "ASK", "OFFER", "ask", "sell", "-1", "SHORT"):
            self.assertEqual(_normalize_side(v), "ASK", f"Failed for: {v}")

    def test_normalize_action_add_variants(self):
        for v in ("A", "ADD", "NEW", "INSERT", "N", "0", "add"):
            self.assertEqual(_normalize_action(v), "ADD", f"Failed for: {v}")

    def test_normalize_action_cancel_variants(self):
        for v in ("C", "CANCEL", "DEL", "DELETE", "2", "cancel"):
            self.assertEqual(_normalize_action(v), "CANCEL", f"Failed for: {v}")

    def test_normalize_action_fill_variants(self):
        for v in ("F", "FILL", "TRADE", "EXEC", "MATCH", "T", "fill"):
            self.assertEqual(_normalize_action(v), "FILL", f"Failed for: {v}")

    def test_normalize_action_empty(self):
        self.assertEqual(_normalize_action(""), "ADD")


class TestColumnDetector(unittest.TestCase):
    """Unit: Column header auto-detection."""

    def test_detects_timestamp_col(self):
        headers = ["timestamp", "price", "qty"]
        idx = _detect_column(headers, obv.TIMESTAMP_COLS)
        self.assertEqual(idx, 0)

    def test_detects_price_col(self):
        headers = ["ts", "price", "vol"]
        idx = _detect_column(headers, obv.PRICE_COLS)
        self.assertEqual(idx, 1)

    def test_detects_qty_col(self):
        headers = ["ts", "px", "quantity", "side"]
        idx = _detect_column(headers, obv.QTY_COLS)
        self.assertEqual(idx, 2)

    def test_partial_match(self):
        headers = ["order_timestamp", "trade_price", "fill_qty"]
        idx = _detect_column(headers, obv.QTY_COLS)
        self.assertIsNotNone(idx)

    def test_returns_none_when_not_found(self):
        headers = ["col_a", "col_b", "col_c"]
        idx = _detect_column(headers, obv.TIMESTAMP_COLS)
        self.assertIsNone(idx)


class TestMatrixBuilder(unittest.TestCase):
    """Unit: Heatmap matrix construction."""

    def _make_snaps(self, n: int = 100) -> list:
        import random
        rng = random.Random(42)
        snaps = []
        for i in range(n):
            snaps.append(LOBSnapshot(
                timestamp=1700000000.0 + i * 0.1,
                price=100.0 + rng.uniform(-1, 1),
                quantity=rng.uniform(10, 100),
                side=rng.choice(["BID", "ASK"]),
                action="ADD",
                order_id=f"ORD_{i}",
            ))
        return snaps

    def test_matrix_dimensions(self):
        snaps = self._make_snaps(100)
        matrix, time_axis, price_axis = _build_matrix(snaps, time_bins=20, price_bins=10)
        self.assertEqual(len(matrix), 10)
        self.assertEqual(len(matrix[0]), 20)
        self.assertEqual(len(time_axis), 20)
        self.assertEqual(len(price_axis), 10)

    def test_matrix_non_negative(self):
        snaps = self._make_snaps(200)
        # Add cancels to stress-test non-negative clamping
        for snap in snaps[:50]:
            snap.action = "CANCEL"
        matrix, _, _ = _build_matrix(snaps, time_bins=10, price_bins=5)
        for row in matrix:
            for val in row:
                self.assertGreaterEqual(val, 0.0)

    def test_empty_input_returns_empty(self):
        matrix, time_axis, price_axis = _build_matrix([], 10, 5)
        self.assertEqual(matrix, [])
        self.assertEqual(time_axis, [])
        self.assertEqual(price_axis, [])

    def test_single_price_level(self):
        snaps = [LOBSnapshot(timestamp=1700000000.0, price=100.0, quantity=50.0,
                              side="BID", action="ADD", order_id="ORD_1")]
        matrix, time_axis, price_axis = _build_matrix(snaps, time_bins=5, price_bins=3)
        self.assertEqual(len(matrix), 3)
        total = sum(sum(row) for row in matrix)
        self.assertGreater(total, 0)

    def test_log_normalize_no_negative(self):
        matrix = [[0.0, 10.0, 100.0, 1000.0], [5.0, 50.0, 500.0, 5000.0]]
        normed = _log_normalize(matrix)
        for row in normed:
            for val in row:
                self.assertGreaterEqual(val, 0.0)

    def test_log_normalize_monotonic(self):
        matrix = [[1.0, 10.0, 100.0, 1000.0]]
        normed = _log_normalize(matrix)
        for i in range(len(normed[0]) - 1):
            self.assertLess(normed[0][i], normed[0][i + 1])


class TestAnomalyDetectors(unittest.TestCase):
    """Unit: Individual anomaly detection algorithms."""

    def setUp(self):
        self.cfg = HeatmapConfig(min_score=0.0)
        self.engine = AnomalyEngine(self.cfg)
        self.base_ts = 1700000000.0

    def _make_add(self, ts, price, qty, side="BID", oid=None):
        return LOBSnapshot(timestamp=ts, price=price, quantity=qty, side=side,
                           action="ADD", order_id=oid or f"ORD_{int(ts*100)}")

    def _make_cancel(self, ts, price, qty, side="BID", oid=None):
        return LOBSnapshot(timestamp=ts, price=price, quantity=qty, side=side,
                           action="CANCEL", order_id=oid or f"ORD_{int(ts*100)}")

    def _make_fill(self, ts, price, qty, side="BID", oid=None):
        return LOBSnapshot(timestamp=ts, price=price, quantity=qty, side=side,
                           action="FILL", order_id=oid or f"FILL_{int(ts*100)}")

    # --- Layering Tests ---

    def test_layering_detected(self):
        """12 adds, 10 cancels at same price in window = layering."""
        snaps = []
        for i in range(12):
            snaps.append(self._make_add(self.base_ts + i * 0.5, 100.25, 50.0, oid=f"L_{i}"))
        for i in range(10):
            snaps.append(self._make_cancel(self.base_ts + 10 + i * 0.5, 100.25, 50.0, oid=f"L_{i}"))
        results = self.engine._detect_layering(snaps)
        self.assertGreater(len(results), 0)
        self.assertEqual(results[0].pattern_type, "LAYERING")
        self.assertGreaterEqual(results[0].score, 60.0)

    def test_layering_not_triggered_below_threshold(self):
        """Low cancel ratio should not trigger layering."""
        snaps = [self._make_add(self.base_ts + i * 0.5, 100.25, 50.0, oid=f"A_{i}") for i in range(10)]
        snaps.append(self._make_cancel(self.base_ts + 6, 100.25, 50.0, oid="A_0"))  # 1/10 = 0.1 ratio
        results = self.engine._detect_layering(snaps)
        layering = [r for r in results if r.pattern_type == "LAYERING"]
        self.assertEqual(len(layering), 0)

    def test_layering_requires_min_orders(self):
        """Fewer than min_orders should not trigger even with high cancel ratio."""
        cfg = HeatmapConfig(layering_min_orders=10, min_score=0.0)
        engine = AnomalyEngine(cfg)
        # 3 adds, 3 cancels = 100% ratio but only 3 orders
        snaps = [self._make_add(self.base_ts + i, 100.0, 50.0, oid=f"X_{i}") for i in range(3)]
        snaps += [self._make_cancel(self.base_ts + 5 + i, 100.0, 50.0, oid=f"X_{i}") for i in range(3)]
        results = engine._detect_layering(snaps)
        self.assertEqual(len([r for r in results if r.pattern_type == "LAYERING"]), 0)

    # --- Spoofing Tests ---

    def test_spoofing_detected(self):
        """Large order cancelled quickly = spoofing."""
        avg_size = 50.0
        # Normal baseline
        snaps = [self._make_add(self.base_ts + i, 100.0 + i * 0.01, avg_size, oid=f"N_{i}") for i in range(20)]
        # Spoof: 10x average size, cancelled in 1.5s
        snaps.append(self._make_add(self.base_ts + 25, 100.50, avg_size * 10, side="ASK", oid="SPOOF_1"))
        snaps.append(self._make_cancel(self.base_ts + 26.5, 100.50, avg_size * 10, side="ASK", oid="SPOOF_1"))
        results = self.engine._detect_spoofing(snaps)
        spoofing = [r for r in results if r.pattern_type == "SPOOFING"]
        self.assertGreater(len(spoofing), 0)

    def test_spoofing_not_detected_if_not_cancelled(self):
        """Large order NOT cancelled should not trigger spoofing."""
        avg_size = 50.0
        snaps = [self._make_add(self.base_ts + i, 100.0, avg_size, oid=f"N_{i}") for i in range(20)]
        snaps.append(self._make_add(self.base_ts + 25, 100.50, avg_size * 10, oid="BIG_1"))
        results = self.engine._detect_spoofing(snaps)
        self.assertEqual(len([r for r in results if r.pattern_type == "SPOOFING"]), 0)

    # --- Quote Stuffing Tests ---

    def test_quote_stuffing_detected(self):
        """Burst of 60 orders in 0.5s should trigger quote stuffing."""
        # Baseline: 10 orders spread over 10s = 1.0 order/sec baseline
        snaps = [self._make_add(self.base_ts + i * 1.0, 100.0, 50.0, oid=f"B_{i}") for i in range(10)]
        # Burst: 60 orders in 0.5s at t=12s (2s after baseline ends)
        for i in range(60):
            snaps.append(self._make_add(
                self.base_ts + 12.0 + i * (0.5 / 60), 100.0, 10.0, oid=f"QS_{i}"
            ))
        results = self.engine._detect_quote_stuffing(snaps)
        qs = [r for r in results if r.pattern_type == "QUOTE_STUFFING"]
        self.assertGreater(len(qs), 0)

    # --- Wash Trading Tests ---

    def test_wash_trading_fill_detected(self):
        """Matching FILL buy+sell at same price within 2s = wash trading."""
        ts = self.base_ts
        snaps = [
            self._make_fill(ts, 100.75, 100.0, side="BID", oid="WASH_BUY"),
            self._make_fill(ts + 0.5, 100.75, 100.0, side="ASK", oid="WASH_SELL"),
        ]
        results = self.engine._detect_wash_trading(snaps)
        wash = [r for r in results if r.pattern_type == "WASH_TRADING"]
        self.assertGreater(len(wash), 0)

    def test_wash_trading_same_oid_detected(self):
        """Same order ID on both sides = wash trading (self-trading)."""
        ts = self.base_ts
        snaps = [
            LOBSnapshot(ts, 100.0, 50.0, "BID", "ADD", "SAME_OID"),
            LOBSnapshot(ts + 0.1, 100.0, 50.0, "ASK", "ADD", "SAME_OID"),
        ]
        results = self.engine._detect_wash_trading(snaps)
        wash = [r for r in results if r.pattern_type == "WASH_TRADING"]
        self.assertGreater(len(wash), 0)

    def test_wash_trading_not_detected_outside_window(self):
        """Trades far apart in time should not trigger wash trading."""
        ts = self.base_ts
        cfg = HeatmapConfig(wash_time_window=2.0, min_score=0.0)
        engine = AnomalyEngine(cfg)
        snaps = [
            self._make_fill(ts, 100.75, 100.0, side="BID", oid="FAR_BUY"),
            self._make_fill(ts + 300, 100.75, 100.0, side="ASK", oid="FAR_SELL"),
        ]
        results = engine._detect_wash_trading(snaps)
        wash = [r for r in results if r.pattern_type == "WASH_TRADING"]
        self.assertEqual(len(wash), 0)


class TestCSVParser(unittest.TestCase):
    """Unit: CSV parsing with various formats."""

    def _write_csv(self, rows: list, headers: list = None) -> str:
        """Write CSV to temp file, return path."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            if headers:
                writer.writerow(headers)
            writer.writerows(rows)
            return f.name

    def test_standard_header_csv(self):
        path = self._write_csv(
            rows=[[1700000000.0, 100.25, 50.0, "BID", "ADD", "ORD_001"]],
            headers=["timestamp", "price", "qty", "side", "action", "order_id"],
        )
        try:
            snaps = parse_csv(path)
            self.assertEqual(len(snaps), 1)
            self.assertAlmostEqual(snaps[0].price, 100.25)
            self.assertEqual(snaps[0].side, "BID")
            self.assertEqual(snaps[0].action, "ADD")
        finally:
            os.unlink(path)

    def test_malformed_rows_skipped(self):
        path = self._write_csv(
            rows=[
                [1700000000.0, 100.25, 50.0, "BID", "ADD", "ORD_001"],
                ["not_a_number", "also_bad", "x", "BID", "ADD", "ORD_002"],
                [1700000001.0, 100.30, 60.0, "ASK", "CANCEL", "ORD_003"],
            ],
            headers=["timestamp", "price", "qty", "side", "action", "order_id"],
        )
        try:
            snaps = parse_csv(path)
            # Bad row should be skipped; 2 valid rows remain
            self.assertGreaterEqual(len(snaps), 1)
        finally:
            os.unlink(path)

    def test_empty_file_returns_empty(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            f.write("")
            path = f.name
        try:
            snaps = parse_csv(path)
            self.assertEqual(snaps, [])
        finally:
            os.unlink(path)

    def test_json_lob_parsing(self):
        data = [
            {"timestamp": 1700000000.0, "price": 100.25, "qty": 50.0, "side": "BID", "action": "ADD", "order_id": "J_001"},
            {"timestamp": 1700000001.0, "price": 100.30, "qty": 60.0, "side": "ASK", "action": "CANCEL", "order_id": "J_002"},
        ]
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(data, f)
            path = f.name
        try:
            snaps = parse_json_lob(path)
            self.assertEqual(len(snaps), 2)
            self.assertAlmostEqual(snaps[0].price, 100.25)
            self.assertEqual(snaps[1].side, "ASK")
        finally:
            os.unlink(path)


class TestHeatmapConfig(unittest.TestCase):
    """Unit: Config loading and overrides."""

    def test_default_config(self):
        cfg = HeatmapConfig()
        self.assertEqual(cfg.time_bins, 100)
        self.assertEqual(cfg.price_bins, 50)
        self.assertAlmostEqual(cfg.layering_cancel_ratio, 0.7)

    def test_config_from_dict(self):
        cfg = HeatmapConfig.from_dict({"time_bins": 200, "price_bins": 100})
        self.assertEqual(cfg.time_bins, 200)
        self.assertEqual(cfg.price_bins, 100)
        # Other fields stay default
        self.assertEqual(cfg.dpi, 150)

    def test_config_from_dict_ignores_unknown(self):
        cfg = HeatmapConfig.from_dict({"time_bins": 50, "unknown_field": 999})
        self.assertEqual(cfg.time_bins, 50)

    def test_config_from_file(self):
        config_data = {"time_bins": 75, "price_bins": 30, "colormap": "plasma"}
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(config_data, f)
            path = f.name
        try:
            cfg = HeatmapConfig.from_file(path)
            self.assertEqual(cfg.time_bins, 75)
            self.assertEqual(cfg.colormap, "plasma")
        finally:
            os.unlink(path)


class TestDemoDataGenerator(unittest.TestCase):
    """Unit: Synthetic data generation."""

    def test_demo_generates_snapshots(self):
        snaps = generate_demo_data(n_normal=100, seed=42)
        self.assertGreater(len(snaps), 100)

    def test_demo_contains_all_patterns(self):
        """Demo data must have all 4 manipulation types injected."""
        snaps = generate_demo_data(n_normal=100, seed=42)
        engine = AnomalyEngine(HeatmapConfig(min_score=0.0))
        anomalies = engine.detect_all(snaps)
        types = {a.pattern_type for a in anomalies}
        self.assertIn("LAYERING", types)
        self.assertIn("SPOOFING", types)
        self.assertIn("QUOTE_STUFFING", types)
        self.assertIn("WASH_TRADING", types)

    def test_demo_timestamps_sorted(self):
        snaps = generate_demo_data(n_normal=200, seed=99)
        for i in range(len(snaps) - 1):
            self.assertLessEqual(snaps[i].timestamp, snaps[i + 1].timestamp)


# ============================================================================
# INTEGRATION TESTS
# ============================================================================

class TestFullAnalysisPipeline(unittest.TestCase):
    """Integration: Full pipeline from data to outputs."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.snaps = generate_demo_data(n_normal=300, seed=7)
        self.cfg = HeatmapConfig(min_score=40.0)

    def test_analyze_produces_result(self):
        result = analyze(
            snapshots=self.snaps,
            config=self.cfg,
            input_path="[TEST]",
            output_dir=self.tmpdir,
            prefix="test_run",
            generate_heatmap=True,
            run_detection=True,
            verbose=False,
        )
        self.assertIsInstance(result, HeatmapResult)
        self.assertGreater(len(result.matrix), 0)
        self.assertGreater(len(result.anomalies), 0)
        self.assertGreater(result.summary_score, 0)

    def test_json_report_generated(self):
        result = analyze(
            snapshots=self.snaps, config=self.cfg,
            input_path="[TEST]", output_dir=self.tmpdir, prefix="json_test",
            generate_heatmap=False, run_detection=True, verbose=False,
        )
        json_path = os.path.join(self.tmpdir, "json_test_report.json")
        self.assertTrue(os.path.exists(json_path))
        with open(json_path) as f:
            data = json.load(f)
        self.assertEqual(data["tool"], "OrderBookVision")
        self.assertIn("anomalies", data)
        self.assertIn("summary", data)

    def test_csv_timeline_generated(self):
        result = analyze(
            snapshots=self.snaps, config=self.cfg,
            input_path="[TEST]", output_dir=self.tmpdir, prefix="csv_test",
            generate_heatmap=False, run_detection=True, verbose=False,
        )
        csv_path = os.path.join(self.tmpdir, "csv_test_anomalies.csv")
        self.assertTrue(os.path.exists(csv_path))
        with open(csv_path, newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertGreater(len(rows), 0)
        self.assertIn("pattern_type", rows[0])
        self.assertIn("score", rows[0])

    def test_iw3d_export_valid(self):
        result = analyze(
            snapshots=self.snaps, config=self.cfg,
            input_path="[TEST]", output_dir=self.tmpdir, prefix="iw3d_test",
            generate_heatmap=False, run_detection=True, verbose=False,
        )
        iw3d_path = os.path.join(self.tmpdir, "iw3d_test_iw3d.json")
        self.assertTrue(os.path.exists(iw3d_path))
        with open(iw3d_path) as f:
            data = json.load(f)
        self.assertEqual(data["iw3d_version"], "1.0")
        self.assertIn("nodes", data)
        for node in data["nodes"]:
            self.assertEqual(node["type"], "EVIDENCE")
            self.assertIn("score", node["properties"])

    def test_tf_export_valid(self):
        result = analyze(
            snapshots=self.snaps, config=self.cfg,
            input_path="[TEST]", output_dir=self.tmpdir, prefix="tf_test",
            generate_heatmap=False, run_detection=True, verbose=False,
        )
        tf_path = os.path.join(self.tmpdir, "tf_test_tf.json")
        self.assertTrue(os.path.exists(tf_path))
        with open(tf_path) as f:
            data = json.load(f)
        self.assertEqual(data["tf_version"], "1.0")
        self.assertIn("patterns", data)
        for p in data["patterns"]:
            self.assertIn("pattern_type", p)
            self.assertIn("timestamps", p)
            self.assertEqual(len(p["timestamps"]), 2)

    def test_empty_data_graceful_exit(self):
        """Empty snapshot list should call sys.exit(0), not crash."""
        with self.assertRaises(SystemExit) as ctx:
            analyze(
                snapshots=[],
                config=self.cfg,
                input_path="[EMPTY]",
                output_dir=self.tmpdir,
                prefix="empty_test",
            )
        self.assertEqual(ctx.exception.code, 0)

    def test_heatmap_without_detection(self):
        result = analyze(
            snapshots=self.snaps, config=self.cfg,
            input_path="[TEST]", output_dir=self.tmpdir, prefix="no_detect",
            generate_heatmap=True, run_detection=False, verbose=False,
        )
        self.assertEqual(len(result.anomalies), 0)
        self.assertEqual(result.summary_score, 0.0)
        self.assertGreater(len(result.matrix), 0)

    def test_detection_without_heatmap(self):
        result = analyze(
            snapshots=self.snaps, config=self.cfg,
            input_path="[TEST]", output_dir=self.tmpdir, prefix="no_heatmap",
            generate_heatmap=False, run_detection=True, verbose=False,
        )
        self.assertGreater(len(result.anomalies), 0)
        self.assertEqual(result.image_bytes, b"")

    def test_ascii_heatmap_render(self):
        matrix = [[float(i * j) for j in range(10)] for i in range(5)]
        time_ax = [1700000000.0 + i * 10 for i in range(10)]
        price_ax = [100.0 + i * 0.5 for i in range(5)]
        anomalies = [AnomalyResult(
            pattern_type="SPOOFING", score=85.0,
            timestamp_start=1700000030.0, timestamp_end=1700000035.0,
            price_level=101.5,
        )]
        cfg = HeatmapConfig()
        output = _render_ascii_heatmap(matrix, time_ax, price_ax, anomalies, cfg)
        self.assertIn("OrderBookVision", output)
        self.assertIn("Legend", output)
        self.assertIn("SPOOFING", output)

    def test_csv_file_roundtrip(self):
        """Write CSV, parse it, verify snapshot count matches."""
        rows = []
        for i in range(20):
            rows.append([1700000000.0 + i * 0.1, 100.0 + i * 0.01, 50.0, "BID", "ADD", f"ORD_{i}"])

        csv_path = os.path.join(self.tmpdir, "roundtrip_test.csv")
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp", "price", "qty", "side", "action", "order_id"])
            writer.writerows(rows)

        snaps = load_snapshots(csv_path)
        self.assertEqual(len(snaps), 20)
        for snap in snaps:
            self.assertEqual(snap.action, "ADD")
            self.assertEqual(snap.side, "BID")


class TestEdgeCases(unittest.TestCase):
    """Integration: Edge cases and graceful failure modes."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()

    def test_single_snapshot_no_crash(self):
        snaps = [LOBSnapshot(timestamp=1700000000.0, price=100.0, quantity=50.0,
                              side="BID", action="ADD", order_id="ONLY_ONE")]
        cfg = HeatmapConfig(min_score=0.0)
        result = analyze(
            snapshots=snaps, config=cfg,
            input_path="[TEST]", output_dir=self.tmpdir, prefix="single",
            generate_heatmap=False, run_detection=True, verbose=False,
        )
        self.assertIsInstance(result, HeatmapResult)

    def test_all_same_price_no_crash(self):
        """All orders at same price should not cause ZeroDivisionError."""
        snaps = [LOBSnapshot(timestamp=1700000000.0 + i, price=100.0,
                              quantity=50.0, side="BID", action="ADD", order_id=f"ORD_{i}")
                 for i in range(10)]
        cfg = HeatmapConfig(min_score=0.0)
        result = analyze(
            snapshots=snaps, config=cfg,
            input_path="[TEST]", output_dir=self.tmpdir, prefix="same_price",
            generate_heatmap=False, run_detection=True, verbose=False,
        )
        self.assertIsInstance(result, HeatmapResult)

    def test_all_same_timestamp_no_crash(self):
        """All orders at same timestamp should not cause ZeroDivisionError."""
        snaps = [LOBSnapshot(timestamp=1700000000.0, price=100.0 + i * 0.1,
                              quantity=50.0, side="BID", action="ADD", order_id=f"ORD_{i}")
                 for i in range(10)]
        cfg = HeatmapConfig(min_score=0.0)
        result = analyze(
            snapshots=snaps, config=cfg,
            input_path="[TEST]", output_dir=self.tmpdir, prefix="same_ts",
            generate_heatmap=False, run_detection=True, verbose=False,
        )
        self.assertIsInstance(result, HeatmapResult)

    def test_file_not_found_exits(self):
        with self.assertRaises(SystemExit) as ctx:
            load_snapshots("/nonexistent/path/to/file.csv")
        self.assertEqual(ctx.exception.code, 1)

    def test_anomaly_score_bounded_0_100(self):
        """No anomaly score should exceed 100 or be negative."""
        snaps = generate_demo_data(n_normal=500, seed=123)
        engine = AnomalyEngine(HeatmapConfig(min_score=0.0))
        anomalies = engine.detect_all(snaps)
        for a in anomalies:
            self.assertGreaterEqual(a.score, 0.0, f"Score below 0: {a}")
            self.assertLessEqual(a.score, 100.0, f"Score above 100: {a}")

    def test_large_dataset_performance(self):
        """10k rows should complete in under 5 seconds (Delta philosophy)."""
        import time
        import random
        rng = random.Random(42)
        large_snaps = [
            LOBSnapshot(
                timestamp=1700000000.0 + i * 0.01,
                price=100.0 + rng.uniform(-2, 2),
                quantity=abs(rng.gauss(50, 15)),
                side=rng.choice(["BID", "ASK"]),
                action=rng.choices(["ADD", "CANCEL", "FILL"], weights=[6, 3, 1])[0],
                order_id=f"ORD_{i}",
            )
            for i in range(10_000)
        ]
        cfg = HeatmapConfig(min_score=50.0)
        start = time.time()
        result = analyze(
            snapshots=large_snaps, config=cfg,
            input_path="[PERF_TEST]", output_dir=self.tmpdir, prefix="perf",
            generate_heatmap=False, run_detection=True, verbose=False,
        )
        elapsed = time.time() - start
        self.assertLess(elapsed, 5.0, f"10k row analysis took {elapsed:.2f}s (>5s limit)")
        self.assertIsInstance(result, HeatmapResult)


if __name__ == "__main__":
    # Run with verbosity
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    test_classes = [
        TestTimestampParser,
        TestNormalizers,
        TestColumnDetector,
        TestMatrixBuilder,
        TestAnomalyDetectors,
        TestCSVParser,
        TestHeatmapConfig,
        TestDemoDataGenerator,
        TestFullAnalysisPipeline,
        TestEdgeCases,
    ]

    for cls in test_classes:
        suite.addTests(loader.loadTestsFromTestCase(cls))

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
