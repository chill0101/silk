# Lectura nativa de Illustrator

Consultá la [guía de efectos, tipografía avanzada, historias enlazadas y símbolos dinámicos](ILLUSTRATOR.md) para el alcance de las funciones recientes y sus pruebas.

El lector funciona en las dos implementaciones del motor. El endpoint REST es POST /v1/import y la herramienta MCP es design_import. El código de lectura está en python/illustrator.py y rust/src/illustrator.rs. Cada implementación lee el archivo localmente sin iniciar Illustrator ni ejecutar PostScript.

## Ilustraciones con varias mesas

La ruta POST /v1/import admite format igual a ai, aiSource igual a native y strict en false. Enviá el archivo en base64 como data. El lector conserva las pérdidas en document.losses. Con strict en true las pérdidas detectadas interrumpen la importación.

- **Texto.** Los operadores de texto puntual Tp, Tf, Tx y Tj producen nodos text editables. Usá setText con el ID del nodo. La posición de fragmentos sucesivos es aproximada. La familia tipográfica depende de las fuentes instaladas. inspection.ai11TextDictionary indica la presencia del diccionario de texto moderno. Los módulos python/ate.py y rust/src/illustrator/ate.rs leen los diccionarios AI11TextDocument y AI11UndoFreeTextDocument en ASCII85. Separan las referencias por FreeUndo, StoryIndex y FrameIndex. Generan segmentos editables con familia, tamaño, posición y color cuando existen métricas compatibles. inspection.ateFrames cuenta los marcos resueltos. ATE-layout indica que la posición y la tipografía son aproximadas. ATE-story y ATE-dictionary indican referencias o datos sin recuperar. Las cajas enlazadas, el reflujo, los estilos enriquecidos y el texto sobre trazado no se reconstruyen por completo. Las fuentes ausentes usan sustitución en pantalla y al rasterizar. La presencia del diccionario por sí sola no prueba que haya texto visible.
- **Símbolos.** Los bloques BeginSymbol y EndSymbol producen definiciones en document.components. inspection.symbols vincula nombres con IDs. Creá instancias con components/instantiate. Los campos de texto desbloqueados se pueden personalizar. El lector no recupera todos los vínculos de instancias originales ni símbolos dinámicos anidados.
- **Mesas.** Los registros PositionPoint1 y PositionPoint2 definen cada mesa y su origen local. Los objetos que cruzan límites se copian con IDs distintos. Los límites se estiman con puntos de control y métricas tipográficas aproximadas. Se conserva el contenido exterior en la primera mesa con un aviso. Si faltan las coordenadas se usa BoundingBox. Los IDs de capa corresponden al árbol de cada mesa.
- **Imágenes.** Los bloques XI con datos hexadecimales sin comprimir de 8 bits en gris, RGB o CMYK se convierten en PNG y se guardan con huella SHA-256. Se aceptan hasta 500 000 píxeles por imagen, con un máximo de 4096 por lado. CMYK usa conversión aproximada sin perfil ICC. Quedan fuera los vínculos externos, las máscaras de imagen y los formatos de compresión interna no reconocidos.
- **Estilos.** Se importan opacidad, grosor, extremos y uniones de trazo, rellenos y paradas de degradados lineales o radiales. Usá setStopColor para cambiar una parada. La geometría del degradado se aproxima con la orientación disponible. Los degradados compartidos no conservan todas sus transformaciones individuales. Las mezclas, pinceles, trazados compuestos y efectos complejos pueden diferir del original.

### Prueba de edición

Desde la carpeta del proyecto, levantá los servicios si estuvieran apagados y ejecutá la prueba de edición. El puerto de Python puede configurarse con DESIGN_PY_PORT. Los enlaces locales de contrato son [Python](http://127.0.0.1:8010/openapi.json) y [Rust](http://127.0.0.1:8001/openapi.json).

```powershell
docker compose up -d
uv run --project python --locked python conformance/advanced_ai.py http://127.0.0.1:8010 http://127.0.0.1:8001
uv run --project python --locked python python/extract_ai.py fixtures/advanced.ai work/mi-extraccion --api http://127.0.0.1:8001
```

La prueba usa una muestra propia, cambia LITORAL por VERANO, modifica una parada de color e instancia el símbolo Star. Las exportaciones aparecen en work/preview8010 y work/preview8001. La extracción por consola escribe boards, layers, texts.json y, cuando están presentes, symbols, components e images. Los JSON de mesa incluyen la biblioteca del documento. Revisá su contenido antes de compartirlo.

Los ocho archivos externos de prueba proceden de [Aspose.PSD para .NET](https://github.com/aspose-psd/Aspose.PSD-for-.NET/tree/master/Examples/Data). La comparación verifica consistencia entre motores. No evalúa fidelidad contra Illustrator. Las pruebas de edición de texto usan una muestra propia con operadores clásicos. Las muestras externas no se distribuyen en el ZIP.


## Separar un archivo

Desde la raíz, elegí uno de estos comandos. La primera variante usa la biblioteca Python local. La segunda utiliza el servidor de Rust y el mismo cliente de línea de comandos.

```powershell
uv run --project python --locked python python/extract_ai.py fixtures/native.ai work/ejemplo-python
uv run --project python --locked python python/extract_ai.py fixtures/native.ai work/ejemplo-rust --api http://127.0.0.1:8001
```

Reemplazá fixtures/native.ai por tu archivo. Usá una carpeta de destino nueva. La salida incluye document.json, index.json y un JSON por capa y por grupo extraíble en layers y components. Los archivos individuales incluyen estilos usados y el identificador del original. Las coordenadas de las subcapas siguen siendo relativas al padre. Para conservar toda la composición usá document.json. Para nombres cirílicos antiguos podés agregar `--legacy-encoding windows-1251`.

## Leer y reutilizar un grupo

Instalá las dependencias con `uv sync --project python --locked` o `cargo build --locked --manifest-path rust/Cargo.toml`. Para levantar las dos API locales usá `docker compose up -d --build`. Ejecutá este ejemplo desde la raíz del proyecto. Cambiá 8010 por 8001 para usar Rust.

```python
import base64, json
from pathlib import Path
from urllib.request import Request, urlopen

def post(route, **body):
    request = Request("http://127.0.0.1:8010/v1/" + route,
                      data=json.dumps(body).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=120) as response:
        return json.load(response)

raw = Path("fixtures/native.ai").read_bytes()
result = post("import", format="ai", aiSource="native", strict=False,
              data=base64.b64encode(raw).decode())
document = result["document"]
print(result["layers"], result["inspection"], document["losses"])
groups = result["inspection"]["componentCandidates"]
if groups:
    library = post("components/extract", document=document,
                   id="Motivo", fields=[], **groups[0])
    print(library["component"])
```

El ejemplo usa una muestra propia de dos capas. Para diseños reales, elegí el grupo por su identificador después de inspeccionar el árbol de document.artboards. El resultado de components/extract incluye una copia actualizada del documento con la definición reutilizable. Las instancias se crean con components/instantiate. Los trazados sin grupo también pueden seleccionarse por ID con dimensiones explícitas. La lista de candidatos incluye grupos dibujados y no certifica que sean símbolos de la biblioteca original.

## Elegir la fuente de datos

| aiSource | Comportamiento |
|---|---|
| native | Lee el cuerpo AI PostScript o los bloques AIPrivateData. Si no hay arte nativo interpretable devuelve un error. |
| auto | Opción predeterminada. Intenta primero la ruta nativa y admite la lectura PDF cuando faltan los bloques o el formato interno no se reconoce. Un bloque dañado puede producir un error. |
| pdf | Solicita la representación PDF anterior. Requiere contenido PDF útil y strict en false para AI. |

En archivos AI sin compatibilidad PDF puede existir un contenedor PDF con una página sin arte. Su función es localizar PieceInfo, Illustrator, Private y los bloques numerados. El lector concatena los bloques en orden antes de descomprimir. La prueba con página vacía verifica que el dibujo procede de esos bloques. inspection.nativeRead y origin.method identifican la procedencia. En archivos antiguos sin capas declaradas, layers queda vacío y los trazados cuelgan de la mesa.

## Alcance y pérdidas

- Se reconocen instrucciones por línea para capas Lb/Ln/LB, grupos u/U, trazados rectos y cúbicos, cierre, relleno, trazo, grises, RGB y CMYK. Las posiciones se expresan en puntos, con origen superior izquierdo. La caja de cada grupo usa los puntos de control y no incluye el grosor del trazo.
- Los nombres admiten escapes octales, UTF-8 y UTF-16BE con marca de orden. Para nombres antiguos en cirílico escapado se puede indicar legacyEncoding con valor windows-1251. La alternativa predeterminada es latin1.
- El archivo AI o PDF admite hasta 24 MiB antes de base64. El cuerpo HTTP puede ocupar hasta 48 MiB. El diccionario ATE admite hasta 8 MiB codificados por tabla. Para el flujo nativo se limita la salida descomprimida a 48 MiB, las instrucciones a 250 000 líneas no vacías y los nodos a 10 000. Procesá archivos externos en un entorno aislado. No hay intérprete de PostScript.

## Verificación reproducible

```powershell
uv run --project python --locked python conformance/native_ai.py http://127.0.0.1:8010 http://127.0.0.1:8001
```

La prueba usa fixtures/native.ai y genera dos contenedores PDF vacíos en memoria con compresión DEFLATE y Zstandard. Comprueba ambos lectores, conversión a componente, generación de instancia y exportación SVG. Las muestras de terceros usadas en desarrollo se excluyen del paquete.

Referencias técnicas usadas para delimitar el subconjunto de lectura [Adobe Illustrator File Format Specification](https://13thmonkey.org/documentation/fonts/AI7FileFormat.pdf) e [informe del proyecto de importación de Inkscape](https://lists.inkscape.org/hyperkitty/list/inkscape-board%40lists.inkscape.org/message/WGWWBRUMJKBM3TOFGZAJQ2P5GFWPLLXT/attachment/4/AIImportProjectTake2.pdf).
