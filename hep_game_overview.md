# HEP Game: Concept and Real-Case Data Integration Ideas

## What the HEP game can be
A practical interpretation of a **HEP (History, Examination, Plan) game** is a training simulation where players solve clinical-style cases by:
1. Taking focused history,
2. Choosing relevant examinations/investigations,
3. Building a diagnosis and management plan,
4. Receiving feedback and a score.

This kind of game works well for medical education because it turns reasoning into an interactive loop (question -> evidence -> decision -> feedback).

## Core gameplay loop
- **Case selection**: choose a specialty or difficulty.
- **Data gathering**: ask history questions, review findings, request tests.
- **Decision phase**: submit differential diagnosis and final plan.
- **Scoring & debrief**: compare player actions against expected reasoning, timing, safety checks, and costs.

## Suggested database model for real cases
To support realistic cases, use a relational database (e.g., PostgreSQL) with these entities:

- `cases`
  - `id`, `title`, `specialty`, `difficulty`, `learning_objectives`, `source`, `created_at`
- `case_versions`
  - `id`, `case_id`, `version`, `status` (draft/reviewed/published), `author`, `reviewer`
- `patient_profiles`
  - demographics and baseline risk factors
- `history_items`
  - prompted and hidden history facts with tags ("red flag", "key clue")
- `exam_findings`
  - physical exam and bedside findings
- `investigations`
  - available tests, cost/time penalties, normal ranges
- `diagnoses`
  - correct diagnosis + acceptable differentials
- `management_steps`
  - treatments, escalation criteria, contraindications
- `scoring_rules`
  - weighted rubric for reasoning quality, safety, efficiency
- `references`
  - literature/guideline links and evidence quality labels

## How to use real-world data safely
If you want "real" cases, prefer a layered approach:

1. **De-identified source cases** from hospital teaching files, published CPC cases, and open datasets.
2. **Clinical abstraction** by domain experts into structured fields (history, findings, timeline).
3. **Educational normalization** to ensure each case has clear teaching points and consistent difficulty.
4. **Governance review** (privacy, ethics, bias, and pedagogy) before publishing.

Never store direct identifiers. Add automated PHI checks in ingestion pipelines.

## Integration architecture ideas
- **Case ingestion service**: imports CSV/FHIR-like payloads into staging tables.
- **Curation UI**: lets clinicians edit, tag, and approve cases.
- **Game API**: serves case state progressively (only reveals data when requested).
- **Analytics module**: tracks common mistakes and case difficulty calibration.
- **Versioned content delivery**: lets you improve cases without breaking existing player sessions.

## Practical roadmap
1. Build a minimal schema (`cases`, `history_items`, `exam_findings`, `diagnoses`, `scoring_rules`).
2. Seed with 20-50 manually curated, de-identified teaching cases.
3. Add an admin review workflow (draft -> reviewed -> published).
4. Add telemetry to measure where learners fail and refine cases.
5. Expand with guideline-linked explanations and adaptive difficulty.

## High-value enhancements
- **Case similarity search**: find related cases by features and diagnosis.
- **Adaptive case generation**: choose next case based on learner weaknesses.
- **Explainable scoring**: show exactly why a decision gained/lost points.
- **Bias monitoring dashboards**: detect skew by age/sex/comorbidity representation.
- **Interoperability**: map case fields to FHIR resources for easier import/export.
