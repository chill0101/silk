# Illustrator en Silhouette Fridays

Esta guía describe el perfil que comparten los motores independientes de Python y Rust. El archivo original sigue siendo el maestro para trabajos que requieren fidelidad de imprenta. Silhouette Fridays importa datos de Illustrator y guarda la edición en el modelo JSON. No se incluye un escritor de archivos AI ni se ejecutan Illustrator, sus plugins o código PostScript.

## Primer uso

1. Iniciá Docker Desktop y ejecutá Iniciar-Silhouette-Fridays.cmd en Windows. En Linux o macOS usá `docker compose up -d --build` desde la raíz. La primera compilación necesita acceso a los registros de paquetes e imágenes. Los puertos se enlazan a 127.0.0.1. Podés configurar DESIGN_PY_PORT si 8010 está ocupado.
2. Abrí [Python](http://127.0.0.1:8010/) o [Rust](http://127.0.0.1:8001/). Para probar sin material externo arrastrá [advanced.ai](fixtures/advanced.ai). Cambiá el título de Frente y comprobá el contenido de Dorso.
3. En Detalles revisá el origen, las pérdidas y la biblioteca de apariencias. Guardar informe descarga la inspección inicial y la lista de avisos. Guardar descarga el documento, incluidas las apariencias ya aplicadas. Los estilos no aplicados del informe se consultan aparte.
4. Guardá una copia JSON antes de abrir otro trabajo. Los dos puertos tienen almacenamientos de navegador independientes. Abrí el mismo JSON en el segundo puerto para continuar allí.

## Compatibilidad comprobable

| Área | Qué se puede editar | Límites |
|---|---|---|
| Contenedor | PostScript AI y bloques privados AIPrivateData, incluidos DEFLATE y Zstandard | La página PDF puede estar vacía. Una entrada cifrada, dañada o con otra codificación puede rechazarse. |
| Apariencias | Catálogo de KnownStyle, parámetros escalares, sombra, desenfoque, resplandor exterior y desvanecimiento de borde | Traducción aproximada a filtros SVG. No reproduce todos los modos de fusión, perfiles ICC, mallas, pinceles, efectos 3D o plugins. |
| Texto | Texto puntual y segmentos de dos diccionarios AI11, cambios de estilo dentro de un segmento, familia, tamaño, peso, cursiva, espaciado y posición vertical | Métricas estimadas. Características OpenType, fuentes variables, escritura vertical y texto sobre trazado pueden diferir. No se distribuyen fuentes de Adobe. |
| Historias | Identificación de marcos enlazados, orden por marco y posición UTF-16, distribución manual y aviso de excedente | La capacidad se estima en caracteres. No hay recomposición tipográfica de párrafos, ajuste por contornos ni recuperación garantizada de texto sin glifos visibles. |
| Símbolos | Definiciones extraídas, instancias nuevas, cambios del maestro y personalización de hijos individuales | No se recuperan automáticamente todos los vínculos de instancias dinámicas originales. No se permiten instancias anidadas dentro de un maestro. |
| Salidas | JSON, SVG, PNG y PDF con proyecto adjunto | SVG exportado puede incluir filtros y atributos fuera del perfil de reimportación. PDF muestra una mesa rasterizada e incluye todo el modelo. Usá JSON para intercambio sin perder vínculos. |

## Apariencias

Seleccioná un objeto y abrí **Efectos**. Agregá hasta ocho efectos, en orden de aplicación. Ajustá el radio y, para sombra o resplandor, el desplazamiento, el color y la opacidad. Si se detectaron estilos con filtros compatibles, podés cargar sus efectos desde el panel. El botón Aplicar efectos reemplaza la pila del objeto.

La inspección devuelve `appearances[].name` y `filters[]` con nombre del filtro, activación, parámetros numéricos reconocidos y, si corresponde, su traducción en `effect`. La asociación automática utiliza el nombre de un registro XW de tipo 1 y el último objeto emitido en el mismo grupo. Es una heurística. Revisá el resultado ante nombres repetidos o arte expandido. Los filtros desconocidos permanecen en el informe cuando se detectan. El catálogo se limita a 512 estilos, 32 filtros por estilo y 80 líneas por filtro.

| Nombre en la biblioteca | Tipo del modelo |
|---|---|
| Adobe Drop Shadow | shadow |
| Adobe Gaussian Blur | blur |
| Adobe Outer Glow | glow |
| Adobe Fuzzy Mask | feather |

Los parámetros blur, Radius o radius se limitan a 0–128. Los desplazamientos horz y vert se limitan a ±4096 y opac a 0–1. Cuando falta un color compatible se usa negro. Se puede corregir en el panel. El radio se interpreta como desviación del desenfoque. Los límites de la región del filtro y el borde de mesa pueden recortar el resultado.

## Texto y marcos enlazados

En Propiedades, **Tipografía avanzada** permite ajustar peso de 100 a 900, cursiva, espaciado en milésimas de em, desplazamiento de línea de base, dirección y ligaduras. La dirección y las ligaduras son indicaciones para el renderizador. El navegador puede disponer de fuentes distintas a las del contenedor. El nombre de la fuente original se conserva y la exportación rasterizada puede recurrir a Liberation Sans.

El lector interpreta AI11TextDocument y AI11UndoFreeTextDocument por separado. El identificador story distingue ambas tablas. frame y offset determinan el orden de lectura. El desplazamiento original cuenta unidades UTF-16. Los cambios de estilo sin coordenadas propias se sitúan proporcionalmente dentro de la caja de glifos. Se infieren peso y cursiva del nombre de la fuente. Los campos numéricos de estilo /5, /8 y /9 se interpretan como interlineado, tracking y desplazamiento de línea de base. El interlineado se conserva como metadato. Esta interpretación puede variar entre versiones de Illustrator.

Para enlazar dos textos independientes elegí **Enlazar texto**, indicá el segundo cuadro y confirmá. Para una historia existente usá **Editar historia**. El motor reparte texto por palabras y saltos de línea respetando la capacidad estimada de cada segmento. El último conserva todo el excedente con overflow activo. Los objetos repetidos por cruzar varias mesas reciben el mismo segmento. Una edición de Contenido cambia solo el objeto elegido. El reflujo de la historia completa es una operación explícita.

## Símbolos

En Recursos, insertá dos instancias de un componente. Elegí una y abrí **Editar símbolo**. Seleccioná el hijo y un estilo del documento. Aplicar a esta instancia crea una excepción de estilo y opacidad. Cambiar estilo del maestro actualiza la definición y aumenta su versión. Las excepciones siguen activas hasta restaurar la apariencia. Los campos de texto se editan por instancia desde Propiedades. Los cambios se validan contra los identificadores del componente y los bloqueos heredados.

## API y agentes

Ambos servicios implementan [OpenAPI](specification/openapi.json) y comparten el [esquema de documento](specification/model.schema.json). Las operaciones nuevas viajan en POST /v1/operations y en la herramienta MCP design_operations. No requieren un servidor MCP separado por operación. Para iniciar los adaptadores por stdio consultá [TRACK.md](TRACK.md).

Ejecutá este ejemplo con Python desde la raíz para aplicar una sombra y modificar el espaciado. Cambiá el puerto a 8001 para usar Rust.

```python
import base64
import json
from pathlib import Path
from urllib.request import Request, urlopen

def post(route, **payload):
    request = Request("http://127.0.0.1:8010/v1/" + route,
                      data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=90) as response:
        return json.load(response)

data = base64.b64encode(Path("fixtures/advanced.ai").read_bytes()).decode()
result = post("import", format="ai", aiSource="native", strict=False, data=data)
doc = result["document"]
print(result["inspection"]["nativeRead"], doc["losses"])
target = post("assets/extract", document=doc)["texts"][0]["id"]
ops = [
    {"type": "setEffects", "target": target,
     "effects": [{"type": "shadow", "radius": 4, "dx": 3,
                  "dy": 5, "color": "#123456", "opacity": 0.6}]},
    {"type": "setTypography", "target": target,
     "typography": {"tracking": 25, "weight": 700, "italic": True}},
]
new = post("operations", document=doc, baseRevision=doc["revision"],
           dryRun=False, operations=ops)["document"]
Path("editado.json").write_text(json.dumps(new, ensure_ascii=False), encoding="utf8")
svg = post("export", document=new, format="svg", strict=False,
           artboard=new["artboards"][0]["id"])
Path("editado.svg").write_text(svg["data"], encoding="utf8")
```

| Operación | target | Datos |
|---|---|---|
| setEffects | Nodo | effects reemplaza la pila. Una lista vacía elimina los filtros. |
| setTypography | Nodo text | typography reemplaza los ajustes opcionales. family y fontSize se conservan. |
| flowText | Identificador de historia | value contiene el nuevo texto. Revisá overflow en el segmento final. |
| setMasterStyle | Hijo con estilo dentro del maestro | style referencia un estilo existente. |
| setOverrides | Nodo instance | overrides es un mapa de ID de hijo a style, opacity o visible. Un objeto vacío restaura el maestro. |

Para crear instancias con excepciones desde el inicio, POST /v1/components/instantiate acepta overrides en cada elemento de instances. Los ejemplos ejecutables están en [appearance.py](conformance/appearance.py) y [linked_ai.py](conformance/linked_ai.py). El segundo genera un AI propio con página PDF vacía, dos marcos y un cambio de estilo dentro de una línea.

Una revisión desactualizada devuelve REVISION. Un elemento bloqueado produce LOCKED. Las referencias inexistentes producen REFERENCE. SHAPE indica datos fuera del esquema. LIMIT indica que se superó un límite. Para una importación que deba rechazar pérdidas detectadas usá strict en true. La ausencia de avisos no certifica fidelidad visual.

## Verificación y operación

```powershell
uv sync --project python --locked
$urls = @("http://127.0.0.1:8010","http://127.0.0.1:8001")
foreach ($test in "native_ai","advanced_ai","ate_ai","linked_ai","appearance","regression","pdf_layers","interop") {
    uv run --project python --locked python "conformance/$test.py" @urls
    if ($LASTEXITCODE) { throw $test }
}
foreach ($url in $urls) {
    uv run --project python --locked python conformance/track.py $url
}
node conformance/studio.cjs
node conformance/appearance.cjs
```

Las pruebas de interfaz requieren Chrome y Playwright para Node. Usá `npm install --no-save --package-lock=false playwright` en un entorno de pruebas. Las pruebas usan perfiles de navegador temporales. Los tests de integración escriben archivos locales en work. El programa no necesita Node para ejecutarse.

Para diagnosticar el arranque usá `docker compose ps` y `docker compose logs --tail 50`. Para actualizar desde el repositorio ejecutá `git pull --ff-only` y `docker compose up -d --build`. Para detener los servicios usá `docker compose stop`. La API es local, sin autenticación. No la expongas a Internet ni proceses archivos desconocidos sin aislamiento. No subas archivos de clientes, fuentes comerciales o credenciales al repositorio.
