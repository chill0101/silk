# Etapa 2 · Lectura de SVG y separación de capas

Los dos motores convierten texto SVG a documentos editables del modelo 0.1.0. El procesamiento gráfico es propio. Python usa ElementTree y Rust usa roxmltree para interpretar XML. Ninguno ejecuta el otro. El perfil común está en specification/svg-profile.json. Los servicios son locales, sin estado y conservan el contrato de la etapa 1.

## Probar la API

Desde la raíz, iniciar uno de los servidores en una terminal.

```powershell
uv run --project python --locked uvicorn api:app --app-dir python --host 127.0.0.1 --port 8010
```

```powershell
cargo run --locked --manifest-path rust/Cargo.toml --bin server -- 127.0.0.1:8001
```

Desde otra terminal, usar el puerto elegido. El ejemplo lee el afiche, lista sus capas y crea un SVG independiente por capa.

```powershell
$base = "http://127.0.0.1:8010/v1"
function Invoke-GraphicEngine($route, $payload) {
    $body = ConvertTo-Json -InputObject $payload -Compress -Depth 100
    Invoke-RestMethod -Uri "$base/$route" -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))
}
$raw = Get-Content examples/costa.svg -Encoding utf8 -Raw
$import = Invoke-GraphicEngine import @{format="svg"; strict=$true; data=$raw}
$import.layers
$import.document.losses
foreach ($layer in $import.layers) {
    $payload = @{document=$import.document; artboard=$import.document.artboards[0].id; layer=$layer; format="svg"; strict=$true}
    $result = Invoke-GraphicEngine export $payload
    $result.data | Set-Content "export-$layer.svg" -Encoding utf8
}
```

### Bibliotecas locales

Desde python/ en un entorno administrado por uv, se puede llamar directamente al motor.

```python
from engine import execute
from pathlib import Path

src = Path("../examples/costa.svg").read_text(encoding="utf8")
loaded = execute("import", {"format":"svg", "data":src, "strict":True})
doc = loaded["document"]
changed = execute("operations", {
    "document":doc, "baseRevision":doc["revision"], "dryRun":False,
    "operations":[{"type":"setText", "target":"headline", "value":"MAREA"}]
})
svg = execute("export", {
    "document":changed["document"], "artboard":doc["artboards"][0]["id"],
    "format":"svg", "strict":True
})["data"]
```

En Rust, el crate design-contract expone la misma operación. El código de rust/tests/stage2.rs tiene ejemplos ejecutables.

```rust
let loaded = design_contract::execute("import", &serde_json::json!({
    "format":"svg", "strict":true, "data":src
}))?;
let doc = &loaded["document"];
let output = design_contract::execute("export", &serde_json::json!({
    "document":doc, "artboard":doc["artboards"][0]["id"],
    "layer":"art", "format":"svg", "strict":true
}))?;
```

## Contrato

POST /v1/import recibe format, data y strict. data contiene el XML en texto plano. La respuesta incluye document y layers, una lista ordenada de IDs de capas explícitas. El nombre de cada capa vive en su nodo. Un grupo común sigue siendo un grupo. Se reconocen data-kind="layer" y groupmode="layer" de Inkscape. Si no hay capas identificadas, layers queda vacío. El lector conserva los IDs compatibles, genera el resto sin colisiones y registra el origen mediante un localizador y el SHA-256 del texto UTF-8 recibido. La aplicación debe guardar el original por separado.

POST /v1/export admite layer opcional para SVG. Mantiene el encuadre de la mesa, los grupos ancestros, las transformaciones, opacidades y definiciones utilizadas por el subárbol. Una capa invisible permanece invisible. Las capas padre incluyen a sus subcapas. Para recomponer el arte hay que evitar superponer dos veces la misma subcapa. Los objetos externos a las capas solo aparecen en la exportación completa. JSON siempre representa el documento entero.

| Característica | Alcance actual |
|---|---|
| Mesa | Raíz svg, width y height en px, mm o pt con unidad común, viewBox, xMidYMid meet o none. Sin dimensiones se usa viewBox o 300 × 150. |
| Formas | Rectángulo simple, línea, polilínea y polígono. Los círculos y elipses se aproximan con cuatro cúbicas en modo tolerante. |
| Trazados | M, L, H, V, C, S, Q, T y Z, absolutos y relativos. Las cuadráticas pasan a cúbicas. |
| Matrices | matrix, translate, scale, rotate con pivote opcional, skewX y skewY. |
| Estilos | Relleno, trazo, ancho, regla de relleno, opacidad, visibilidad, estilos inline y atributos heredables del perfil. Hexadecimal corto y largo, rgb y nombres listados en el perfil. |
| Texto | Texto simple editable, posición, familia y tamaño. Las fuentes dependen del visor. |
| Componentes | Definiciones directas de defs en la raíz y referencias use locales mediante href o xlink:href. Las instancias anidadas se rechazan. |

### Pérdidas y límites

- strict=true rechaza la primera pérdida detectada con LOSS. strict=false permite revisar document.losses. Una aproximación lleva el estado approximated y una omisión lleva discarded. El detalle identifica el elemento cuando es posible. El modo estricto no certifica fidelidad para todo el estándar SVG.
- Quedan fuera los arcos A, CSS de hojas de estilo, gradientes, máscaras, recortes, filtros, texto enriquecido e imágenes. En modo tolerante una pintura incompatible o un arco puede descartar el objeto completo. Los extremos y uniones de trazo se aproximan a redondos. El tamaño porcentual de la mesa y otros valores no interpretables pueden impedir la importación en ambos modos.
- No se descargan recursos. Se rechazan DTD, declaraciones de entidades, script, manejadores de eventos y foreignObject. SVG de hasta 2 MiB y cuerpo HTTP de hasta 48 MiB. Máximo de 10 000 elementos XML, 32 niveles bajo la raíz y 1024 bytes por propiedad heredable. Un documento expandido puede superar el límite de un pedido HTTP posterior. Para ese caso, usar la biblioteca local.
- La prueba con el afiche compara ambos SVG y recompone las capas con un renderizador independiente. Las opacidades de grupos compartidos o las tipografías de otro entorno pueden cambiar el resultado. Aún quedan pendientes la lectura PDF/AI y el renderizado PNG propio.

## Pruebas

```powershell
cargo build --locked --manifest-path rust/Cargo.toml
cargo test --locked --manifest-path rust/Cargo.toml
uv run --project python --locked python conformance/stage1.py
uv run --project python --locked python conformance/stage2.py
```

La última suite usa dos servidores temporales y la biblioteca Python. Con --record regenera los SVG de capas y la variante MAREA. Para comprobar la composición visual de los ejemplos, usar `uv run --with resvg-py --with pillow python conformance/render_svg.py`. Estas dependencias opcionales solo se usan en la comprobación visual.
