# Alex Morgan

Staff Software Engineer — San Francisco Bay Area (open to remote)

alex.morgan.example@email.com  
+1-555-0100  
https://linkedin.com/in/alexmorgan-example  
https://github.com/amorgan-example

## Summary

Backend-leaning engineer with 8 years shipping distributed systems, data-intensive services, and platform tooling. Comfortable spanning technical strategy and hands-on delivery: SLOs, multi-team programs, and production ownership.

## Skills

Languages: Java, Go, Python, SQL  
Backend: Spring Boot, microservices, Kafka, PostgreSQL, change data capture  
Cloud and ops: AWS (ECS, S3), Terraform, GitHub Actions, game days  
Reliability: SLOs, error budgets, OpenTelemetry, Grafana, incident response  
Other: Payments systems, ledger patterns, capacity planning

## Experience

### Staff Software Engineer — Northwind Commerce

Remote | Jan 2023 – Present

- Drove payments resiliency program across 4 teams (Java, Spring, Kafka, PostgreSQL): standardized idempotency keys, reconciliation jobs, and audit trails; reduced revenue-impacting payment failures by 62 percent year over year.
- Established org-wide SLO and error budget guidance and review cadence for 25 plus critical services; partnered with leadership on quarterly capacity planning.
- Incident commander for multiple severity-1 events; postmortems led to durable control-plane changes and game-day automation.

### Senior Software Engineer — Helios FinTech

San Francisco, CA | Jan 2022 – Dec 2022

- Built ledger microservices with strict double-entry invariants; introduced PostgreSQL partitioning and hot-row mitigation for high-write accounts.
- Implemented change-data capture patterns for downstream analytics without impacting OLTP latency budgets.

### Software Engineer II — Crucible Analytics

San Francisco, CA | Jan 2020 – Dec 2021

- Owned ingestion subsystem for event pipelines (Go, Kafka, S3, Spark jobs); delivered backpressure-aware consumers and replay tooling.
- Cut infrastructure spend by 18 percent via right-sizing, compression, and tiered storage policies while meeting latency SLOs.

### Software Engineer — Atlas Mobility

Oakland, CA | Jan 2018 – Dec 2019

- Shipped route optimization APIs (Python, FastAPI) and integration tests for driver mobile clients.
- Maintained AWS ECS and Terraform pipelines and on-call runbooks for core dispatch services.

## Projects

### Reliability guild — Error budget in a box

Stack: Go, OpenTelemetry, Grafana. Internal library and templates for SLO dashboards, burn-rate alerts, and service readiness checklists; adopted by 30 plus services.

### streamliner-cli (open source)

Stack: Rust, GitHub Actions. CLI to profile CI pipelines; contributed retry analytics module adopted upstream.

## Education

B.S. Computer Science — University of California, Example (2014 – 2018)  
Coursework: Distributed Systems, Operating Systems, Databases.

## Honors and Awards

- Outstanding Teaching Assistant — Systems Programming (UC Example, 2017)
- Northwind Spotlight Award — cross-functional delivery (2025)
- HackEx 2017 — 1st place, campus-wide (streaming aggregation challenge)
