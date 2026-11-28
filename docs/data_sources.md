# Data sources and licensing

The City of Chicago owns the Divvy system data. Lyft Bikes and Scooters, LLC
operates Divvy and makes the trip history available under its data license.
The archive publishes monthly ZIP files. The pipeline uses that archive's S3
listing and downloads individual monthly ZIPs to a local workspace.
[Divvy system data](https://divvybikes.com/system-data) ·
[Official trip history archive](https://divvy-tripdata.s3.amazonaws.com/index.html)

The agreement governs access, analysis, and sharing. It restricts stand-alone
redistribution and permits use as source material in noncommercial analyses,
reports, or studies under its terms. Consult the agreement before reusing or
redistributing files. The project keeps production source and ride-level
outputs local. The repository includes five illustrative test rides and
historical aggregate tables and plots used to explain the analytical workflow.
[Divvy Data License Agreement](https://divvybikes.com/data-license-agreement)

The reports compare anonymized trips, using the rider category attached to
each trip. The archive provides trip activity rather than customer histories
and has its own source-side filtering. The [cleaning methodology](cleaning_methodology.md)
documents the additional eligibility rules applied by this project.

The repository currently has no separate project code license. The owner
retains the decision about whether to grant a code license. The third-party
data remains governed by the provider's agreement.
