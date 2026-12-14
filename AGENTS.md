# AGENTS.md

Las instrucciones de este proyecto están en `CLAUDE.md` (sirven para cualquier asistente:
OpenCode, Claude Code, Gemini…). Leelo completo antes de tocar código.

Resumen de lo que no se negocia:

- Datos ficticios siempre. Nunca nombres de instituciones reales ni datos personales.
- Nunca tocar otras carpetas de `~/Developer` salvo `vigia-datos` y `vigia-prueba` (solo
  lectura de esta última, salvo que Lucas pida otra cosa).
- Vigía nunca recibe filas: solo estructura, reglas, conteos, fechas y estados.
- Nada a `main` sin que Lucas lo apruebe. Antes de pedirlo, el agente `verificador` tiene
  que dar todo coincide y el `guardian` no tiene que encontrar nada.
- Cada paso nuevo del pipeline: `PASOS` en `pipeline.py`, su entrada en
  `gobierno/circuito.py` (`QUE_ES`: herramienta, qué hace, qué hacer si falla), su control
  en `estado.py` y su fila en `docs/guia-de-uso.md`.

Agentes (`.opencode/agents/`): `verificador` y `guardian`.
Skills (`.claude/skills/`): `nuevo-proyecto` y `como-venimos`.
