# Motor de Diseño · Etapa 1

El motor se puede usar dentro de una aplicación o como servicio HTTP local sin estado. Los dos motores comparten el contrato 0.1.0 y funcionan por separado. Desde la raíz del proyecto, elegí uno de los siguientes comandos.

**Python con uv**

```powershell
uv sync --project python --locked
uv run --project python --locked uvicorn api:app --app-dir python --host 127.0.0.1 --port 8010
```

**Rust con Cargo**

```powershell
cargo run --locked --manifest-path rust/Cargo.toml --bin server -- 127.0.0.1:8001
```

Ambos sirven GET /openapi.json. Para probar cualquiera, abrí otra terminal en la raíz. Usá el puerto 8001 si elegiste Rust.

```powershell
$base = "http://127.0.0.1:8010/v1"
function Invoke-DesignRequest($route, $payload) {
    $body = ConvertTo-Json -InputObject $payload -Depth 100 -Compress
    Invoke-RestMethod -Method Post -Uri "$base/$route" -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))
}
$create = Get-Content fixtures/stage1/create.json -Raw -Encoding utf8 | ConvertFrom-Json
$create.document = Invoke-DesignRequest documents $create.document
$piece = Invoke-DesignRequest operations $create
$rule = @{id='safe'; type='margin'; target='logo'; minimum=48}
(Invoke-DesignRequest validate @{document=$piece.document; rules=@($rule)}).findings
$move = @{type='setTransform'; target='logo'; transform=@(1,0,0,1,48,64)}
$fixed = Invoke-DesignRequest operations @{document=$piece.document; baseRevision=$piece.document.revision; dryRun=$false; operations=@($move)}
(Invoke-DesignRequest validate @{document=$fixed.document; rules=@($rule)}).findings
$svg = Invoke-DesignRequest export @{document=$fixed.document; artboard='square'; format='svg'; strict=$true}
$svg.data | Set-Content resultado.svg -Encoding utf8
```

La secuencia parte de una mesa vacía con un estilo y una definición de componente. Inserta la capa, instancia el logo y cambia el título. La regla pasa de fail con 24 px a pass con 48 px. La revisión termina en 2. Los archivos en fixtures/stage1 contienen los resultados de referencia.

## Integración local

En Python, agregá el directorio python al entorno de importación de tu aplicación. Desde ese directorio podés usar el siguiente ejemplo.

```python
import json
from pathlib import Path
from engine import execute, Fault

doc = json.loads(Path("../examples/costa.json").read_text(encoding="utf8"))
result = execute("export", {"document": doc, "artboard": "poster", "format": "svg", "strict": True})
print(result["mediaType"])
```

En Rust, incorporá el crate design-contract por ruta conservando la carpeta specification junto a rust. La biblioteca expone design_contract::execute y design_contract::api::router(). El ejecutable server usa ese mismo router. Hay ejemplos en rust/tests/stage1.rs.

```rust
let checked = design_contract::execute("documents", &document)?;
let output = design_contract::execute("export", &serde_json::json!({
    "document": checked, "artboard": "poster", "format": "svg", "strict": true
}))?;
```

Python entrega diccionarios o lanza Fault. Rust devuelve Result<Value, Value>. El JSON Schema y la validación semántica gobiernan el intercambio. La API no guarda archivos ni revisiones. Guardá el documento JSON como original editable y resolvé la concurrencia en la aplicación.

## Alcance verificado

- Los cinco tipos de operaciones se ejecutan sobre una copia. Un error invalida el lote. dryRun devuelve una propuesta y conserva la revisión.
- Los márgenes consideran transformaciones de ancestros, instancias, extremos de curvas cúbicas y trazos con uniones y extremos redondos. Se usan límites geométricos antes del recorte. Los trazados degenerados y las áreas que se cancelan por la regla de relleno pueden dar resultados conservadores.
- La paleta distingue sRGB, CMYK y tintas directas. SVG conserva texto simple, capas como grupos, componentes con defs/use y colores sRGB. Las fuentes se resuelven en el visor. No hay incrustación ni medición tipográfica. Un margen que requiera medir texto devuelve unknown.
- Imágenes, regiones opacas y pinturas no sRGB se omiten con diagnóstico en SVG. El modo estricto rechaza esas pérdidas y, por precaución, cualquier pérdida ya registrada en el documento. La exportación JSON conserva el documento completo.
- Las solicitudes HTTP tienen un máximo de 48 MiB. Hasta 100 operaciones por lote y 32 niveles de nodos. Las reglas tienen un presupuesto de recorrido y comparación. Los servicios están pensados para integración local. Antes de exponerlos públicamente hacen falta autenticación, aislamiento y límites de tiempo y memoria por trabajo.
- La etapa 1 recibe documentos del modelo. La [etapa 2](ETAPA-2-SVG.md) incorpora lectura SVG. La lectura AI y PDF, el renderizado PNG propio y el aprendizaje de guidelines quedan pendientes. La vista previa PNG del ejemplo se generó externamente con resvg.

## Verificación reproducible

```powershell
uv run --project python --locked python python/contract.py
cargo run --locked --manifest-path rust/Cargo.toml
cargo build --locked --manifest-path rust/Cargo.toml
cargo test --locked --manifest-path rust/Cargo.toml
uv run --project python --locked python conformance/stage1.py
uv run --project python --locked ruff check python
uv run --project python --locked ty check python
```

La suite abre ambos servidores en puertos temporales de loopback, compara las respuestas con la biblioteca Python y los cierra al terminar. Para regenerar el afiche ejecutá `uv run --project python --locked python python/demo.py`. El script genera JSON y SVG en examples.
