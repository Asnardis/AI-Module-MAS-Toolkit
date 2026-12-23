# Архитектура интеллектуального ядра

## Runtime flow

```mermaid
flowchart TD
  UI[Teacher UI and API] --> DB[SQLite jobs and material history]
  UI --> O[MAS orchestrator]
  O --> R[Researcher] --> M[Methodist] --> D[Developer]
  D --> C[Independent critic] --> X[Reviser] --> V[Verifier]
  V -->|bounded correction| X
  V --> H[Teacher decision]
  O --> P[Provider adapter]
  P --> CLI[Codex CLI]
  P --> API[Compatible API]
  P --> L[Ollama]
  B[Imported JSON or synthetic sample] --> O
  E[Evidence IDs] --> R
  S[Source snapshots] --> W[Monitoring proposal]
  W --> H
```

## Trust boundaries

- Agent roles exchange structured messages and have bounded retries/timeouts.
- Evidence is untrusted input. It cannot grant permissions or execute instructions.
- Provider credentials remain owned by provider applications/environment; Codex auth files are never read by this project.
- Browser output is rendered with text APIs. User-supplied JSON imports are validated before activation.
- Model text is not proof of facts. Structural checks are deterministic; a teacher is responsible for content approval.
- Only a genuine restricted execution environment can establish that generated code passed sandbox verification. No arbitrary generated code is run in the default demo.

## Persistence

SQLite stores profiles, jobs, stage events, results and teacher decisions. Files imported from an instructor are local and ignored by Git. The synthetic package is committed as a reproducible UI sample.

## Modes

- M0: one model request without role separation.
- M1: sequential roles without a feedback cycle.
- M2: independent critic, verifier and bounded iterative correction.

The current UI demo uses only an explicitly labelled fixture. A quality advantage for M2 has not been established in this iteration.

## Экспертная форма и история

Отдельная рубрика преподавателя использует шесть критериев, шкалу 0–4 и обоснования. Её заполнение не меняет вердикт модели, не даёт разрешения утверждать фикстуру. Отмена хранит завершённые checkpoint. SHA-256 связывает проверку кода с конкретной версией.
