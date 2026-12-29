# Silk y Silk Studio

**Silk** es el motor gráfico que importa, mide, valida y transforma diseños. **Silk Studio** es el editor visual embebible para web y escritorio. Podés usar cada SDK sin montar el editor.

[Integrar Silk Studio y el motor con FastAPI y arquitectura hexagonal](docs/STUDIO_FASTAPI.md) · [Revisar archivos sin interfaz](docs/FASTAPI.md) · [Probar la tarjeta](#probar-una-corrección) · [Instalar los paquetes](docs/OPERACION.md)

El paquete `silk-engine` se importa como `silk_engine` en Python y Rust. Python también admite el import anterior `silu`. Python y Rust implementan el [contrato compartido](specification/openapi.json) y se pueden usar dentro de un programa sin levantar un servidor. El SDK web ejecuta Rust en un Worker mediante WebAssembly.

**0.4.0-beta.1** · [Licencia MIT](LICENSE) · [Notas y preparación de publicación](docs/BETA.md) · [Casos de uso y límites](docs/CASOS_DE_USO.md) · [Instalar y construir paquetes](docs/PAQUETES.md).

[Plan de 12 etapas](docs/planning/SILK.md) · [Estado y límites comprobados](docs/ESTADO.md) · [SDK y proyectos](docs/SDK.md) · [Controles](docs/CONTROLES.md) · [Crear guías desde manuales](docs/MANUALES.md) · [Campañas](docs/CAMPAÑAS.md) · [Editor y escritorio](docs/EDITOR.md) · [Agentes](docs/AGENTES.md) · [Permisos por proyecto](docs/PERMISOS.md) · [Compilación y pruebas](docs/OPERACION.md)

![Silk Studio con una tarjeta de ejemplo](docs/images/silk-studio.png)

## Nombres y compatibilidad

| Entrega | Uso |
|---|---|
| Silk para Python | Instalá el wheel y usá `from silk_engine import Design`. Los comandos `silk` y `silk-mcp` conviven con `silu` y `silu-mcp`. |
| Silk para Rust | Usá el crate `silk-engine`. La entrega Windows incluye `silk.exe` y su alias `silu.exe`. |
| SDK web | Instalá los archivos de `silk-engine` y `silk-studio`. Importá `Silk` desde `silk-engine` y `mount` desde `silk-studio`. |
| Silk Studio | Usá `<silk-studio>` o `mount`, el ejecutable `silk-studio.exe` o el lanzador `Iniciar-Silk-Studio.cmd`. |

Para migrar la web actualizá los imports al nuevo nombre de paquete. Se mantienen `Silu`, `SiluEditor`, `<silu-editor>`, los eventos `silu-*` y los identificadores del almacenamiento local. No hay que convertir documentos. Los paquetes se instalan desde archivos de la entrega.

## Comparar un cambio de logo y fondo

En **Controles → Probar cambios de logo y fondo** elegí una variante y el encuadre. Compará el lote y abrí **Comparar píxeles**. El motor verifica los identificadores, las versiones y las huellas de los componentes permitidos. Al aplicar, los dos cambios se confirman en una sola revisión. [Cómo configurar las reglas](docs/CONTROLES.md#revisar-una-instancia-y-un-fondo) y [cómo guardar el historial](docs/PERMISOS.md#restaurar-un-proyecto).

![Vista previa de dos correcciones](docs/images/corrections.png)

## Probar una corrección

En Windows con Docker Desktop iniciado, ejecutá `Iniciar-Silk-Studio.cmd`. En otras plataformas usá `docker compose up --build -d --wait --wait-timeout 90`. Abrí el [editor Python](http://127.0.0.1:8010/) o el [editor Rust](http://127.0.0.1:8001/).

1. En **Controles**, elegí **Abrir ejemplo de tarjeta**. La pieza [front.svg](docs/planning/tarjeta/front.svg) usa una marca ficticia y seis [reglas de demostración](docs/planning/tarjeta/rules.json). Los [roles confirmados](docs/planning/tarjeta/semantics.json) se guardan aparte.
2. Elegí **Ver propuesta**. El margen derecho es 296 px y el inferior 276 px. La corrección desplaza la marca 264 px a la derecha y 252 hacia abajo y conserva el tamaño de 160 × 64 px.
3. Revisá el antes y el después. **Aprobar y aplicar** vuelve a ejecutar todos los controles. Probá **Deshacer** y **Rehacer**.
4. Probá **Insertar** para agregar una imagen, un logo o un fondo con máscara. En Propiedades podés reemplazar el contenido, ajustar el encuadre y comprobar si quedaron huecos.

Para una instalación web sin API seguí la [guía web](docs/EDITOR.md). La [demo WASM](http://127.0.0.1:8030/) abre directamente la tarjeta cuando está en ejecución. Las versiones con Docker y el servidor estático de la demo se inician por separado.

![Simulación del cambio de posición](docs/images/card-preview.png)

## Medir por contorno

En el [ejemplo de geometría](examples/geometry/art.svg) dos rectángulos girados tienen 10 px de separación. En **Controles** elegí el objeto, **Crear control para la selección**, **Separación mínima**, **Contorno poligonal** y el segundo objeto. También podés [cargar las seis reglas](examples/geometry/rules.json) y consultar los [límites de medición](docs/CONTROLES.md#medir-por-contorno).

## Integración rápida con Python

Desde la raíz, con Python 3.11 o posterior y uv.

```powershell
uv sync --locked --project python --extra server
uv run --project python --locked silu inspect fixtures/advanced.ai
uv run --project python --locked silu audit docs/planning/tarjeta/front.svg --rules docs/planning/tarjeta/rules.json --semantics docs/planning/tarjeta/semantics.json
```

El último comando devuelve código 2 porque la posición inicial falla. El informe JSON se escribe en la salida estándar. La misma interfaz existe en el binario Rust.

```python
from pathlib import Path
import json
from silk_engine import Design, RuleSet

folder = Path("docs/planning/tarjeta")
design = Design.open(folder / "front.svg")
rules = RuleSet.open(folder / "rules.json")
roles = json.loads((folder / "semantics.json").read_bytes())
report = rules.audit(design, semantics=roles)
print(report.decision)
ids = [p["id"] for p in report.proposals]
preview = rules.review(design, ids, revision=design.revision, semantics=roles)
print(preview.after.decision, preview.conflicts)
```

## Rust

```powershell
cargo build --manifest-path rust/Cargo.toml --locked --features server
cargo run --manifest-path rust/Cargo.toml --bin silu -- inspect fixtures/advanced.ai
cargo test --manifest-path rust/Cargo.toml --locked --features server
```

Para incorporar la biblioteca a un programa usá una dependencia de ruta al directorio `rust`. Los ejemplos [Python](examples/sdk/python_demo.py) y [Rust](examples/sdk/rust/src/main.rs) operan sobre archivos en memoria.

## Qué se puede intercambiar

- SVG y JSON editables. Un proyecto puede viajar como carpeta o ZIP estándar con mesas SVG, componentes, recursos, reglas y reportes JSON. No requiere una extensión propia.
- AI, EPS de Illustrator y PDF se abren según el perfil disponible. El lector recupera capas y elementos cuando existen registros compatibles. Las estructuras propietarias tienen [límites documentados](ILLUSTRATOR.md). Revisá siempre las pérdidas y la procedencia.
- PNG, JPG y WebP se importan como imágenes. El [PDF vectorial](docs/IMPRESION.md) conserva trazados compatibles, admite CMYK de origen y permite definir sangrado. La opción predeterminada crea una prueba raster sobre blanco. El modelo editable queda fuera salvo que se pida expresamente. El motor no escribe AI nativo.

Para restringir herramientas por persona o agente, instanciá [Workspace](docs/PERMISOS.md) en el anfitrión de confianza. El servicio está configurado para uso local. Antes de conectar clientes externos, implementá permisos, autenticación y separación de datos en el anfitrión. La confirmación de una propuesta es un dato de la operación y por sí sola no autentica al actor.

## Referencias

[Modelo inicial](MODELO.md) · [Operaciones base](ETAPA-1.md) · [SVG](ETAPA-2-SVG.md) · [SVG avanzado](ETAPA-2.2.md) · [AI nativo](AI-NATIVO.md) · [Illustrator](ILLUSTRATOR.md) · [Flujos históricos](TRACK.md). Los documentos de etapas anteriores describen las versiones que les dieron origen. Para la versión 0.4, usá las guías en `docs/` y el contrato generado.
