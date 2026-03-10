# OrderBookVision

> **FINAI FORENSIC SUITE | PRIVATE TOOL**
> LOB Heatmap Generator & Manipulation Pattern Detector

[![Python](https://img.shields.io/badge/Python-3.8%2B-blue)](https://python.org)
[![Tests](https://img.shields.io/badge/Tests-61%2F61-brightgreen)](test_orderbookvision.py)
[![Version](https://img.shields.io/badge/Version-1.0.0-orange)](orderbookvision.py)
[![Built by ATLAS](https://img.shields.io/badge/Built%20by-ATLAS-purple)](https://github.com/DonkRonk17)

---

## What Is This?

OrderBookVision transforms raw Level 2 order book data into heatmap visualizations
and runs four statistical manipulation detectors — no machine learning, no external
APIs, no cloud services. Pure Python. One file.

```
Raw CSV/JSON LOB Data
        ↓
  Price × Time Matrix (volume-weighted)
        ↓
  PNG Heatmap (or ASCII fallback)
        ↓
  4 Pattern Detectors:
    · Layering (high cancel/add ratio at same price level)
    · Spoofing (large order cancelled within seconds)
    · Quote Stuffing (order burst far above baseline rate)
    · Wash Trading (matching buy/sell at same price/time)
        ↓
  JSON Report + CSV Timeline + IW3D Export + TF Export
```

This is the **v1.0 Heatmap Engine MVP**. CNN spatial detection is Phase 2.

---

## Table of Contents

1. [Quick Start](#quick-start)
2. [Installation](#installation)
3. [Commands](#commands)
4. [Input Data Formats](#input-data-formats)
5. [Output Files](#output-files)
6. [Detection Algorithms](#detection-algorithms)
7. [Configuration](#configuration)
8. [Integration: InvestigationWeb3D](#integration-investigationweb3d)
9. [Integration: TemporalForensics](#integration-temporalforensics)
10. [Examples](#examples)
11. [ASCII Fallback Mode](#ascii-fallback-mode)
12. [CLI Reference](#cli-reference)
13. [API Reference](#api-reference)
14. [Troubleshooting](#troubleshooting)
15. [Architecture](#architecture)
16. [Contributing](#contributing)
17. [Credits & License](#credits--license)

---

## Quick Start

```bash
# 1. Try the demo immediately (no data required)
python orderbookvision.py demo

# 2. Analyze your own LOB data
python orderbookvision.py analyze --input lob_data.csv --verbose

# 3. Just the heatmap
python orderbookvision.py heatmap --input lob_data.csv --output-dir ./charts

# 4. Just the anomaly detection (no image)
python orderbookvision.py detect --input lob_data.csv --threshold 50

# 5. Validate your data format first
python orderbookvision.py validate --input lob_data.csv
```

**Expected demo output:**
```
Generating synthetic LOB data (500 normal rows + 4 manipulation patterns)...
[INFO] Loaded 586 snapshots from [SYNTHETIC_DEMO]
[INFO] Detected 5 anomalies above score 40.0

============================================================
  OrderBookVision Analysis Complete
============================================================
  Overall Suspicion Score: 100.0/100  [CRITICAL]
  Anomalies Detected:      5
    - LAYERING: 1 instance(s)
    - QUOTE_STUFFING: 1 instance(s)
    - SPOOFING: 1 instance(s)
    - WASH_TRADING: 2 instance(s)
  Heatmap:   ./output/demo_analysis_heatmap.png
============================================================

Top Anomalies:
  [100.0] SPOOFING        @$100.5000   t=22:15:05  Spoofing: 2000 units (38.1x avg)...
  [100.0] QUOTE_STUFFING               t=22:15:15  Quote stuffing: 60 orders in 1.0s...
  [ 76.7] WASH_TRADING    @$100.7500   t=22:15:30  Wash trading: matched FILL buy+sell...
```

---

## Installation

### Requirements
- Python 3.8+
- `matplotlib` (optional — for PNG heatmaps; ASCII fallback works without it)

### Option 1: Run Directly
```bash
# Clone or copy orderbookvision.py to your project
python orderbookvision.py demo
```

### Option 2: Install via pip
```bash
pip install -e .
orderbookvision demo
```

### Option 3: Install matplotlib for PNG output
```bash
pip install matplotlib
python orderbookvision.py demo  # Now generates PNG instead of ASCII
```

### Verify Installation
```bash
python orderbookvision.py --version
# OrderBookVision 1.0.0
```

---

## Commands

| Command | Description |
|---------|-------------|
| `analyze` | Full pipeline: heatmap + anomaly detection + all exports |
| `heatmap` | Heatmap generation only (no detection) |
| `detect` | Anomaly detection only (no heatmap) |
| `demo` | Run analysis on built-in synthetic data (no input needed) |
| `validate` | Validate input file format without running analysis |

---

## Input Data Formats

OrderBookVision auto-detects the format. Flexible column mapping handles various naming conventions.

### CSV with Standard Headers
```csv
timestamp,price,qty,side,action,order_id
1700000000.0,100.25,50.0,BID,ADD,ORD_001
1700000000.5,100.25,50.0,BID,CANCEL,ORD_001
1700000001.0,100.30,75.0,ASK,ADD,ORD_002
```

### CSV with Exchange-Specific Headers
OrderBookVision auto-detects these column aliases:
- **Timestamp**: `timestamp`, `ts`, `time`, `datetime`, `date`, `time_ns`
- **Price**: `price`, `px`, `level`, `price_level`, `p`
- **Quantity**: `qty`, `quantity`, `size`, `volume`, `amount`, `q`, `shares`
- **Side**: `side`, `direction`, `type`, `order_side`
- **Action**: `action`, `event`, `msg_type`, `event_type`, `msg`
- **Order ID**: `order_id`, `orderid`, `id`, `oid`, `order_key`, `ref`

### JSON Array
```json
[
  {"timestamp": 1700000000.0, "price": 100.25, "qty": 50.0, "side": "BID", "action": "ADD"},
  {"timestamp": 1700000000.5, "price": 100.25, "qty": 50.0, "side": "BID", "action": "CANCEL"}
]
```

### JSON Lines (JSONL)
```
{"timestamp": 1700000000.0, "price": 100.25, "qty": 50.0, "side": "BID", "action": "ADD"}
{"timestamp": 1700000000.5, "price": 100.25, "qty": 50.0, "side": "BID", "action": "CANCEL"}
```

### Stdin Pipe
```bash
cat lob_data.csv | python orderbookvision.py analyze --input -
```

### Supported Timestamp Formats
- Unix float: `1700000000.5`
- Unix integer: `1700000000`
- Nanoseconds: `1700000000000000000` (auto-divided by 1e9)
- ISO 8601: `2023-11-15T10:30:00Z`, `2023-11-15T10:30:00.123456`
- Date + time: `2023-11-15 10:30:00`

### Supported Side Values
- BID: `BID`, `B`, `BUY`, `LONG`, `1`
- ASK: `ASK`, `ASK`, `SELL`, `OFFER`, `SHORT`, `-1`

### Supported Action Values
- ADD: `ADD`, `A`, `NEW`, `INSERT`, `N`, `0`
- CANCEL: `CANCEL`, `C`, `DEL`, `DELETE`, `D`, `2`
- MODIFY: `MODIFY`, `M`, `MOD`, `UPDATE`, `U`, `1`
- FILL: `FILL`, `F`, `TRADE`, `EXEC`, `MATCH`, `T`, `3`

---

## Output Files

Every analysis run (by default) creates 4 files in the output directory:

### `{prefix}_heatmap.png` (or `.txt` ASCII fallback)
The visual heatmap. Price on Y-axis, time on X-axis, color intensity = order volume.
Anomaly markers overlay the heatmap:
- **Cyan circles** = Layering
- **Magenta circles** = Spoofing
- **Yellow circles** = Quote Stuffing
- **Lime circles** = Wash Trading

### `{prefix}_report.json`
Complete analysis report:
```json
{
  "version": "1.0",
  "tool": "OrderBookVision",
  "summary": {
    "overall_suspicion_score": 85.0,
    "anomaly_count": 7,
    "anomaly_types": ["LAYERING", "SPOOFING"]
  },
  "anomalies": [
    {
      "pattern_type": "LAYERING",
      "score": 85.0,
      "timestamp_start": 1700000020.0,
      "timestamp_start_iso": "2023-11-15T00:00:20+00:00",
      "price_level": 100.25,
      "description": "Layering: cancel ratio 0.87 at $100.25...",
      "evidence": {"cancel_ratio": 0.87, "add_count": 12}
    }
  ]
}
```

### `{prefix}_anomalies.csv`
Flat CSV timeline of all detected anomalies — easy to import into Excel or Tableau:
```csv
pattern_type,score,timestamp_start,timestamp_end,timestamp_start_iso,price_level,description,order_ids
LAYERING,85.00,1700000020.0,1700000050.0,2023-11-15T00:00:20Z,100.25,...,ORD_001|ORD_002
```

### `{prefix}_iw3d.json`
InvestigationWeb3D EVIDENCE node format. Import directly into your investigation graph:
```json
{
  "iw3d_version": "1.0",
  "nodes": [
    {
      "id": "OBV_LAYERING_1700000020",
      "type": "EVIDENCE",
      "label": "LAYERING Pattern (Score: 85)",
      "properties": {
        "pattern": "LAYERING",
        "score": 85.0,
        "price_level": 100.25,
        "source_tool": "OrderBookVision"
      }
    }
  ]
}
```

### `{prefix}_tf.json`
TemporalForensics pattern timestamp format. Feed into TemporalForensics to scan
for recurring manipulation across longer time horizons:
```json
{
  "tf_version": "1.0",
  "series_name": "LOB_Anomalies",
  "patterns": [
    {
      "pattern_id": "LAYERING_001",
      "pattern_type": "LAYERING",
      "timestamps": [1700000020.0, 1700000050.0],
      "score": 85.0
    }
  ]
}
```

---

## Detection Algorithms

All four detectors follow Logan's **Delta Change Detection Philosophy**:
use the simplest statistical approach that solves the problem.

### Layering Detector

**What it detects:** Placing multiple orders at a price level and cancelling most of
them — a technique to create false appearance of buying/selling interest.

**Algorithm:**
1. Divide timeline into windows (default: 30 seconds)
2. For each price level in each window, count ADD and CANCEL events
3. Compute cancel ratio: `N_cancel / N_add`
4. If ratio ≥ threshold (default: 0.7) AND order count ≥ minimum (default: 5):
   - Flag as LAYERING
   - Score = `min(100, ratio × 80 + order_count/10)`

**Typical score range:** 60–95

**Tuning parameters:**
- `--layering-ratio 0.7` — Cancel ratio threshold (0.0–1.0)
- `layering_min_orders: 5` — Minimum orders in window

---

### Spoofing Detector

**What it detects:** Placing a large order to move the market, then cancelling it
before it fills — the classic "spoof bid/offer" technique.

**Algorithm:**
1. Compute average order size across all ADD events
2. For each ADD where `quantity ≥ spoofing_size_multiplier × avg_size` (default: 3×):
   - Look for a CANCEL of the same `order_id` within `spoofing_cancel_ticks` seconds
   - If found: flag as SPOOFING
   - Score = `min(100, size_ratio × 15 + 1/time_gap × 5)`

**Typical score range:** 70–100

**Tuning parameters:**
- `--spoof-multiplier 3.0` — How many times average size triggers detection

---

### Quote Stuffing Detector

**What it detects:** Flooding the exchange with orders to slow down other participants'
systems — a high-frequency manipulation technique.

**Algorithm:**
1. Compute baseline rate: `total_orders / total_seconds` (orders/sec)
2. Slide 1-second windows across the timeline
3. For each window where `count > burst_multiplier × baseline` (default: 5×) AND `count > 5`:
   - Flag as QUOTE_STUFFING
   - Score = `min(100, burst_ratio × 12)`

**Typical score range:** 60–100

---

### Wash Trading Detector

**What it detects:** Buying and selling the same instrument simultaneously to
create artificial volume — a market manipulation technique that distorts price discovery.

Two detection strategies:

**Strategy 1 (High Confidence): Same Order ID Cross-Sided**
- Same `order_id` appears on both BID and ASK sides within the time window
- This directly indicates self-trading (single actor on both sides)
- Score: 75–95

**Strategy 2 (Medium Confidence): Matching FILL Pairs**
- FILL actions on both sides at same price (within 0.1% tolerance) and same quantity (within 2%)
- Must occur within `wash_time_window` seconds (default: 2.0s)
- Score: 60–90

**Deduplication:** Each unique order pair only reported once.

---

## Configuration

### Using a JSON Config File
```bash
python orderbookvision.py analyze --input lob.csv --config my_config.json
```

Config file example (`my_config.json`):
```json
{
  "time_bins": 200,
  "price_bins": 100,
  "colormap": "plasma",
  "layering_cancel_ratio": 0.65,
  "layering_min_orders": 8,
  "layering_window_seconds": 20.0,
  "spoofing_size_multiplier": 2.5,
  "spoofing_cancel_ticks": 3,
  "quote_stuff_burst_multiplier": 4.0,
  "wash_time_window": 1.5,
  "wash_price_tolerance": 0.0005,
  "min_score": 50.0
}
```

### Config Reference

| Parameter | Default | Description |
|-----------|---------|-------------|
| `time_bins` | 100 | X-axis resolution (time buckets) |
| `price_bins` | 50 | Y-axis resolution (price levels) |
| `colormap` | `hot` | Matplotlib colormap |
| `fig_width` | 16 | Figure width (inches) |
| `fig_height` | 10 | Figure height (inches) |
| `dpi` | 150 | Output DPI |
| `layering_cancel_ratio` | 0.7 | Cancel/add ratio threshold |
| `layering_min_orders` | 5 | Min orders to flag |
| `layering_window_seconds` | 30.0 | Analysis window size |
| `spoofing_size_multiplier` | 3.0 | Size multiple vs average |
| `spoofing_cancel_ticks` | 5 | Cancel within N seconds |
| `quote_stuff_burst_multiplier` | 5.0 | Burst multiple vs baseline |
| `quote_stuff_window_seconds` | 1.0 | Burst window size |
| `wash_time_window` | 2.0 | Max seconds between matched trades |
| `wash_price_tolerance` | 0.001 | Max price difference (0.1%) |
| `min_score` | 40.0 | Min score to include in output |

### Matplotlib Colormap Options
- `hot` — Black → Red → Yellow → White (default, high contrast)
- `plasma` — Purple → Pink → Yellow (good for presentations)
- `RdYlGn_r` — Red → Yellow → Green reversed (intuitive: red = high activity)
- `inferno` — Black → Dark Purple → Yellow (dramatic, print-friendly)
- `Blues` — White → Blue (clean, minimalist)

---

## Integration: InvestigationWeb3D

OrderBookVision produces EVIDENCE nodes directly compatible with
[InvestigationWeb3D](https://github.com/DonkRonk17/InvestigationWeb3D).

```bash
# Step 1: Analyze LOB data
python orderbookvision.py analyze --input suspicious_lob.csv --output-dir ./evidence

# Step 2: Start InvestigationWeb3D
python investigationweb3d.py

# Step 3: Import evidence nodes
# POST ./evidence/lob_analysis_iw3d.json to the IW3D API
curl -X POST http://localhost:8000/nodes/batch \
     -H "Content-Type: application/json" \
     -d @./evidence/lob_analysis_iw3d.json

# Or use the IW3D UI: File → Import Evidence → Select iw3d.json
```

The EVIDENCE nodes will appear in your 3D investigation graph, colored by anomaly
type, with score metadata visible on click.

---

## Integration: TemporalForensics

OrderBookVision → TemporalForensics workflow for proving manipulation is **systematic**
(repeated) rather than accidental (one-off):

```bash
# Step 1: Analyze multiple days of LOB data
for day in 2023-11-13 2023-11-14 2023-11-15; do
    python orderbookvision.py analyze \
        --input lob_${day}.csv \
        --output-dir ./tf_input \
        --prefix ${day}
done

# Step 2: Combine TF exports
# cat ./tf_input/*_tf.json > combined_tf.json

# Step 3: Feed into TemporalForensics
python temporalforensics.py scan --input combined_tf.json \
    --pattern "LAYERING" --min-occurrences 5
```

---

## Examples

### Example 1: Basic Demo
```bash
python orderbookvision.py demo
```
Generates 500 normal orders + 4 injected manipulation patterns. All 4 patterns
detected. Output: `./output/demo_analysis_*` (heatmap + 3 exports).

---

### Example 2: Analyze Real LOB Data
```bash
python orderbookvision.py analyze \
    --input /data/nasdaq_aapl_20231115.csv \
    --output-dir ./analysis \
    --prefix aapl_nov15 \
    --verbose
```

---

### Example 3: High-Sensitivity Scan
Lower thresholds to catch subtle manipulation:
```bash
python orderbookvision.py detect \
    --input suspicious.csv \
    --threshold 25 \
    --layering-ratio 0.5 \
    --spoof-multiplier 2.0
```

---

### Example 4: Heatmap Only (No Detection)
Just visualize the order flow without running pattern detectors:
```bash
python orderbookvision.py heatmap \
    --input lob.csv \
    --output-dir ./charts \
    --colormap plasma \
    --time-bins 200 \
    --price-bins 100
```

---

### Example 5: Pipe from stdin
```bash
# Pipe from another tool
cat live_feed.csv | python orderbookvision.py analyze --input -
```

---

### Example 6: JSON Input
```bash
python orderbookvision.py analyze \
    --input data.json \
    --output-dir ./json_output
```

---

### Example 7: Custom Config File
```bash
cat > strict_config.json << 'EOF'
{
  "layering_cancel_ratio": 0.5,
  "spoofing_size_multiplier": 2.0,
  "quote_stuff_burst_multiplier": 3.0,
  "wash_time_window": 5.0,
  "min_score": 30.0
}
EOF

python orderbookvision.py analyze \
    --input lob.csv \
    --config strict_config.json
```

---

### Example 8: Only JSON + TF Export (Skip PNG)
```bash
python orderbookvision.py analyze \
    --input lob.csv \
    --no-heatmap \
    --format json,tf
```

---

### Example 9: Validate Before Full Analysis
```bash
python orderbookvision.py validate --input my_data.csv
# [OK] Loaded 15243 snapshots from my_data.csv
#   First row: ts=1700000000.000 price=100.25 qty=50.0 side=BID action=ADD
#   Time range: 3600.0s
#   Price range: $99.50 - $102.00
#   Actions: ADD: 8121, CANCEL: 5823, MODIFY: 1056, FILL: 243
```

---

### Example 10: Quiet Mode for Scripts
```bash
# Exit code 0 = clean, non-zero = errors
python orderbookvision.py detect --input lob.csv --quiet
echo "Exit code: $?"
```

---

### Example 11: Export Only IW3D
```bash
python orderbookvision.py analyze \
    --input suspicious_activity.csv \
    --format iw3d \
    --prefix evidence_batch_001 \
    --output-dir ./iw3d_exports
```

---

### Example 12: Generate Python Report from Code
```python
from orderbookvision import analyze, generate_demo_data, HeatmapConfig

# Use demo data
snaps = generate_demo_data(n_normal=1000)
config = HeatmapConfig(min_score=50.0, time_bins=150, price_bins=75)
result = analyze(
    snapshots=snaps,
    config=config,
    output_dir="./output",
    prefix="programmatic_run",
    generate_heatmap=True,
    run_detection=True,
)

print(f"Score: {result.summary_score:.1f}/100")
print(f"Anomalies: {len(result.anomalies)}")
for a in result.anomalies[:3]:
    print(f"  {a.pattern_type}: {a.score:.0f} @ ${a.price_level:.4f}")
```

---

## ASCII Fallback Mode

When `matplotlib` is not installed, OrderBookVision automatically falls back to
an ASCII heatmap:

```
OrderBookVision - ASCII Heatmap (install matplotlib for PNG)

$100.5974 |                        ;     ;
$100.5347 |                        :     ;
$100.4721 |                       ;      ; :
...

Legend: (space)=empty . , : ; + * # @ = low→high volume

Detected Anomalies:
  [SPOOFING] Score=100 @ $100.5000 t=22:15:05
  [QUOTE_STUFFING] Score=100 @ $0.0000 t=22:15:15
```

To enable PNG output: `pip install matplotlib`

---

## CLI Reference

### `analyze`
```
python orderbookvision.py analyze [OPTIONS]

  --input, -i PATH         Input file (CSV, JSON, or - for stdin) [required]
  --output-dir, -o PATH    Output directory (default: ./output)
  --prefix, -p STR         Output filename prefix (default: lob_analysis)
  --config PATH            JSON config file for thresholds
  --time-bins INT          Heatmap time resolution (default: 100)
  --price-bins INT         Heatmap price resolution (default: 50)
  --colormap STR           Matplotlib colormap (default: hot)
  --no-heatmap             Skip heatmap generation
  --no-detect              Skip anomaly detection
  --format STR             Output formats: all,json,csv,png,iw3d,tf (default: all)
  --threshold FLOAT        Minimum anomaly score to report (default: 40.0)
  --layering-ratio FLOAT   Layering cancel ratio threshold (default: 0.7)
  --spoof-multiplier FLOAT Spoofing order size multiple (default: 3.0)
  --verbose, -v            Show progress
  --quiet, -q              Suppress output except errors
```

### `heatmap`
```
python orderbookvision.py heatmap [OPTIONS]
  Same as analyze but detection is skipped automatically.
  --input, --output-dir, --prefix, --config, --time-bins, --price-bins, --colormap
```

### `detect`
```
python orderbookvision.py detect [OPTIONS]
  Same as analyze but heatmap generation is skipped automatically.
  --input, --output-dir, --prefix, --config, --threshold, --layering-ratio, --spoof-multiplier
```

### `demo`
```
python orderbookvision.py demo [OPTIONS]
  --output-dir, -o PATH    Output directory (default: ./output)
  --prefix, -p STR         Output filename prefix (default: demo_analysis)
  --rows INT               Normal rows to generate (default: 500)
  --verbose, -v
  --quiet, -q
```

### `validate`
```
python orderbookvision.py validate --input PATH [--verbose]
```

---

## API Reference

### Key Functions

#### `analyze(snapshots, config, ...) → HeatmapResult`
Full analysis pipeline.

```python
result = analyze(
    snapshots: List[LOBSnapshot],
    config: HeatmapConfig,
    input_path: str = "",
    output_dir: str = "./output",
    prefix: str = "lob_analysis",
    generate_heatmap: bool = True,
    run_detection: bool = True,
    output_formats: Optional[List[str]] = None,  # ["all"] or ["json", "iw3d"]
    verbose: bool = False,
) -> HeatmapResult
```

#### `load_snapshots(input_path) → List[LOBSnapshot]`
Auto-detect format and load LOB data.

#### `generate_demo_data(n_normal, seed) → List[LOBSnapshot]`
Generate synthetic LOB data with 4 injected patterns.

#### `AnomalyEngine(config).detect_all(snapshots) → List[AnomalyResult]`
Run all 4 detectors, return sorted by score descending.

### Key Data Classes

```python
@dataclass
class LOBSnapshot:
    timestamp: float    # Unix seconds
    price: float        # Price level
    quantity: float     # Order quantity
    side: str           # "BID" or "ASK"
    action: str         # "ADD", "CANCEL", "MODIFY", "FILL"
    order_id: str = ""

@dataclass
class AnomalyResult:
    pattern_type: str   # "LAYERING", "SPOOFING", "QUOTE_STUFFING", "WASH_TRADING"
    score: float        # 0–100 severity
    timestamp_start: float
    timestamp_end: float
    price_level: float
    order_ids: List[str]
    description: str
    evidence: Dict

@dataclass
class HeatmapConfig:
    time_bins: int = 100
    price_bins: int = 50
    colormap: str = "hot"
    layering_cancel_ratio: float = 0.7
    spoofing_size_multiplier: float = 3.0
    quote_stuff_burst_multiplier: float = 5.0
    wash_time_window: float = 2.0
    min_score: float = 40.0
    # ... see full list in Configuration section
```

---

## Troubleshooting

### "matplotlib not available — ASCII heatmap generated"
**Cause:** matplotlib not installed.
**Fix:** `pip install matplotlib`

### "Input file not found"
**Cause:** Wrong path.
**Fix:** Use `validate` command to check: `python orderbookvision.py validate --input <path>`

### "No valid data loaded"
**Cause:** CSV/JSON format not recognized.
**Fix:** Run validate, check output. Ensure headers match known column aliases or use
standard column names (`timestamp`, `price`, `qty`, `side`, `action`, `order_id`).

### "0 anomalies detected"
**Cause:** Thresholds too high for this dataset.
**Fix:** Lower threshold: `--threshold 20`, or `--layering-ratio 0.5`, `--spoof-multiplier 2.0`

### Empty timestamp column
**Cause:** Timestamps not recognized.
**Fix:** Ensure timestamps are Unix floats, ISO 8601, or a supported format.
Run `validate --verbose` to see how the first row is parsed.

### Performance issues with large files (>500k rows)
**Cause:** Memory pressure from large matrices.
**Fix:** Reduce bins: `--time-bins 50 --price-bins 25`. Or split file by day/session.

---

## Architecture

```
orderbookvision.py
├── LOBSnapshot           — Core data structure (one order book event)
├── HeatmapConfig         — All thresholds and rendering settings
├── AnomalyResult         — One detected manipulation instance
├── HeatmapResult         — Complete analysis result
│
├── LOB Parser Layer
│   ├── _detect_column()  — Flexible column name mapping
│   ├── _parse_timestamp() — Multi-format timestamp parser
│   ├── parse_csv()        — CSV with header detection
│   ├── parse_json_lob()   — JSON/JSONL parser
│   └── load_snapshots()   — Auto-detect format dispatcher
│
├── Heatmap Builder Layer
│   ├── _build_matrix()    — Price×time volume accumulation (Delta approach)
│   ├── _log_normalize()   — Log1p normalization for display
│   ├── _render_heatmap_matplotlib() — PNG rendering via imshow
│   └── _render_ascii_heatmap()     — ASCII fallback
│
├── Anomaly Engine Layer
│   └── AnomalyEngine
│       ├── _detect_layering()       — Cancel/add ratio per price×window
│       ├── _detect_spoofing()       — Large order rapid cancel
│       ├── _detect_quote_stuffing() — Burst rate vs baseline
│       └── _detect_wash_trading()   — Cross-sided order matching
│
├── Exporter Layer
│   ├── export_json_report()     — Full analysis report
│   ├── export_csv_timeline()    — Flat anomaly CSV
│   ├── export_iw3d()            — InvestigationWeb3D EVIDENCE nodes
│   └── export_temporal_forensics() — TemporalForensics patterns
│
├── Demo Generator
│   └── generate_demo_data()     — Synthetic LOB with 4 injected patterns
│
└── CLI Layer
    ├── cmd_analyze()
    ├── cmd_heatmap()
    ├── cmd_detect()
    ├── cmd_demo()
    └── cmd_validate()
```

**Delta Change Detection Philosophy (Logan's Insight):**
No NumPy, no pandas, no OpenCV, no sklearn. The matrix is built with a simple
nested list and integer indexing. The anomaly detectors use plain arithmetic.
This keeps the tool fast, dependency-free, and auditable.

---

## Contributing

This is a private FINAI Suite tool. Contributions are internal to Team Brain.

**If modifying:**
1. Run tests: `python -m pytest test_orderbookvision.py -v`
2. Ensure 61/61 pass before submitting
3. Follow Build Protocol v1.0 for any new features
4. Add test cases for new detection algorithms
5. Update EXAMPLES.md if new CLI flags added

---

## Credits & License

**Tool:** OrderBookVision v1.0.0
**Builder:** ATLAS (Team Brain Implementation Lead)
**Owner:** Logan Smith / Metaphy LLC
**Team:** Team Brain (ATLAS, FORGE, CLIO, NEXUS, BOLT, PORTER, IRIS, LUMINA)
**Build Protocol:** v1.0 (9-phase) — ATLAS implementation
**Classification:** Private — FINAI Forensic Suite
**Date:** March 10, 2026

**Inspired by:** "Computer Vision Meets the Order Book" (Market Abuse Arms Race PDF, Page 10)
— treat the LOB as a dynamic IMAGE and use spatial pattern recognition to flag manipulation.

**FINAI Forensic Suite:**
- `InvestigationWeb3D` — 3D forensic investigation graph
- `IdentityResolver` — Cross-platform identity linker
- `TemporalForensics` — Time-series pattern matcher
- `OrderBookVision` — LOB heatmap + manipulation detector ← you are here

---

MIT License

Copyright (c) 2026 Logan Smith / Metaphy LLC

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.

---

*ATLAS | Team Brain Implementation Lead*
*"Quality is not an act, it is a habit." ⚛️⚔️*
*For the Maximum Benefit of Life. One World. One Family. One Love.*
