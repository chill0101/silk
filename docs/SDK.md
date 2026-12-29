# Silk · SDK nativos y datos portables

[Instalar el motor y Silk Studio desde paquetes](PAQUETES.md) · [Casos de uso](CASOS_DE_USO.md)

[Montar Silk Studio en FastAPI con autoguardado, revisión en Python y control de versiones](STUDIO_FASTAPI.md).

[Ejemplo de integración con FastAPI y arquitectura hexagonal](FASTAPI.md).

[Extraer y versionar reglas desde los SDK](MANUALES.md#interfaces).

Usá la biblioteca en el proceso de la aplicación. Ambos motores trabajan con el [modelo](../specification/model.schema.json). Las operaciones compuestas también están disponibles mediante `execute` en Python y las rutas del [contrato](../specification/openapi.json). El adaptador HTTP es opcional.

Las [campañas por páginas](CAMPAÑAS.md) se pueden ejecutar en ambos SDK y en el navegador con las mismas reglas de posicionamiento, cancelación y progreso.

## Python

Desde la raíz ejecutá `uv sync --project python --locked` y `uv run --project python python examples/sdk/python_demo.py .`. Para instalar en otro proyecto usá `uv add /ruta/al/wheel.whl` con el archivo real. [Ejemplo completo](../examples/sdk/python_demo.py).

```python
from silk_engine import Design, Project, Session
d = Design.open("fixtures/advanced.ai")
print(d.inspection, d.layers, d.components)
s = Session(d)
ops = [{"type": "setText", "target": "text1", "value": "Viernes"}]
preview = d.preview(ops)
changed = s.apply(ops, base_revision=d.revision)
Project(changed).save("editable.zip")
restored = Project.open("editable.zip")
changed.export("viernes.svg")
previous = s.undo()
```

`Design.from_bytes` recibe los bytes y el formato. `render` devuelve un objeto con datos y pérdidas en memoria. `export` escribe a disco. Para exportar un sector usá `artboard` junto con `region=[x,y,ancho,alto]`. Para aislar una capa usá `layer`. Verificá la cobertura de fuentes y los avisos de la salida antes de distribuirla.

## Rust

Desde la raíz ejecutá `cargo run --locked --manifest-path examples/sdk/rust/Cargo.toml -- .`. En otro proyecto agregá `silk-engine = { path = "../Motor-Diseno/rust" }` y `serde_json = "1"` a las dependencias. También podés descomprimir el archivo .crate como tar.gz y apuntar a la carpeta resultante. [Programa completo](../examples/sdk/rust/src/main.rs).

```rust
use silk_engine::{Design, Format, Session};
use serde_json::json;
fn main() -> Result<(), silk_engine::Error> {
    let d = Design::open("fixtures/advanced.ai")?;
    let mut session = Session::new(d);
    let edit = json!({"type":"setText","target":"text1","value":"Viernes"});
    let next = session.apply(&[edit], 0)?;
    let result = next.render(Format::Svg, &json!({}))?;
    assert!(!result.data.is_empty());
    Ok(())
}
```

Una revisión obsoleta invalida el lote entero. Deshacer y rehacer avanzan la revisión. Para múltiples clientes guardá la revisión real en tu almacenamiento y hacé la escritura condicional sobre ella. El historial en memoria pertenece a la sesión.

## Intercambio entre aplicaciones

Un ZIP se abre con un descompresor común. `project.json` identifica las partes y `document.json` conserva el modelo completo. Las mesas SVG y los recursos pueden recuperarse individualmente. Las reglas, los vínculos semánticos y la auditoría pueden acompañar el proyecto. Son convenciones públicas de este repositorio sobre formatos abiertos. Un editor SVG genérico puede perder información extra.

Conservá una copia original antes de editar una mesa por fuera. Al detectar cambios externos el lector reconstruye desde SVG y descarta asociaciones o resultados que ya no puede garantizar. Reasigná roles, auditá y guardá como una revisión nueva. El lector limita la expansión a 96 MiB y 2048 entradas y rechaza rutas inseguras. [Prueba cruzada](../conformance/portable_project.py).

### Migrar y recuperar una pieza

Los dos ejecutables `silu` aceptan un documento JSON compatible o un ZIP `open-design/1`. Usá nombres de destino nuevos. Con la guía y las asociaciones verificadas para esa pieza, ejecutá desde la carpeta de trabajo que contiene los archivos originales.

```sh
silu pack original.json nueva.zip --rules rules.json --semantics semantics.json
silu audit nueva.zip
silu inspect nueva.zip
```

Para actualizar un proyecto archivado, sustituí `original.json` por el ZIP de origen. Al indicar reglas o asociaciones de forma explícita, `pack` descarta la auditoría anterior. `audit` calcula un informe nuevo por la salida estándar. El código de salida 2 indica que la pieza sigue pendiente o bloqueada. Guardá ese informe separado. Si cambió un SVG fuera de la aplicación, volvé a confirmar los roles antes de pasar `--semantics`.

Para recuperar el modelo con otra herramienta, extraé `document.json` del ZIP y compará `silu inspect document.json` con el inventario inicial. Las guías y los roles están en `guidelines/`. Cada mesa en `artboards/` se puede abrir como SVG. Si las comprobaciones difieren, retomá el original. La [prueba de migración](../conformance/migration.py) recorre ambos sentidos, incluye un informe obsoleto y verifica que los bytes de origen queden intactos.

Para migrar un flujo anterior conservá los originales, reemplazá las importaciones locales por `from silk_engine import Design`, abrí el JSON validado, exportá un ZIP nuevo y compará inventario, imágenes y auditoría. La compatibilidad de versiones futuras requiere una migración explícita. Mantené las versiones de SDK y esquema juntas.

El modo PDF de publicación predeterminado contiene una imagen por salida. Para conservar trazados y canales CMYK consultá [perfiles PDF y sangrado](IMPRESION.md). `embedModel=True` adjunta datos editables que pueden incluir otras mesas o capas ocultas. Reservá esa opción para intercambio interno. Para AI revisá `inspection` antes de inferir roles. Una imagen aplanada conserva una sola capa raster.

Consultá [Permisos por proyecto y revisión asistida](PERMISOS.md) para integrar la sesión nativa con la identidad autenticada de cada persona o agente.
