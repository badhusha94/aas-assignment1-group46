# Week-1 KT Call Transcript & Slack Handoff Notes — EMP-1001 (Aarav Mehta)
Source: Microsoft Teams KT Recording + #data-platform-onboarding Slack
Captured: 2026-11-24T09:15:00+05:30

[Senior Engineer - Ananya]:
"Welcome Aarav! A few things that are NOT written in the official JD-DE-L2 document:
1. All legacy Airflow DAGs in prod MUST start with the `finops_dp_` prefix, otherwise the automated Terraform linter fails on Thursday night.
2. Any schema change or backfill requires Monday CAB release sign-off — don't push directly to prod even if Jenkins is green.
3. Every Snowflake and Airflow task must include `cost_center=AI_PLAT_2026` tags or the nightly FinOps reaper terminates the run at 02:00 IST.
4. Watch out for the upstream CRM vendor: they drop unannounced Friday schema patches, so wire your ingestion task into the Quarantine gate before writing Silver Parquet."
