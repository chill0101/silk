# Campañas y búsqueda de posiciones

Cada fila de `campaign/run` se combina con cada plantilla, en el orden recibido. Las plantillas definen las reglas, el documento, los roles opcionales y el contexto de marca, formato, fecha o resolución. Una fila modifica solo campos de texto autorizados por `slots`. `campaign/csv` admite una primera columna `id` y el ID de cada texto como encabezado de las demás columnas. También se pueden enviar filas JSON.

## Probar con el editor

Abrí el ejemplo de tarjeta, elegí el grupo de la marca y entrá a **Controles → Explorar posiciones**. Con un margen de 24 px, probá las cuatro esquinas. La posición 4 cumple las seis reglas de la tarjeta ficticia. Las miniaturas permiten revisar hasta cuatro alternativas. Al aplicar, el editor vuelve a auditar y registra una entrada en el historial. Deshacer recupera el diseño previo. El anfitrión recibe `silu-layout` al comparar y `silu-approval` al aplicar. La vista exige los permisos de edición y aprobación para aplicar.

![Cuatro posiciones del grupo de marca en una tarjeta de prueba](images/positions.png)

## Ejemplo reproducible en Python

Este ejemplo usa [un sello dentro de un grupo escalado](../examples/layout/art.svg) y [dos objetos móviles](../examples/layout/template.json). Desde la raíz del proyecto, con el SDK instalado, ejecutá lo siguiente.

```python
from pathlib import Path
import json
from silk_engine import Design, campaign_pages

folder = Path("examples/layout")
template = json.loads((folder / "template.json").read_bytes())
template["document"] = Design.open(folder / "art.svg").document
job = {
    "job": "launch-2026",
    "templates": [template],
    "rows": [{"id": "first", "values": []}],
    "format": "svg",
    "seed": 0,
    "limit": 1,
}
# Para probar el anfitrión SQLite más abajo, guardá job en un archivo nuevo.
# with open("campana.json", "x", encoding="utf8") as f:
#     json.dump(job, f)
for page in campaign_pages(job):
    print(page["completed"], page["total"])
    for item in page["results"]:
        if "error" in item:
            print(item["id"], item["error"])
            continue
        print(item["layout"]["status"], item["audit"]["decision"])
        if "export" in item:
            print(item["export"]["mediaType"])
```

Hay ocho combinaciones. La elegida sitúa la esquina superior izquierda del sello en (250, 10) y la de la segunda figura en (275, 135). El ancho del sello sigue siendo 60 px. La traslación local queda en (115, −2,5) porque el grupo padre ya tiene un desplazamiento y un factor de escala 2. Si el margen derecho exigido cambia a 11 px, las ocho combinaciones fallan. El resultado conserva el documento editable y la evidencia de la infracción. No hay campo `export`.

## Control de la búsqueda

El autor de la plantilla habilita `layout.movable` para uno a cuatro objetos de una sola mesa. Cada entrada declara un `target` y una sola fuente de posiciones.

- `grid` distribuye la caja visible entre ambos márgenes. `columns` y `rows` aceptan de 1 a 8. Un solo punto centra ese eje. `inset` es el margen mínimo en unidades del documento.
- `positions` contiene hasta 64 pares [x, y] para la esquina superior izquierda de la caja en la mesa. Un agente puede sugerir estos pares. El anfitrión debe comprobar que el agente solo aporte coordenadas para los objetos autorizados. Conservá en el servidor la plantilla, las reglas y la identidad de cada actor.

La búsqueda traslada objetos, conserva sus matrices lineales y calcula el desplazamiento en las coordenadas del padre. Los objetos ocultos, bloqueados, de geometría incierta o con transformación superior singular se rechazan. Tampoco se pueden desplazar juntos un grupo y su descendiente. Un margen que no deja sitio produce `/layout/noSpace`. Una posición explícita que sale de la mesa produce `/layout/outside`. La fila siguiente se procesa de todos modos.

La semilla determina el inicio y el paso de un recorrido sin repetición de índices. `attempts` admite de 1 a 64 intentos y por defecto vale 32. Cada intento parte de la misma revisión tras sustituir textos. Se vuelve a ejecutar la guía completa. Se priorizan las aprobaciones, luego el menor número de infracciones o dudas de severidad error y después el menor número total de problemas. En empates, `nearest` minimiza la suma de desplazamientos absolutos por eje, redondeada a milésimas de unidad. `order` prefiere el índice más bajo de la combinación. El primer objeto varía más rápido. El orden de exploración resuelve el último empate.

| Estado | Interpretación |
|---|---|
| `solved` | Alguna variante evaluada fue aprobada |
| `exhausted` | Se probaron todas las combinaciones declaradas sin obtener aprobación |
| `limited` | Se agotó el presupuesto de intentos y quedan combinaciones sin revisar |

`selected` y hasta tres `alternatives` incluyen índice, decisión, cantidad de problemas, desplazamiento, operaciones y los primeros 16 IDs de conflicto. `audit` contiene el informe completo de la elegida. Las operaciones se refieren al documento tras sustituir los textos de esa fila. La búsqueda cubre el conjunto declarado y las reglas aplicables. Para proteger una zona, evitar solapamientos o exigir visibilidad, incluí esos controles en la guía.

## Cancelación y reanudación

Una página devuelve `fingerprint`, `completed`, `total`, `results` y `next`. El límite por solicitud es de 100 filas, ocho plantillas, 100 resultados, 256 intentos presupuestados y 24 MiB de resultados serializados. Se puede recibir menos de `limit`. Usá siempre `next` hasta recibir `null`. Si un único resultado no entra, el motor devuelve `LIMIT`. Reducí la resolución o pedí solo el modelo.

Guardá cada página y su punto de reanudación en la misma transacción del anfitrión. Para reintentar sin duplicar piezas, usá como clave única la cuenta, el proyecto, `fingerprint` y el `id` de resultado. La huella incluye `job` si se envió, contenidos, formatos, reglas y semilla. Excluye `offset`, `limit` y `resume`. El servicio es sin estado. El anfitrión conserva las páginas y controla el acceso. La huella no reemplaza la autorización ni fija la versión del motor o las fuentes.

- Para reanudar, enviá la misma entrada con `offset` igual al último `next` y `resume` igual a `fingerprint`. Cambiar la entrada produce `REVISION`. Se puede cambiar el tamaño de página.
- En Python, `campaign_pages(job, cancelled=evento.is_set)` consulta la señal antes de solicitar otra página. También podés salir del bucle.
- En Rust, `CampaignPages::new(job)` devuelve un iterador. Usá `cancel()` entre páginas o dejá de consumirlo.
- En web, `campaignPages` acepta `AbortSignal`. Un servidor remoto puede terminar la página ya iniciada aunque el cliente descarte la respuesta. Las llamadas siguientes se detienen.

```rust
use silk_engine::CampaignPages;
use serde_json::Value;

fn procesar(job: Value) -> Result<(), silk_engine::Error> {
    for page in CampaignPages::new(job) {
        let page = page?;
        println!("{} / {}", page["completed"], page["total"]);
    }
    Ok(())
}
```

```ts
import { Silk, type Campaign } from 'silk-engine'

async function procesar(job: Campaign, signal: AbortSignal) {
  const sdk = new Silk()
  try {
    for await (const page of sdk.campaignPages(job, {signal})) {
      console.log(page.completed, page.total, page.results)
    }
  } finally {
    sdk.dispose()
  }
}
```

## Guardar una campaña en SQLite

El [anfitrión de ejemplo](../tools/run_campaign.py) usa únicamente la biblioteca estándar de Python y el ejecutable `silu` elegido. Prepará `campana.json` con el ejemplo anterior, agregá filas con IDs distintos y mantené `limit` en 1 para observar la reanudación. Usá una base privada y exclusiva para el proyecto y la campaña.

```sh
python tools/run_campaign.py campana.json resultados.sqlite --pages 1
python tools/run_campaign.py campana.json resultados.sqlite
```

Usá `--engine` con la ruta del ejecutable para elegir entre Python y Rust. El anfitrión guarda las piezas editables, las auditorías y, cuando corresponde, las exportaciones en `pieces.payload`. La tabla `checkpoint` avanza en la misma transacción. Se puede detener con Ctrl+C y volver a ejecutar el comando. Si otro proceso avanzó la misma base, el segundo escritor se detiene. El código de salida 2 indica que hay piezas pendientes, bloqueadas o con errores entre las procesadas. Verificá `completed = total` antes de declarar el lote completo. Las bases contienen diseños y datos de trabajo en claro. Mantenelas fuera del repositorio y de las descargas públicas.

La [prueba con SQLite](../conformance/campaign_storage.py) cancela tras una página, cambia de motor entre páginas, reintenta sin duplicados y rechaza otra semilla. Una segunda campaña prueba que los tres casos imposibles quedan sin exportación.

Las pruebas de [búsqueda](../conformance/layout.py), [cancelación en Rust](../rust/tests/campaign.rs), [paridad web](../web/scripts/parity.mjs) y [lotes de dos formatos](../conformance/workflows.py) usan los mismos motores que los SDK y los adaptadores REST y MCP.
