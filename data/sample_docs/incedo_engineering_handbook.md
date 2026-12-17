# Incedo Engineering & Cloud Delivery Handbook

## 1. Purpose and Scope
This handbook defines standard engineering practices, CI/CD pipelines, Service Level Objectives (SLOs), and incident management procedures for Incedo Digital Engineering teams.

## 2. CI/CD and Release Standards
- All production services must pass automated unit tests, integration tests, and SAST/DAST security scans before merging to `main`.
- Minimum required unit test code coverage for core backend services is 85%.
- Deployments use blue-green or canary rollouts with automated rollback if 5xx error rate exceeds 1.0% over a 5-minute window.
- Pull requests require at least two peer approvals, including one from a Staff Engineer or Tech Lead.

## 3. Service Level Objectives (SLOs)
- Tier-1 Customer-Facing APIs: 99.95% monthly availability, p95 latency under 250ms.
- Internal GenAI Knowledge Services: 99.9% availability, p95 RAG query latency under 2,500ms.
- Vector Database Backup Frequency: Daily incremental snapshots with 30-day retention in encrypted object storage.

## 4. Incident Response SLAs
- Severity 1 (Production Outage / Data Exposure): 15-minute acknowledgment SLA, 4-hour target resolution, mandatory post-mortem within 48 hours.
- Severity 2 (Major Degradation): 30-minute acknowledgment SLA, 8-hour target resolution.
- Severity 3 (Minor Issue): 4-business-hour acknowledgment SLA, next-sprint resolution.
