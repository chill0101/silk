# Del manual de marca a una regla verificable

## Probar con una tarjeta

1. En el editor seleccioná el grupo del logo. Abrí **Controles → Crear guía desde un manual** y elegí el elemento o su rol confirmado.
2. Con **Cargar manual** abrí [brand.txt](../examples/manual/brand.txt) o pegá sus cinco líneas. Elegí **Preparar borrador**. Se reconocen cuatro condiciones. La frase sobre el tono de la campaña queda pendiente de revisión humana.
3. Marcá las condiciones aplicables, corregí los límites y asigná una versión. **Simular en el diseño** permite comparar el resultado con la guía vigente sin cambiarla.
4. **Aprobar y reemplazar guía** sustituye las reglas de la pieza. Guardá la versión anterior si vas a necesitarla fuera del historial. Para combinar guías usá el procedimiento de resolución de abajo.
5. Revisá **Ver manual vigente** y descargá las reglas y el manual de texto. El anfitrión puede escuchar `silu-guideline`. La [prueba de navegador](../web/scripts/manual-test.mjs) ajusta un margen antes de aprobarlo.

![Selección de cuatro controles, con la quinta línea pendiente](images/manual.png)

## Qué significa «abajo a la derecha»

Para «El logo debe estar abajo a la derecha» el borrador propone que el objeto entero quede dentro del cuadrante inferior derecho de la mesa. Los márgenes superior e izquierdo deben ser de al menos 50 % y los otros dos de al menos cero. Esa interpretación requiere confirmación. Si el manual pide una separación concreta, escribí por ejemplo «Margen derecho entre 24 y 40 px» y «Margen inferior entre 16 y 32 px» en dos líneas. Las medidas del ejemplo son ficticias.

Para exigir el logo correcto agregá controles de presencia, cantidad, visibilidad e identidad contra el componente aprobado (`officialInstance`). Un nombre de capa o la posición por sí solos son insuficientes. Si el archivo está aplanado, conservá la incertidumbre en el inventario. Consultá [controles y evidencia](CONTROLES.md).

## Interfaces

Guardá este ejemplo como `request.json`.

```json
{
  "id": "tarjeta",
  "selector": {"id": "group42"},
  "excerpts": [
    {"source": "Guía de ejemplo", "page": 2, "kind": "manual",
     "text": "El logo debe estar abajo a la derecha"}
  ]
}
```

```python
import json
from pathlib import Path
from silk_engine import execute

request = json.loads(Path("request.json").read_text(encoding="utf8"))
result = execute("guidelines/evidence", request)
print(result["drafts"], result["pending"])
```

```rust
let request: serde_json::Value = serde_json::from_slice(&std::fs::read("request.json").unwrap()).unwrap();
let result = silk_engine::execute("guidelines/evidence", &request).unwrap();
println!("{}", result["drafts"]);
```

En el SDK web pasá el mismo objeto a `await new Silk().request("guidelines/evidence", request)`. También podés usar `POST /v1/guidelines/evidence`, la herramienta MCP `design_guidelines_evidence` o `silu call guidelines/evidence -` con JSON por entrada estándar. El [contrato](../specification/openapi.json) detalla los campos.

### Fuentes y trazabilidad

- Podés combinar `excerpts`, `file` y `samples`. El archivo lleva `source`, `format` y `data` en base64, hasta 24 MiB decodificados. Se admiten TXT, MD, PDF, SVG, AI y EPS dentro de los perfiles del lector. Para material escaneado el anfitrión puede aportar OCR mediante `silu.excerpts(path, ocr=fn)` en Python o `silk_engine::excerpts(&bytes, name, format, Some(&callback))` en Rust. El navegador necesita el texto extraído si el PDF solo contiene imágenes.
- Conservá los fragmentos con tipo de fuente, página y región. Cada borrador señala `excerpt` desde cero y `line` desde uno dentro del fragmento. Guardá el original y los índices junto con la cita corta para desambiguar páginas divididas en varios fragmentos.
- La [gramática local](../specification/manual.json) reconoce frases acotadas en español e inglés sobre dimensiones, márgenes, grilla, sangrado, resolución, tipografía, cantidad, paletas hexadecimales, texto literal y visibilidad. Usá una condición por línea y la misma unidad en ambos extremos. El motor admite punto o coma decimal. Revisá el texto sin convertir en `pending`, incluidos ejemplos y líneas por encima de la capacidad. Hay límites de 64 fragmentos de 32 768 caracteres, 4096 líneas no vacías y 128 propuestas de hasta 512 caracteres de entrada cada una.
- Los textos de OCR y agentes se tratan como evidencia. Una línea sin interpretar nunca equivale a un control aprobado.

### Aprender de diseños previos

En `samples` enviá de una a ocho piezas distintas con `source`, `kind` (`approved` o `rejected`), `document` y opcionalmente `semantics`. Elegí un selector que encuentre un único objeto visible. Confirmá los vínculos por rol, componente o variante. El editor compara el ID seleccionado.

Consultá `observations.groups` para ver los índices de aprobados y rechazados que coinciden con cada valor y `missing` para ver las piezas sin medición. Solo se sugiere una coincidencia compartida por todas las piezas aprobadas con un mínimo de dos. Revisá si el mismo valor también aparece en rechazos. Se comparan dimensiones, márgenes, grilla, colores RGB, fuentes y componentes cuando hay evidencia suficiente. Una coincidencia puede ser accidental.

### Publicar y comprobar

`guidelines/evidence` devuelve `approved: false`. Después de la revisión, enviá los controles elegidos a `guidelines/resolve` con `id`, `date` ISO y `guides`. Cada guía incluye `id`, `source`, `approved`, `precedence`, `version` y `controls`. Restringí la aprobación en el [anfitrión](PERMISOS.md). Guardá `publication`, `sources` y `manual` con la versión aceptada.

El motor detecta intervalos incompatibles para medidas y márgenes comparables en el mismo ámbito. Las condiciones, excepciones, dependencias o unidades distintas requieren revisión adicional. Para reemplazar una regla o token se exige mayor prioridad y `overrides`. Si `rules` es nulo, resolvé los conflictos antes de auditar.

La [prueba cruzada](../conformance/manual.py) incluye un PDF de dos páginas, una guía sin aprobar, conflictos y una pieza reservada fuera de las muestras. La [prueba HTTP](../conformance/http_review.py) verifica la interpretación del cuadrante y la versión publicada en las dos APIs.
