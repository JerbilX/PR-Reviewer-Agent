# PR-Reviewer-Agent

Agente revisor técnico automatizado de Pull Requests en GitHub con criterio de **Staff Software Engineer**, diseñado para flujos **issue-driven** y **ADRs** (`docs/adr/`).

## Características
- **Recolección determinista (`collector.py`):** Resuelve `owner/repo` o path local, obtiene diff (`gh pr diff`), metadata, checks (`gh pr checks`), Issues vinculadas (`gh issue view`) y gobernanza local (`.agents/rules/`, `CONTRIBUTING.md`, `docs/adr/` filtrando ADRs `rejected`/`superseded`).
- **Guardrail de veredicto (`publisher.py`):** Impide por código emitir `APPROVE` si existe algún hallazgo `BLOCKER`, algún criterio de aceptación incumplido o tests/checks fallidos.
- **Publicación segura en GitHub (`gh pr review`):** Usa `--approve` / `--request-changes` en reviews de terceros y hace fallback automático a `--comment` cuando el revisor coincide con el autor del PR (restricción de la API de GitHub).
- **Skill reutilizable para Antigravity (`skill/pr-reviewer/SKILL.md`):** Costo \$0 en APIs externas, integrable en `issue-driven-workflow` (Paso 6.5 para tareas N2 y `/goal`).

## Requisitos
- Python >= 3.11 (cero dependencias externas de runtime)
- `git` y `gh` CLI autenticado (`gh auth status`)

## Uso rápido (CLI)

Recolectar contexto de un PR:
```bash
PYTHONPATH=src python3 -m pr_reviewer.cli gather owner/repo 12 --out /tmp/context.json
```

Validar guardrail y publicar un review (o `--dry-run` para previsualizar):
```bash
PYTHONPATH=src python3 -m pr_reviewer.cli publish owner/repo 12 --review-json /tmp/review.json --dry-run
```

Instalación editable opcional para usar `pr-review` en `$PATH`:
```bash
pip install --no-build-isolation --no-deps -e .
```

## Uso como Skill global en Antigravity
Enlazar el skill en `~/.gemini/config/skills/pr-reviewer`:
```bash
ln -s /home/jerbilx/Proyectos-IA-V3/PR-Reviewer-Agent/skill/pr-reviewer ~/.gemini/config/skills/pr-reviewer
```

## Tests
```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```
