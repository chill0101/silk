# Silk dentro de una aplicación FastAPI

[Instalar el motor y Silk Studio desde paquetes](PAQUETES.md) · [Casos de uso](CASOS_DE_USO.md)

[Montar Silk Studio en FastAPI con autoguardado, revisión en Python y control de versiones](STUDIO_FASTAPI.md).

El SDK de Python se ejecuta en el proceso del anfitrión. La aplicación decide quién puede revisar cada archivo, qué guía está aprobada y si admite cambios. Silk Studio es opcional. El ejemplo funciona sin Docker, sin procesos MCP y sin otro servicio de diseño.

## Separación de responsabilidades

| Capa | Archivo | Función |
|---|---|---|
| Aplicación | [application.py](../examples/hexagonal/application.py) | `ReviewDesign` depende del puerto `Auditor`. Devuelve un resultado propio sin importar FastAPI ni Silk. |
| Entrada | [http_api.py](../examples/hexagonal/http_api.py) | Recibe bytes, limita la carga a 8 MiB y delega el trabajo síncrono a un hilo. |
| Salida | [adapter.py](../examples/hexagonal/adapter.py) | Abre el archivo con `Design.from_bytes` y ejecuta `design.audit` con la guía y los roles del servidor. |
| Composición | [main.py](../examples/hexagonal/main.py) | Conecta el puerto con el adaptador y monta el router. |
| Verificación | [check.py](../examples/hexagonal/check.py) | Usa un doble del puerto y ejecuta solicitudes ASGI contra el adaptador real. |

## Ejecutar la demo

Desde la raíz del repositorio en PowerShell, con Python 3.11 o superior y uv, ejecutá lo siguiente.

```powershell
uv sync --project python --locked --extra server
uv run --project python --locked --extra server python -m examples.hexagonal.check
uv run --project python --locked --extra server uvicorn examples.hexagonal.main:app --host 127.0.0.1 --port 8020
```

En otra terminal, desde la misma carpeta, enviá el archivo como cuerpo binario.

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8020/designs/review/svg -ContentType image/svg+xml -InFile docs/planning/tarjeta/front.svg
```

La respuesta esperada es HTTP 200 con esta decisión.

```json
{"decision":"blocked","failures":["position/group42"],"proposals":["position/group42"]}
```

La solicitud fue procesada correctamente. La tarjeta sigue bloqueada por la posición de la marca. La propuesta es un identificador que permite solicitar una simulación. Este endpoint de lectura no aplica cambios.

La demo solo tiene roles validados para los bytes de la tarjeta de referencia. Otros archivos importables, incluidos AI o PDF, devuelven `needs_review`. Los IDs de una capa no prueban su identidad. Una entrada inválida devuelve 422 y una carga excesiva devuelve 413.

## Integración en tu aplicación

Instalá el wheel privado desde tu proyecto con `uv add /ruta/silu-0.4.0.dev0-py3-none-any.whl` o usá `uv add --editable /ruta/al/repositorio/python` en desarrollo. Conservá FastAPI en el anfitrión. El extra `server` es para ejecutar el ejemplo con el entorno del repositorio.

Copiá el paquete de ejemplo a tu estructura o importalo desde el checkout. En la composición de tu app podés usar el siguiente patrón.

```python
from pathlib import Path
from examples.hexagonal.adapter import SilkAuditor
from examples.hexagonal.application import ReviewDesign
from examples.hexagonal.http_api import router

def install_reviews(app, policy_dir: Path):
    audit = ReviewDesign(SilkAuditor(policy_dir))
    app.include_router(router(audit), prefix="/v1")
```

Para usar piezas reales, reemplazá la comparación con el SVG de muestra por la consulta de la guía y los vínculos de la revisión autorizada. Identificá organización, proyecto, versión y actor desde el anfitrión. Conservá la decisión, la cobertura, el informe completo y las pérdidas de importación junto al original. Validá las fuentes y los perfiles requeridos por cada control.

Antes de exponer la ruta agregá autenticación, autorización por proyecto, límites de concurrencia y tiempos máximos. El hilo evita bloquear el bucle de eventos. Para cargas costosas o archivos de terceros usá procesos aislados con límites de memoria y CPU. Medí rendimiento con tu volumen real. Para escribir usá [permisos, revisiones y confirmación](PERMISOS.md). Si integrás [Silk Studio](EDITOR.md), volvé a ejecutar las reglas en el servidor al publicar.
