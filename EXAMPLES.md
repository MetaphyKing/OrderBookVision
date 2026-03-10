# OrderBookVision - Working Examples
**10+ Real-World Examples with Expected Output**

FINAI Forensic Suite | Built by ATLAS | Logan Smith / Metaphy LLC

---

## Example 1: Demo Run (No Data Required)

**Command:**
```bash
python orderbookvision.py demo
```

**What it does:** Generates 500 normal orders + 4 injected manipulation patterns.
All 4 patterns are detected. Outputs 4 files to `./output/`.

**Expected output:**
```
Generating synthetic LOB data (500 normal rows + 4 manipulation patterns)...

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

Demo complete! 5 anomalies detected in synthetic data.
Output directory: ./output
```

**Files created:**
```
./output/
  demo_analysis_heatmap.png       ← Visual heatmap with anomaly markers
  demo_analysis_report.json       ← Full analysis report
  demo_analysis_anomalies.csv     ← Flat anomaly timeline
  demo_analysis_iw3d.json         ← InvestigationWeb3D evidence nodes
  demo_analysis_tf.json           ← TemporalForensics pattern timestamps
```

---

## Example 2: Analyze CSV with Standard Headers

**Input file (`nasdaq_lob.csv`):**
```csv
timestamp,price,qty,side,action,order_id
1700000000.0,100.25,50.0,BID,ADD,ORD_001
1700000000.2,100.25,75.0,ASK,ADD,ORD_002
1700000000.5,100.25,50.0,BID,CANCEL,ORD_001
1700000001.0,100.30,100.0,BID,ADD,ORD_003
```

**Command:**
```bash
python orderbookvision.py analyze --input nasdaq_lob.csv --verbose
```

**Expected output:**
```
[INFO] Loaded 4 snapshots from nasdaq_lob.csv
[INFO] Building price×time volume matrix...
[INFO] Matrix built in 0.00s (50×100)
[INFO] Running anomaly detection (4 pattern types)...
[INFO] Detected 0 anomalies above score 40.0
[INFO] Rendering heatmap...

============================================================
  OrderBookVision Analysis Complete
============================================================
  Overall Suspicion Score: 0.0/100  [CLEAN]
  Anomalies Detected:      0
  Heatmap: ./output/lob_analysis_heatmap.png
============================================================
```

---

## Example 3: Analyze with Custom Output Directory

**Command:**
```bash
python orderbookvision.py analyze \
    --input nasdaq_lob.csv \
    --output-dir ./investigations/case_2023_11_15 \
    --prefix case_a_aapl \
    --verbose
```

**Expected output:**
```
[INFO] Loaded 4 snapshots from nasdaq_lob.csv
...
[INFO] Exported 4 files to ./investigations/case_2023_11_15
```

**Files created:**
```
./investigations/case_2023_11_15/
  case_a_aapl_heatmap.png
  case_a_aapl_report.json
  case_a_aapl_anomalies.csv
  case_a_aapl_iw3d.json
  case_a_aapl_tf.json
```

---

## Example 4: Validate Input File

**Command:**
```bash
python orderbookvision.py validate --input my_data.csv
```

**Expected output (valid file):**
```
[OK] Loaded 15243 snapshots from my_data.csv
  First row: ts=1700000000.000 price=100.25 qty=50.0 side=BID action=ADD
  Time range: 3600.0s
  Price range: $99.50 - $102.00
  Actions: ADD: 8121, CANCEL: 5823, MODIFY: 1056, FILL: 243
```

**Expected output (file not found):**
```
[ERROR] File not found: my_data.csv
Exit code: 1
```

**Expected output (empty file):**
```
[WARN] File loaded but no rows parsed
Exit code: 1
```

---

## Example 5: Heatmap Only (No Detection)

**Command:**
```bash
python orderbookvision.py heatmap \
    --input lob.csv \
    --colormap plasma \
    --time-bins 200 \
    --price-bins 100 \
    --output-dir ./heatmaps
```

**Expected output:**
```
Heatmap saved: ./heatmaps/lob_analysis_heatmap.png
```

**Use case:** Quick visualization without spending time on detection. Useful for
exploratory analysis before configuring detection parameters.

---

## Example 6: Detection Only (No Heatmap, Quiet Mode)

**Command:**
```bash
python orderbookvision.py detect \
    --input suspicious.csv \
    --threshold 30 \
    --quiet
echo "Exit: $?"
```

**Expected output (anomalies found):**
```
Exit: 0
```
(No output in quiet mode — check `./output/lob_analysis_report.json` for results)

**Expected output (no anomalies):**
```
Exit: 0
```

---

## Example 7: High-Sensitivity Configuration

Lower all thresholds to catch subtle manipulation patterns:

**Command:**
```bash
cat > sensitive.json << 'EOF'
{
  "layering_cancel_ratio": 0.5,
  "layering_min_orders": 3,
  "spoofing_size_multiplier": 2.0,
  "spoofing_cancel_ticks": 10,
  "quote_stuff_burst_multiplier": 3.0,
  "wash_time_window": 5.0,
  "min_score": 25.0
}
EOF

python orderbookvision.py analyze \
    --input lob.csv \
    --config sensitive.json \
    --verbose
```

**Use case:** Initial forensic sweep before narrowing to confirmed patterns.
Expect more false positives — review manually before presenting as evidence.

---

## Example 8: Pipe from Standard Input

**Command:**
```bash
# From another tool
./extract_lob_feed.sh | python orderbookvision.py analyze --input - --quiet

# From file via cat
cat lob_data.csv | python orderbookvision.py analyze --input -

# Filter and pipe
grep "AAPL" lob_all_symbols.csv | python orderbookvision.py analyze --input -
```

**Use case:** Integration into automated forensic pipelines.

---

## Example 9: JSON Input

**Input file (`feed.json`):**
```json
[
  {"ts": 1700000000.0, "px": 100.25, "qty": 50.0, "side": "BID", "action": "ADD", "order_id": "J001"},
  {"ts": 1700000001.0, "px": 100.30, "qty": 60.0, "side": "ASK", "action": "ADD", "order_id": "J002"},
  {"ts": 1700000001.5, "px": 100.30, "qty": 60.0, "side": "ASK", "action": "CANCEL", "order_id": "J002"}
]
```

Note: Column aliases work in JSON too (`ts` instead of `timestamp`, `px` instead of `price`).

**Command:**
```bash
python orderbookvision.py analyze --input feed.json --verbose
```

**Expected output:**
```
[INFO] Loaded 3 snapshots from feed.json
...
```

---

## Example 10: Targeted Export Formats

Only export the formats needed for your workflow:

**For InvestigationWeb3D only:**
```bash
python orderbookvision.py analyze \
    --input lob.csv \
    --no-heatmap \
    --format iw3d \
    --prefix evidence_batch_001
```

**For TemporalForensics only:**
```bash
python orderbookvision.py analyze \
    --input lob.csv \
    --no-heatmap \
    --format tf \
    --prefix temporal_scan
```

**For JSON report only:**
```bash
python orderbookvision.py analyze \
    --input lob.csv \
    --no-heatmap \
    --format json
```

---

## Example 11: Python API Usage

```python
from orderbookvision import (
    analyze, generate_demo_data, load_snapshots,
    HeatmapConfig, AnomalyEngine
)

# Generate demo data or load real data
snaps = generate_demo_data(n_normal=1000, seed=42)
# snaps = load_snapshots("my_lob.csv")  # real data

# Configure analysis
config = HeatmapConfig(
    time_bins=150,
    price_bins=75,
    colormap="hot",
    layering_cancel_ratio=0.65,
    spoofing_size_multiplier=2.5,
    min_score=40.0,
)

# Run full analysis
result = analyze(
    snapshots=snaps,
    config=config,
    output_dir="./output",
    prefix="api_run",
    generate_heatmap=True,
    run_detection=True,
    verbose=True,
)

# Access results programmatically
print(f"Score: {result.summary_score:.1f}/100")
print(f"Anomalies: {len(result.anomalies)}")

# Filter by pattern type
layering = [a for a in result.anomalies if a.pattern_type == "LAYERING"]
spoofing = [a for a in result.anomalies if a.pattern_type == "SPOOFING"]
print(f"  Layering: {len(layering)}")
print(f"  Spoofing: {len(spoofing)}")

# Access highest score anomaly
if result.anomalies:
    top = result.anomalies[0]  # Already sorted by score descending
    print(f"Top: {top.pattern_type} @ ${top.price_level:.4f} score={top.score:.1f}")

# Expected output:
# Score: 100.0/100
# Anomalies: 5
#   Layering: 1
#   Spoofing: 1
# Top: SPOOFING @ $100.5000 score=100.0
```

---

## Example 12: Run Only One Detector

```python
from orderbookvision import generate_demo_data, AnomalyEngine, HeatmapConfig

snaps = generate_demo_data(n_normal=500)
engine = AnomalyEngine(HeatmapConfig(min_score=0.0))

# Run only layering detection
layering_results = engine._detect_layering(snaps)
print(f"Layering instances: {len(layering_results)}")
for r in sorted(layering_results, key=lambda x: x.score, reverse=True)[:3]:
    print(f"  Score={r.score:.1f} @ ${r.price_level:.4f}: {r.description}")

# Expected:
# Layering instances: 1
#   Score=67.9 @ $100.2500: Layering: cancel ratio 0.83 at $100.2500 (12 adds, 10 cancels)...
```

---

## Example 13: Batch Processing Multiple Files

```bash
#!/bin/bash
# Process all LOB files in a directory

INPUT_DIR="./lob_data"
OUTPUT_DIR="./analysis_results"
SUSPICIOUS_THRESHOLD=60

for f in "$INPUT_DIR"/*.csv; do
    filename=$(basename "$f" .csv)
    python orderbookvision.py analyze \
        --input "$f" \
        --output-dir "$OUTPUT_DIR/$filename" \
        --prefix "$filename" \
        --no-heatmap \
        --threshold $SUSPICIOUS_THRESHOLD \
        --quiet
    echo "Processed: $filename"
done

echo "Batch complete. Check $OUTPUT_DIR for results."
```

---

## Example 14: Load Config from Environment Variables (Wrapper)

```python
import os
import json
from orderbookvision import analyze, load_snapshots, HeatmapConfig

# Build config from environment variables (for Docker/CI usage)
config = HeatmapConfig(
    layering_cancel_ratio=float(os.getenv("OBV_LAYERING_RATIO", "0.7")),
    spoofing_size_multiplier=float(os.getenv("OBV_SPOOF_MULT", "3.0")),
    min_score=float(os.getenv("OBV_MIN_SCORE", "40.0")),
)

input_path = os.getenv("OBV_INPUT", "./lob.csv")
output_dir = os.getenv("OBV_OUTPUT", "./output")

snaps = load_snapshots(input_path)
result = analyze(
    snapshots=snaps,
    config=config,
    output_dir=output_dir,
    generate_heatmap=True,
    run_detection=True,
)
print(f"Score: {result.summary_score:.1f}")
```

---

## Example 15: Verify Output JSON Structure

```python
import json

# After running analysis
with open("./output/lob_analysis_report.json") as f:
    report = json.load(f)

# Verify structure
assert report["version"] == "1.0"
assert report["tool"] == "OrderBookVision"
assert "summary" in report
assert "anomalies" in report

summary = report["summary"]
print(f"Score: {summary['overall_suspicion_score']}")
print(f"Types: {summary['anomaly_types']}")

# Access individual anomaly
for anomaly in report["anomalies"]:
    print(f"  [{anomaly['score']:.0f}] {anomaly['pattern_type']}")
    print(f"    Time: {anomaly['timestamp_start_iso']}")
    print(f"    Price: ${anomaly['price_level']:.4f}")
    print(f"    Evidence: {anomaly['evidence']}")
```

---

*ATLAS | Team Brain Implementation Lead | 2026-03-10*
*FINAI Forensic Suite | Private Tool | Logan Smith / Metaphy LLC*
