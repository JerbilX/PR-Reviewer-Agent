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
Invocar el binario `pr-review` instalado en `$PATH` (`pip install --user --no-build-isolation --no-deps -e .`). Si no estuviera en `$PATH`, usar como fallback portable:
```bash
PYTHONPATH="$HOME/Proyectos-IA-V3/PR-Reviewer-Agent/src" python3 -m pr_reviewer.cli
```

## Protocolo de Ejecución

### Paso 1: Recolectar Contexto Determinista
Ejecutar `gather` pasando el `owner/repo` o el path local del repositorio (`.`) y el número de PR:
```bash
pr-review gather <repo_or_path> <pr_number> --out /tmp/pr_context_<pr_number>.json
```
Agregar `--compact` en repositorios locales (o cuando no necesites cuerpos completos de `docs/adr/` ni reglas extensas): resume `governance_docs`, conserva metadatos + criterios de aceptación y, si hay `local_path`, reemplaza el `diff` crudo por un resumen por archivo (`+added/-removed`) para evitar cargar el código dos veces en la ventana. El JSON se serializa con `indent=2` para permitir lecturas por rangos de líneas; inspeccionar archivos o diffs puntuales directamente en `local_path` (`git diff`, `read_file`).

### Paso 2: Verificar Tests y Linters
1. Revisar `checks` en el JSON recolectado (`checks_passed = false` si algún check tiene `bucket` en `fail` o `cancel`).
2. Si el repo está en local en la rama del PR, ejecutar su entrypoint de verificación en orden de prioridad (`./scripts/check.sh` → `make check` → `./build.sh check` → runners/linters nativos como `pytest`, `unittest`, `ruff`, etc.) para confirmar `tests_passed` con salida real observada.

### Paso 3: Auditar con Rúbrica Staff Engineer
Aplicar íntegramente la rúbrica, reglas de severidad y esquema JSON de salida definidos en [`../../prompts/staff_reviewer.md`](../../prompts/staff_reviewer.md) (única fuente de verdad).

### Paso 4: Validar Guardrail y Publicar Review
1. Escribir el JSON del veredicto siguiendo el esquema de `staff_reviewer.md` en `/tmp/pr_review_<pr_number>.json`.
2. Publicar el review en GitHub (el CLI aplica automáticamente el guardrail de veredicto y el fallback a `--comment` cuando `viewer_login == pr_author`):
```bash
pr-review publish <repo_or_path> <pr_number> --review-json /tmp/pr_review_<pr_number>.json --pr-author <pr_author> --viewer-login <viewer_login>
```
*(Si el usuario pidió explícitamente no publicar en GitHub, agregar `--dry-run`.)*
3. Limpiar archivos temporales (`/tmp/pr_context_<pr_number>.json`, `/tmp/pr_review_<pr_number>.json`) y reportar el veredicto final junto con los hallazgos clasificados por severidad.
