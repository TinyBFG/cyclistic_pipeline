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
- GitHub Actions installs the declared dependencies and runs the fixture suite
  on Ubuntu with Python 3.14. Local verification uses Windows and Python 3.14.5.
- The local Power BI project has six interactive views and explicit DAX
  measures. Desktop reopened and refreshed it, and the verification export
  reconciled to its displayed totals. The user-facing guides describe
  [Power BI setup](power_bi_setup.md) and [Tableau construction](bi_export_guide.md).
- The Windows [refresh helper](refresh_setup.md) checks eligibility and logs
  each attempt. Fixture tests cover unchanged-input skips and retries. Live
  verification used check-only mode. Recurring activation remains an owner
  setup step after merge.

Verification used the live source listing, the latest monthly archive in an
isolated folder, the 62-test Windows suite, and the complete pipeline on a fixed
480,000-row sample. An independent regrouping matched all 7,234 BI groups,
479,809 unique rides, and 6,119,626.515767 ride minutes. Sampled peak RSS fell
30.2% in the paired sample benchmark.

Full production-sized benchmarking remains pending on a machine with enough
available RAM. Rerun the pipeline after an output write failure so the CSV and
PNG artifacts all come from one successful run. The case study template is
ready for analyst interpretation.

## Publication checklist

1. Review the completion PR and merge it into `main`.
2. Confirm the fixture workflow succeeded on the merged revision.
3. Update a clean checkout of `main` and run the [installation and verification
   commands](../README.md). Check the merged revision and current release status.
4. Create a GitHub release draft targeting that reviewed `main` revision.
   Use `v1.0.0` and these notes after checking for an existing tag. Keep local
   data, report caches, and private metadata out of the release.
5. Publish once the owner authorizes publication and the merge verification is
   complete. Follow the [Windows refresh setup](refresh_setup.md) separately
   when ready to activate recurring refresh.
