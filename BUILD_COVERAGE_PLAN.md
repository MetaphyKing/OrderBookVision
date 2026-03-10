# OrderBookVision - Build Coverage Plan
**Phase 1 Output | Build Protocol v1.0**
**Date:** March 10, 2026
**Builder:** ATLAS (Team Brain Implementation Lead)
**Version:** 1.0.0 (MVP - Heatmap Engine)

---

## PROJECT OVERVIEW

**Tool Name:** OrderBookVision
**Tool Number:** #99
**Classification:** PRIVATE (FINAI Suite)
**Priority:** P0 - Pending tool request from FORGE (TOOL_REQ_ORDERBOOKVISION_001)
**Repository:** DonkRonk17/OrderBookVision (PRIVATE)

### Problem Statement
Financial regulators and investigators need to visually detect manipulation patterns in Level 2
order book data. Layering, spoofing, and wash trading leave characteristic visual signatures in
the price/time/volume space that are difficult to see in raw numbers but immediately obvious in
heatmap form. No existing Team Brain tool converts LOB data to visual heatmaps.

### Solution
OrderBookVision transforms Level 2 order book snapshots into heatmap images (price × time,
color intensity = volume), computes anomaly scores for common manipulation patterns, and exports
findings in formats compatible with InvestigationWeb3D and TemporalForensics.

### MVP Scope (v1.0)
This is the **Heatmap Engine MVP** — the visual foundation. CNN anomaly detection is Phase 2.

**IN SCOPE:**
- LOB data ingestion (CSV, JSON, stdin pipe)
- Heatmap generation (price × time matrix, volume-weighted color)
- 4 manipulation detectors (statistical, non-CNN):
  1. Layering detector (order placement/cancellation asymmetry)
  2. Spoofing detector (large orders near best bid/ask with rapid cancellation)
  3. Quote stuffing detector (order volume bursts with minimal fills)
  4. Wash trading detector (offsetting buy/sell at same price/time)
- Anomaly scoring (0-100 per pattern per time window)
- Export: PNG heatmap, JSON report, CSV anomaly timeline
- InvestigationWeb3D integration: EVIDENCE node export format
- TemporalForensics integration: pattern timestamp export
- CLI: full argparse interface
- Demo mode: generates synthetic LOB data for testing

**OUT OF SCOPE (Phase 2):**
- CNN spatial pattern recognition
- Real-time streaming ingestion
- FINAI pipeline integration
- Vast.ai / GPU compute

---

## INTEGRATION POINTS

| System | Direction | Format | Purpose |
|--------|-----------|--------|---------|
| InvestigationWeb3D | OUT → | JSON (IW3D EVIDENCE format) | Visual evidence nodes |
| TemporalForensics | OUT → | JSON (TF pattern format) | Anomaly timestamps for pattern matching |
| SynapseLink | OUT → | Synapse post | Completion announcements |
| FINAI Pipeline | OUT → | JSON report | Signal generation (future) |
| stdin/CSV/JSON | IN → | Standard LOB format | Data ingestion |

---

## SUCCESS CRITERIA

| Criterion | Target | Measurement |
|-----------|--------|-------------|
| Heatmap generation | All LOB formats supported | Unit tests pass |
| Detection accuracy | 4 pattern types detected | Integration tests pass |
| Output quality | Heatmaps visually informative | Manual verification |
| Performance | 10k rows < 5 seconds | Benchmark test |
| Test coverage | 10+ unit, 5+ integration | Test suite count |
| Documentation | README 400+ lines | Line count check |
| Zero crashes | All edge cases handled | Error test suite |

---

## RISK ASSESSMENT

| Risk | Probability | Impact | Mitigation |
|------|-------------|--------|------------|
| matplotlib not available | Low | High | Fallback to ASCII heatmap mode |
| LOB data format variation | Medium | Medium | Flexible parser with column mapping |
| False positive detectors | Medium | Medium | Configurable thresholds, scoring not binary |
| Large data memory usage | Low | Medium | Chunked processing for 1M+ row files |
| Complex statistical math | Low | Low | Use stdlib statistics module |

---

## DELTA CHANGE DETECTION PHILOSOPHY

Following Logan's Insight: Start simple, add complexity only when proven necessary.

**Heatmap:** Simple 2D matrix fill with matplotlib imshow — no complex rendering
**Layering:** Simple ratio: (cancelled orders / placed orders) per price level
**Spoofing:** Simple threshold: large order near BBO that disappears in N ticks
**Quote Stuffing:** Simple burst detection: orders per second exceeds N× baseline
**Wash Trading:** Simple offset finder: buy + sell at same price within T seconds

No ML, no models, no external APIs. Pure mathematics on the order book data.

---

## FILE STRUCTURE

```
OrderBookVision/
├── orderbookvision.py          # Main script (~700 LOC)
├── test_orderbookvision.py     # Test suite (15+ unit, 5+ integration)
├── README.md                   # 400+ lines, professional
├── EXAMPLES.md                 # 10+ working examples
├── CHEAT_SHEET.txt             # Quick reference
├── LICENSE                     # MIT
├── requirements.txt            # matplotlib (one dep)
├── setup.py                    # pip installable
├── .gitignore
├── BUILD_COVERAGE_PLAN.md      # This file
├── BUILD_AUDIT.md              # Phase 2 output
├── ARCHITECTURE.md             # Phase 3 output
├── BUILD_REPORT.md             # Phase 8 output
└── branding/
    └── BRANDING_PROMPTS.md     # DALL-E prompts
```

---

## QUALITY REQUIREMENT

99%+ quality before proceeding to Phase 2 (Tool Audit).

**Pre-flight check:**
- [x] Problem is real and valuable (FINAI forensic analysis)
- [x] Scope is appropriate for one session
- [x] Integration points identified
- [x] No duplicate tool exists
- [x] Delta philosophy applied
- [x] File structure defined

**Phase 1 Quality Score: 100%**

---

*Document Owner: ATLAS | Team Brain Implementation Lead*
*Part of: FINAI Forensic Suite*
*Build Protocol v1.0 Compliant*
