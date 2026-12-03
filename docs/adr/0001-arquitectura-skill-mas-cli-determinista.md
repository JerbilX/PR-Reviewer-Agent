---
status: accepted
date: 2026-11-21
decision-makers: [JerbilX, Antigravity]
supersedes: []
superseded-by: []
---

# 0001 - Arquitectura Skill Antigravity + CLI Determinista en Python Stdlib

## Contexto y Planteamiento del Problema
Necesitamos un agente revisor de Pull Requests (`PR-Reviewer-Agent`) reutilizable para cualquier repositorio que opere con flujo `issue-driven-workflow` y ADRs (`docs/adr/`). El sistema debe recolectar contexto completo del PR (diff, issues vinculadas, reglas locales, ADRs y estado de checks), auditar con criterio de Staff Software Engineer y publicar el veredicto en GitHub sin fricción operativa ni costos adicionales por token en APIs externas.

## Impulsores de la Decisión (Decision Drivers)
* **YAGNI y cero sobreingeniería:** Evitar frameworks de agentes pesados, servidores o dependencias externas innecesarias.
* **Cero costo adicional de APIs:** Aprovechar el modelo activo de Antigravity en lugar de requerir `GEMINI_API_KEY` u otros secrets en cada repositorio.
* **Integración nativa sin fricción:** Dispararse automáticamente en tareas N2 y ejecuciones `/goal` dentro de `issue-driven-workflow`, usando un subagente con contexto limpio para evitar sesgo de autor.
* **Determinismo y testabilidad:** La recolección de contexto y la regla dura de veredicto (`BLOCKER` / test fallido impide `APPROVE`) deben estar garantizadas por código testeado, no solo por prompt.

## Opciones Consideradas
* **Opción 1: Skill de Antigravity + CLI determinista en Python stdlib (`gh` + `git`)**
  * *Pro:* Cero dependencias externas, costo \$0 en APIs, acceso completo al entorno local para ejecutar tests reales, y 100% testeable con `unittest` mockeando `gh`/`git`.
  * *Contra:* La ejecución es local/bajo demanda (disparada por el usuario o por `issue-driven-workflow`), no corre desatendida en la nube ante PRs externos sin intervención local.
* **Opción 2: GitHub Action headless con llamada directa a API de LLM**
  * *Pro:* Se ejecuta automáticamente en GitHub ante cualquier PR.
  * *Contra:* Requiere configurar API Keys y secrets en cada repo, genera costo por token y no puede inspeccionar fácilmente el entorno completo ni repreguntar antes de publicar.

## Decisión Adoptada
Opción elegida: **"Opción 1: Skill de Antigravity + CLI determinista en Python stdlib (`gh` + `git`)"**, porque satisface todos los impulsores con la mínima complejidad posible. Se separa en:
1. `collector.py` y `publisher.py` en Python stdlib (`>=3.11`) usando `gh` CLI y `git`.
2. `prompts/staff_reviewer.md` y `skill/pr-reviewer/SKILL.md` para la auditoría cognitiva.
3. Fallback automático en `publisher.py` a `gh pr review --comment` cuando el usuario autenticado en `gh` coincide con el autor del PR (restricción de GitHub API).

### Consecuencias
* **Positivas:**
  * Instalación trivial (`pip install -e .` o ejecución directa) sin dependencias de terceros.
  * Regla dura de veredicto (`REQUEST_CHANGES` obligatorio ante `BLOCKER` o checks fallidos) aplicada determinísticamente en código.
  * Reutilizable en cualquier repositorio mediante el Skill global e integrado en `issue-driven-workflow` (Paso 6.5 para N2 y `/goal`).
* **Negativas / Trade-offs:**
  * Requiere `gh` CLI autenticado en el entorno local.
  * Si en el futuro se desea ejecución 100% cloud en GitHub Actions, deberá agregarse un adaptador LLM headless sobre `collector` y `publisher`.
