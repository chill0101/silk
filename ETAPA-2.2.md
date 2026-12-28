# Etapa 2.2 · SVG avanzado

Python y Rust usan la misma API de importación y exportación. Las importaciones SVG nuevas escriben schemaVersion 0.2.0. Los lectores del modelo siguen aceptando documentos 0.1.0. Las bibliotecas y servidores requieren la carpeta specification junto a python y rust. Ver [arranque local](ETAPA-2-SVG.md).

## Cómo probar una edición por API

Iniciá uno de los servidores desde la raíz. Los dos ofrecen el mismo contrato en GET /openapi.json.

```powershell
uv run --project python --locked uvicorn api:app --app-dir python --host 127.0.0.1 --port 8010
```

```powershell
cargo run --locked --manifest-path rust/Cargo.toml --bin server -- 127.0.0.1:8001
```

En una segunda terminal, ajustá el puerto si elegiste Rust. El ejemplo modifica el segundo punto de color del gradiente light y exporta solo la capa planet.

```powershell
$base = "http://127.0.0.1:8010/v1"
function Invoke-OrbitaEngine($route, $payload) {
    $body = ConvertTo-Json -InputObject $payload -Compress -Depth 100
    Invoke-RestMethod -Uri "$base/$route" -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))
}
$raw = Get-Content fixtures/orbita.svg -Encoding utf8 -Raw
$loaded = Invoke-OrbitaEngine import @{format="svg"; strict=$true; data=$raw}
$loaded.layers
$loaded.document.resources | Select-Object id,type
$change = @{type="setStopColor"; target="light"; index=1; color=@{type="srgb"; channels=@(0.35,0.30,0.95)}}
$edit = Invoke-OrbitaEngine operations @{document=$loaded.document; baseRevision=$loaded.document.revision; dryRun=$false; operations=@($change)}
$result = Invoke-OrbitaEngine export @{document=$edit.document; artboard=$edit.document.artboards[0].id; layer="planet"; format="svg"; strict=$true}
$result.data | Set-Content planeta-editado.svg -Encoding utf8
```

La operación usa índices desde cero. Una modificación del recurso afecta a todos los objetos que lo comparten. Para previsualizar, usá dryRun=true. Para exportar el afiche completo, omití layer. El servicio no guarda documentos. La aplicación conserva la versión nueva y el original.

## Qué representa el modelo

| Función | Representación y alcance |
|---|---|
| Gradientes | resources contiene linearGradient y radialGradient con atributos, coordenadas, transformaciones, unidades, dispersión y stops de color sRGB, posición y opacidad. El estilo apunta al ID mediante type=gradient y ref. |
| Máscaras y recortes | Recursos mask y clipPath con hijos del modelo vectorial. Las referencias mask y clipPath de cada nodo se resuelven por ID. La exportación incluye gradientes usados dentro de las máscaras y conserva la cadena de ancestros de una capa. |
| CSS | Se calcula el estilo de presentación al importar. Se admiten reglas por etiqueta, *, clase, ID, combinaciones simples como rect.acento, listas con coma, herencia del perfil, estilo inline y !important. El SVG exportado contiene atributos resueltos. El texto CSS original y las clases no son editables como hoja de estilos. |
| Arcos | A y a se normalizan a A con radios, rotación, dos indicadores binarios y extremo absoluto. Las circunferencias y elipses se conservan con dos arcos. Se requieren separadores entre los indicadores. |
| Imágenes | PNG y JPEG embebidos como URI data en base64, con dimensiones explícitas. Se comprueban el prefijo, la firma binaria, la codificación y SHA-256. Se comparte un recurso por contenido. No se decodifica ni se certifica la integridad visual del archivo raster. |
| Pintura | Opacidad de relleno y trazo, extremos butt, round o square y uniones miter, round o bevel. |

## Límites del perfil

- Los recursos deben tener IDs compatibles y vivir en defs de la raíz. No hay herencia entre gradientes mediante href. Las máscaras y recortes no admiten referencias recursivas, instancias o efectos anidados. Los recursos incompatibles pueden producir LOSS, SHAPE, NESTING o REFERENCE.
- No se descargan imágenes, CSS ni fuentes externas. Se admiten hasta 2 MiB de SVG dentro de una petición de hasta 48 MiB. Los selectores con relaciones, pseudoclases y reglas de medios quedan fuera. Las reglas de presentación admitidas se enumeran en specification/svg-profile.json. Los filtros, patrones, texto enriquecido y rectángulos redondeados siguen fuera del perfil.
- Una validación devuelve unknown cuando no puede garantizar los límites de un arco, texto o efecto, o los colores de un gradiente o una imagen. Exportar una característica no implica poder medirla automáticamente. El modo estricto rechaza pérdidas detectadas, pero no equivale a una certificación de todo SVG.
- Las vistas PNG son comprobaciones externas con resvg y Pillow. La exportación raster propia queda para la etapa 2.3.

## Pruebas reproducibles

```powershell
cargo build --manifest-path rust/Cargo.toml --locked
cargo test --manifest-path rust/Cargo.toml --locked
uv run --project python --locked python conformance/stage1.py
uv run --project python --locked python conformance/stage2.py
uv run --project python --locked python conformance/stage2.py --advanced --record
uv run --with resvg-py --with pillow python conformance/render_advanced.py
```

El caso de prueba está en fixtures/orbita.svg. Con --record se actualizan los ejemplos de examples. La prueba de renderizado compara el original y la reexportación canal por canal a 900 × 1100, y comprueba que la edición cambia la imagen. La comparación se realiza en el mismo equipo y depende de las fuentes instaladas.
