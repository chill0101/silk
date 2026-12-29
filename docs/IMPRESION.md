# PDF de publicación y PDF vectorial

En el editor, abrí **Exportar** y elegí el perfil adecuado. La misma opción funciona en el SDK Python, Rust, WebAssembly y en `POST /v1/export`. La mesa es obligatoria en la API. En el SDK se toma la primera si se omite.

| Elección | Parámetro `pdfMode` | Uso |
|---|---|---|
| PDF · publicación | `raster` o ausente | Prueba visual sobre blanco. Puede incluir textos e imágenes que el renderizador pueda dibujar. Permite ajustar el ancho en píxeles |
| PDF · vectorial | `vector` | Conserva las formas, los trazados y las curvas cúbicas en RGB o CMYK de dispositivo |
| PDF · solo CMYK | `vector-cmyk` | Requiere que todas las pinturas visibles sean CMYK de origen. Rechaza los colores RGB |

## Ejemplo de etiqueta

[Etiqueta editable](../examples/print/label.json) con mesa de 96 × 56 mm y tres colores definidos en CMYK. El siguiente ejemplo usa 3 mm de sangrado por lado. El tamaño final de corte es de 90 × 50 mm.

```python
from silk_engine import Design
label = Design.open("examples/print/label.json")
proof = label.render("pdf", pdfMode="vector-cmyk", pdfBleed=3, strict=True)
assert proof.data.startswith(b"%PDF-1.7") and not proof.losses
```

```rust
use serde_json::json;
use silk_engine::{Design, Format};
fn main() -> Result<(), silk_engine::Error> {
    let label = Design::open("examples/print/label.json")?;
    let pdf = label.render(Format::Pdf, &json!({
        "pdfMode":"vector-cmyk", "pdfBleed":3, "strict":true
    }))?;
    assert!(pdf.data.starts_with(b"%PDF-1.7") && pdf.losses.is_empty());
    Ok(())
}
```

En TypeScript, `await sdk.render(doc, "pdf", {pdfMode:"vector-cmyk", pdfBleed:3, strict:true})` devuelve los bytes. Para el editor importá el JSON de la etiqueta. La vista SVG convierte CMYK de forma aproximada para la pantalla. La exportación vectorial trabaja sobre los valores originales del documento.

## Reglas de impresión

- `pdfBleed` se mide en la unidad de la mesa, con un valor predeterminado de cero. `MediaBox` y `BleedBox` representan la mesa completa. `TrimBox` se obtiene descontando ese margen de los cuatro lados. Prepará el diseño de modo que el fondo llegue físicamente al borde. Cambiar las cajas del PDF no extiende la ilustración.
- El PDF usa puntos. La conversión toma 72 puntos por pulgada, 96 px por pulgada y 25,4 mm por pulgada. Cada dimensión de la mesa tiene un máximo de 14 400 puntos. El margen debe dejar un tamaño de corte positivo.
- El perfil vectorial escribe transformaciones, grupos, instancias compatibles, rectángulos de esquinas rectas y comandos M, L, C y Z. Conserva relleno par-impar, colores sólidos de proceso, grosor de trazo, uniones y extremos compatibles. Se puede aislar una capa por ID.
- Los nodos invisibles y de opacidad cero se omiten. Los objetos tapados por otros y los trazados que exceden la página pueden quedar presentes en el flujo de dibujo. Para una publicación de información sensible usá la salida raster sin adjuntar el modelo y verificá el resultado.
- Un perfil vectorial rechaza `region`, `width`, `background` y `embedModel: true`. Devuelve `LOSS` con el identificador y la propiedad si encuentra texto vivo, imágenes, objetos opacos sin interpretar, gradientes, tintas planas, arcos, esquinas redondeadas, máscaras, recortes, efectos o transparencias parciales. No cambia de perfil de manera automática. Con `strict: true` también se rechazan pérdidas ya registradas al importar.
- El lector recupera canales CMYK de los operadores PDF de dispositivo `k` y `K`. En Rust el lector PDF subyacente representa ciertos números reales en precisión simple. Se conserva su expresión decimal corta al pasar al modelo. El proceso de ida y vuelta reconstruye geometría editable en puntos. Los IDs, grupos originales y las cajas de imprenta deben conservarse por separado si se requiere reconstruir todo el proyecto.

## Qué falta para certificar un archivo

El modo CMYK comprueba los canales de origen. No valida intención de salida, perfiles ICC, tintas directas, sobreimpresión, límites de cobertura total, atrapado, fuentes incrustadas ni conformidad PDF/X. Confirmá esos requisitos con imprenta. `Workspace.publish` mantiene la salida raster como vía de publicación controlada. Reservá los vectores para flujos autorizados.

[Prueba de estructura e importación cruzada](../conformance/vector_pdf.py). Se puede añadir una comparación visual con PDFium mediante `uv run --project python --locked --extra server --with pypdfium2 python conformance/vector_pdf.py --render`. PDFium solo participa en esa verificación.
