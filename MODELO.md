# Motor de Diseño · Modelo gráfico universal 0.1.0

**Estado** — Contrato 0.1.0 implementado en Python y Rust. Ver [instalación, alcance y límites](ETAPA-1.md).

## Qué se intercambia

Un documento JSON conserva la estructura editable de una pieza y sus recursos referenciados. El mismo árbol sirve para crear desde cero, importar, editar y producir variantes. Una campaña con dos formatos usa dos mesas y una sola definición de cada componente compartido. Una variante independiente recibe otro ID de documento.

La fuente de la estructura es [build.py](specification/build.py), que genera [JSON Schema 2020-12](specification/model.schema.json) y [OpenAPI 3.1](specification/openapi.json). La semántica de este texto complementa el esquema. Si difieren, se debe corregir la discrepancia y añadir una prueba antes de publicar. Los nombres de campos del JSON son iguales en ambos lenguajes.

## 1. Identidad, versiones y orden

| Campo | Semántica |
|---|---|
| schemaVersion | Versión exacta del contrato. Un lector 0.1.0 rechaza otros valores y campos imprevistos. Una migración futura deberá ser explícita. |
| id | Identificador estable dentro del ámbito del cliente. Los IDs internos son únicos en todo el documento, distinguen mayúsculas y nunca dependen del nombre visible. |
| revision | Entero desde 0. Una transacción confirmada lo incrementa una vez. Sin desbordamiento ni vuelta a cero. |
| unit | px, pt o mm. Una unidad común para todas las longitudes. |
| artboards | Entre 1 y 128 superficies independientes en orden de salida. Cada una define ancho, alto, nombre y árbol de hijos. |
| components | Definiciones locales con ID, versión entera y árbol propio. |
| styles | Estilos de pintura reutilizables por ID. |
| assets | Inventario de imágenes, fuentes y originales. Cada recurso lleva tipo y SHA-256 hexadecimal minúsculo. Los bytes se resuelven por separado en el ámbito del cliente. |
| losses | Registro de información desconocida, descartada o aproximada por característica. El destino opcional debe existir. |

Los arrays de hijos se pintan del fondo al frente. Las claves de un objeto JSON carecen de orden semántico. Admitir JSON UTF-8 con claves únicas y números finitos. La capa de entrada HTTP deberá rechazar claves duplicadas antes de construir el valor. Los validadores actuales reciben valores ya decodificados.

## 2. Geometría y pintura

Origen en la esquina superior izquierda de cada mesa. X crece a la derecha e Y hacia abajo. 96 px = 72 pt = 25,4 mm. La resolución de un recurso raster se trata por separado. Las coordenadas se procesan en binary64, sin redondeo intermedio intencional. En pruebas geométricas se admite una diferencia absoluta de 0,000001 unidades del documento. Comparar IDs, orden y estados exactamente.

Cada nodo tiene una matriz local [a,b,c,d,e,f]. Para un punto (x,y), el resultado es (a·x+c·y+e, b·x+d·y+f). Usar vectores columna y multiplicar padre × hijo. La identidad es [1,0,0,1,0,0]. Una traslación de 24 y 64 seguida de una escala del padre por 2 sitúa el origen en (48,128). Una matriz singular es representable, pero una operación que requiera invertirla debe fallar con OPERATION.

Pintar primero el relleno, luego el trazo centrado de ancho local. El relleno nulo es transparente. Un estilo sin trazo omite stroke. La opacidad del grupo se aplica una vez al resultado compuesto. Usar composición normal. Los canales de sRGB y CMYK se almacenan en orden RGB y CMYK, en [0,1]. Las tintas directas conservan nombre y concentración. No convertir espacios ni suponer equivalencias de imprenta sin información suficiente. Los perfiles ICC, degradados, efectos, máscaras y pruebas de color quedan para perfiles futuros.

## 3. Árbol editable

Cada nodo contiene id, name, transform, visible, locked, opacity y content. El discriminador content.type determina los demás campos. La profundidad máxima es 32, contando el primer hijo de mesa o definición como 1. El bloqueo y la invisibilidad se heredan. El bloqueo evita cambios y eliminación, incluso por eliminación de un ancestro. El contenido invisible se conserva al guardar.

| Tipo | Reglas locales |
|---|---|
| layer / group | Contenedor ordenado. Una capa conserva su identidad editorial y admite subcapas. Un grupo organiza objetos. Ambos pueden estar vacíos. |
| rect | Esquina (0,0), ancho y alto positivos, estilo obligatorio. |
| path | Coordenadas absolutas locales. M mueve, L traza una línea, C define dos controles y un destino, Z cierra al último M. El primer comando es M. Z conserva el inicio como punto actual. Un trazado abierto no se convierte en cerrado al guardar. |
| text | Texto Unicode, familia solicitada, tamaño y estilo. Origen en línea base izquierda. Perfil inicial de texto simple. Si no se pueden medir los glifos con certeza, informar incertidumbre. |
| image | Referencia a recurso image. Se ajusta al rectángulo local indicado por ancho y alto. |
| instance | Referencia por ID a una definición. Su matriz precede a la de los hijos de la definición. La versión efectiva es la incluida en el documento. |
| opaque | Región de contenido no interpretado con tamaño, motivo y referencia al original. No autoriza inventar geometría o texto. |

Una definición puede tener grupos, pero en 0.1.0 no puede contener instancias ni directa ni indirectamente. Así se excluyen ciclos de expansión. La edición de definiciones compartidas y las sobreescrituras por instancia requieren un contrato posterior. La instancia puede moverse sin modificar el original.

## 4. API y transacciones

Las cuatro rutas POST reciben y devuelven JSON. Las entradas completas y salidas ilustrativas están en [workflow.json](fixtures/workflow.json). Los nombres de sus bloques corresponden a componentes de OpenAPI.

| Ruta | Entrada → salida | Conducta |
|---|---|---|
| /v1/documents | Document → Document | Validar y devolver el documento. Un lienzo nuevo tiene revisión 0 y puede tener hijos vacíos. |
| /v1/operations | Batch → Change | Comparar baseRevision con la revisión recibida, ejecutar por orden sobre copia y validar el resultado. |
| /v1/validate | Validation → Report | Un resultado por regla, en orden de entrada. Una regla incumplida es un informe HTTP 200. |
| /v1/export | Export → Output | JSON conserva el documento completo. SVG exporta la mesa solicitada. data es texto UTF-8 serializado como string JSON. strict rechaza pérdidas nuevas o incertidumbre que afecte a la salida. |

El servicio inicial no mantiene estado. La comparación de revisiones detecta incoherencia dentro del pedido. La aplicación que persiste documentos debe realizar la comparación y escritura atómica contra su propia revisión vigente.

Las operaciones actúan en árboles de mesas. insert recibe una mesa, capa o grupo como parent e índice desde 0 hasta la cantidad actual de hijos inclusive. setTransform reemplaza la matriz local. setStyle cambia la referencia en una figura o texto. setText sustituye el contenido de un texto. remove quita un subárbol. Rechazar tipo incompatible, referencias inválidas, índices fuera de rango y cambios bloqueados. No reutilizar un ID eliminado en el mismo lote.

El lote es atómico. Ante error se descarta la copia. Con dryRun se devuelve la copia propuesta con la revisión original y simulated verdadero. Una confirmación incrementa la revisión una vez. changed enumera los IDs directamente afectados en orden de primera operación, sin repetir, incluyendo la raíz insertada o eliminada.

## 5. Reglas y agentes

Cada regla tiene ID único dentro de la solicitud y apunta a un nodo de mesa existente. Los agentes deben usar IDs, consultar los diagnósticos y validar de nuevo tras un cambio. El contrato separa las reglas del documento para aplicar distintas guías al mismo diseño. La inferencia y aprobación de reglas quedan para la etapa 4.

- margin calcula el mínimo de izquierda, arriba, ancho de mesa menos derecha y alto de mesa menos abajo. Usar los límites pintados transformados, incluido el trazo, antes de recortar por la mesa. Un valor negativo indica desborde. Cumple si alcanza el mínimo dentro de la tolerancia.
- palette comprueba los rellenos y trazos visibles del subárbol expandido. Comparar espacio y nombre exactamente, canales y concentración con tolerancia absoluta de 0,000001. Un color verificablemente prohibido da fail aunque haya otros desconocidos.
- Usar unknown si faltan recursos o evidencia para decidir, incluido un conjunto sin pintura visible. Nunca certificar una guía por ausencia de información. Un nodo inexistente es un error de referencia.

**Caso de referencia.** En [campaign.json](fixtures/campaign.json), la instancia logo coloca un triángulo de 64 × 64 en (24,64). En la mesa de 1080 × 1080 las distancias son 24, 64, 992 y 952 px. La regla de 48 px falla. Reemplazar la matriz por [1,0,0,1,48,64] lleva el mínimo a 48 px y la revisión a 1. Caso comprobado en la etapa 1.

## 6. Errores y conformidad

| Código | Significado |
|---|---|
| SHAPE | Forma, rango, discriminador o versión inválidos. |
| DUPLICATE | ID repetido. |
| REFERENCE | ID ausente o tipo de referencia incorrecto. |
| NESTING / PATH | Instancia dentro de definición o primer comando distinto de M. |
| LIMIT | Profundidad o presupuesto agotado. |
| REVISION / LOCKED | Revisión incorrecta o edición bloqueada. |
| OPERATION / LOSS | Operación imposible o exportación estricta con pérdida. |

Validar primero forma, luego IDs de documento, estilos, recursos, componentes y mesas. Recorrer en profundidad primero definiciones y después mesas. Por nodo comprobar profundidad, ID, anidamiento y trazado. Resolver referencias al final. En HTTP se usan 409 para conflictos de revisión o bloqueo, 413 para límites y 422 para los demás errores del contrato. Error.pointer es JSON Pointer sobre el pedido, vacío para la raíz. Los validadores locales entregan solo el código inicial.

## 7. Estrategia de importación AI

Conservar los bytes originales. Registrar en origin el ID del recurso source, el localizador interno y el método native, pdf o inferred. Una agrupación reconstruida no acredita una capa nativa. Priorizar AI con contenido PDF utilizable, luego comparar la estructura nativa. La escritura nativa sigue en investigación.

| Muestra pendiente | Referencia necesaria | Prueba de aceptación |
|---|---|---|
| AI con PDF compatible | Captura, mesas, objetos y lista de capas | Distinguir gráficos reales de una página de aviso. Medir qué objetos se recuperan. |
| AI sin PDF utilizable | Original del mismo diseño y versión de Illustrator | Informar contenido desconocido cuando no se pueda leer. Evitar documentos vacíos con éxito aparente. |
| AI con subcapas ocultas | Capturas con visibilidad activada y desactivada y jerarquía completa | Comparar nombres, orden, visibilidad y vínculos. Señalar cada dato no probado. |

No hay muestras AI en este paquete. La validación de estos casos sigue pendiente. El esquema permite representar el diagnóstico, pero no implementa el lector.

## 8. Reproducción

Desde la raíz del proyecto, usá uv y Cargo con los archivos de bloqueo versionados. uv crea python/.venv automáticamente.

```powershell
uv sync --project python --locked
uv run --project python --locked python python/contract.py
cargo run --locked --manifest-path rust/Cargo.toml
```

Para revisar calidad y tipos, ejecutá estos comandos desde la misma carpeta.

```powershell
uv run --project python --locked ruff check python/contract.py
uv run --project python --locked ruff format --check python/contract.py
uv run --project python --locked ty check python/contract.py
```

Para validar un archivo, añadir fixtures/campaign.json al comando Python o añadir -- fixtures/campaign.json al de Cargo. La ejecución sin argumentos comprueba 17 documentos y la estructura de 7 mensajes. Los ejemplos son resultados esperados, no ejecuciones de un servidor.

Regenerar con `uv run --project python --locked python specification/build.py` y `uv run --project python --locked python conformance/examples.py`. Ejecutar las dos suites después de cada cambio. Python usa dict y JSON Schema, Rust usa serde_json::Value y JSON Schema. Las referencias, unicidad y demás invariantes del árbol se comprueban en código independiente. El perfil inicial no incluye modelos tipados completos, aislamiento de entradas hostiles para servidores públicos.
