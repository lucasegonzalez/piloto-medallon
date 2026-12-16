"""Ningún error se traga en silencio.

Regla (ver docs/estandares.md): no se permite `except:` solo, ni `except Exception`
(o BaseException) salvo que la línea diga por qué con "# justificado:". Y ningún `except`
puede tener como única instrucción `pass`: si se decide seguir, se dice qué pasó.
"""
import ast
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
CARPETAS = ["spark", "gobierno", "origen_sql", "dba", "dags"]
SUELTOS = ["pipeline.py", "estado.py", "recorrido.py", "airflow_local.py", "generar_datos.py"]


def archivos():
    for c in CARPETAS:
        yield from (BASE / c).glob("*.py")
    for s in SUELTOS:
        if (BASE / s).is_file():
            yield BASE / s


def problemas_de(ruta: Path) -> list[str]:
    fuente = ruta.read_text(encoding="utf-8")
    lineas = fuente.splitlines()
    salida = []
    for nodo in ast.walk(ast.parse(fuente)):
        if not isinstance(nodo, ast.ExceptHandler):
            continue
        linea = lineas[nodo.lineno - 1]
        donde = f"{ruta.relative_to(BASE)}:{nodo.lineno}"
        if nodo.type is None:
            salida.append(f"{donde}: `except:` sin tipo")
        nombres = ({n.id for n in ast.walk(nodo.type) if isinstance(n, ast.Name)}
                   | {n.attr for n in ast.walk(nodo.type) if isinstance(n, ast.Attribute)}
                   if nodo.type is not None else set())
        if nombres & {"Exception", "BaseException"} and "justificado:" not in linea:
            salida.append(f"{donde}: `except Exception` sin '# justificado:'")
        if len(nodo.body) == 1 and isinstance(nodo.body[0], ast.Pass):
            salida.append(f"{donde}: el error se traga con `pass`")
    return salida


def test_sin_errores_silenciosos():
    todos = [p for a in archivos() for p in problemas_de(a)]
    assert not todos, "Errores silenciosos:\n" + "\n".join(todos)
