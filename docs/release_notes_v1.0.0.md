# Proposed v1.0.0 release notes

- Rolling acquisition selects 12 distinct published Divvy months and uses a
  manifest to verify cached files. Downloads are staged, validated and swapped
  under a workspace lock, with recovery after an interrupted replacement.
- Cleaning retains optional station data and the first eligible ride for each
  global ride ID. It preserves leading zeroes and handles whole and fractional
  timestamp seconds.
- The pipeline reads only needed columns, filters in a single pass, and frees
  raw frames after cleaning. The benchmark guide reports paired sample runs and
  output comparisons.
- The BI activity export reconciles ride counts and minutes at its five-field
  grain. The BI guide covers weighted measures and Tableau workbook setup.
- PNG export works in a headless environment. The automated suite uses local,
  deterministic fixtures for acquisition, cleaning, aggregation and execution.

Verification used the live source listing, the latest monthly archive in an
isolated folder, 59 automated tests, and the complete pipeline on a fixed
480,000-row sample. An independent regrouping matched all 7,234 BI groups,
479,809 unique rides, and 6,119,626.515767 ride minutes. Sampled peak RSS fell
30.2% in the paired sample benchmark.

Full production-sized benchmarking remains pending on a machine with enough
available RAM. Rerun the pipeline after an output write failure so the CSV and
PNG artifacts all come from one successful run. The case study template is
ready for analyst interpretation.
