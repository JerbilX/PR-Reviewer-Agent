---
name: pr-reviewer
description: >-
  Audit GitHub Pull Requests with Staff Software Engineer criteria against linked
  Issue acceptance criteria, repository rules (.agents/rules/, CONTRIBUTING.md),
  ADRs (docs/adr/), tests, and code quality. ACTIVATE whenever asked to review a PR,
  or automatically during issue-driven-workflow Paso 6.5 (N2 tasks and /goal runs).
---

# PR-Reviewer-Agent Skill

Skill reutilizable para auditar cualquier Pull Request en GitHub y publicar el veredicto estructurado (`APPROVE` o `REQUEST_CHANGES`).

## Ubicación del CLI
Si `pr-review` no está instalado en `$PATH`, invocarlo directamente desde el repositorio `PR-Reviewer-Agent`:
```bash
PYTHONPATH=/home/jerbilx/Proyectos-IA-V3/PR-Reviewer-Agent/src python3 -m pr_reviewer.cli
```

## Protocolo de Ejecución

### Paso 1: Recolectar Contexto Determinista
Ejecutar `gather` pasando el `owner/repo` o el path local del repositorio (`.`) y el número de PR:
```bash
PYTHONPATH=/home/jerbilx/Proyectos-IA-V3/PR-Reviewer-Agent/src python3 -m pr_reviewer.cli gather <repo_or_path> <pr_number> --out /tmp/pr_context_<pr_number>.json
```
Leer el JSON generado (y si el repositorio está en local, inspeccionar archivos completos si el diff no alcanza para validar contexto o dependencias).

### Paso 2: Verificar Tests y Linters
1. Revisar el campo `checks` del contexto recolectado (`checks_passed = false` si algún check tiene `bucket` en `fail` o `cancel`).
2. Si se está auditando un path local cuya rama coincide con el PR (o se puede revisar en local), ejecutar la suite de tests y linters del proyecto (`pytest`, `unittest`, `ruff`, etc.) para confirmar `tests_passed`.

### Paso 3: Auditar con Rúbrica Staff Engineer
Aplicar íntegramente la rúbrica en [`/home/jerbilx/Proyectos-IA-V3/PR-Reviewer-Agent/prompts/staff_reviewer.md`](/home/jerbilx/Proyectos-IA-V3/PR-Reviewer-Agent/prompts/staff_reviewer.md):
- Cumplimiento 100% de Criterios de Aceptación de las Issues vinculadas.
- Bugs lógicos, casos borde, condiciones de carrera y código muerto.
- YAGNI, modularidad, DRY y respeto por ADRs vigentes (`docs/adr/`), `.agents/rules/` y `CONTRIBUTING.md`.
- Coherencia de documentación/README si hubo cambios visibles.
- Cobertura de tests y resultado de checks/linters.

### Paso 4: Validar Guardrail y Publicar Review
1. Escribir el JSON del veredicto siguiendo el esquema de `staff_reviewer.md` en `/tmp/pr_review_<pr_number>.json`.
2. Publicar el review en GitHub (el CLI aplica automáticamente el guardrail de veredicto y el fallback a `--comment` cuando `viewer_login == pr_author`):
```bash
PYTHONPATH=/home/jerbilx/Proyectos-IA-V3/PR-Reviewer-Agent/src python3 -m pr_reviewer.cli publish <repo_or_path> <pr_number> --review-json /tmp/pr_review_<pr_number>.json --pr-author <pr_author> --viewer-login <viewer_login>
```
*(Si el usuario pidió explícitamente no publicar en GitHub, agregar `--dry-run`.)*
3. Limpiar archivos temporales (`/tmp/pr_context_<pr_number>.json`, `/tmp/pr_review_<pr_number>.json`) y reportar el veredicto final junto con los hallazgos clasificados por severidad.
