# AutoGuard implementation status

## Original project modules retained
- Dashboard, synthetic live telemetry, rules, Isolation Forest, diagnosis, orchestrator, proposal scheduling, simulated engagement.

## Implemented in this updated working package
- Phase 11: Repair & Feedback record creation and frontend form.
- Phase 12: SQLite persistence for repair records, CAPA records, and application audit events.
- Phase 13: descriptive component/outcome/repeat-repair insights based on submitted records.
- Phase 14: CAPA record creation with root-cause and action fields.
- Phase 15: manually recorded CAPA status and verification note workflow.
- Basic API and frontend integration for these modules.

## Not yet implemented / not verified
- Phase 16: LLM-driven LangGraph orchestration.
- Phase 17: RAG and service-manual/knowledge retrieval.
- Phase 18: OR-Tools scheduling optimization.
- Phase 19: production security controls, UEBA and authentication (audit event prototype only).
- Phase 20: MLflow tracking and proper model evaluation.
- Phase 22: comprehensive integration and automated tests.
- Phase 23: deployment configuration beyond local startup scripts.
- Phase 24: final documentation/demo polish.

The React production build could not be confirmed in this environment because the included dependency installation was incomplete and npm install timed out. Python files passed syntax compilation. Please run npm install and npm run build locally as part of verification.

## v0.5 - registration-driven service workflow
Added (existing modules unchanged): vehicle registration, registered vehicles joining live monitoring, automatic fault watcher, owner alert email with PDF, public owner response page (accept / reschedule / decline), capacity-checked booking, service-centre job-card email with approximate requirements and PDF, owner confirmation email with PDF, Service Requests dashboard, email provider abstraction (SMTP + Resend), optional admin key, Docker/Render deployment files, unit tests.

Still not implemented: service-centre acknowledgement link, real telemetry ingestion, user accounts/roles, rate limiting, non-Latin scripts in PDFs, a durable job queue (a restart re-sends anything left queued but is not a queue), production Vite build verification in the build environment.
