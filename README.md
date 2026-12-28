# Trazo · Motor de Diseño

[Compatibilidad con Illustrator, efectos, tipografía y símbolos](ILLUSTRATOR.md) · [API](specification/openapi.json) · [MCP y composición](TRACK.md)

## Silhouette Fridays

[Plan de producto e implementación en 12 etapas](docs/planning/SILHOUETTE-FRIDAYS.md) · [Ejemplo de control de una tarjeta](docs/planning/tarjeta/front.svg)

El plan describe la evolución prevista de Trazo. Las instrucciones de uso siguientes corresponden a la versión actual.

## Usar el editor local

Abrí Docker Desktop en modo Linux y ejecutá **Iniciar-Trazo.cmd** con doble clic. El lanzador inicia ambos motores y comprueba que respondan. Con los servicios activos podés entrar directamente al [editor Python](http://127.0.0.1:8010/) o al [editor Rust](http://127.0.0.1:8001/). Para cerrar los dos ejecutá `docker compose stop` desde esta carpeta. Docker vuelve a iniciarlos al arrancar si estaban en ejecución.

1. Probá el afiche Marea, creá un proyecto con Nuevo o abrí un AI, EPS de Illustrator, SVG, PDF o JSON. También podés soltar el archivo en la ventana. En AI, revisá Detalles o Avisos para saber si se leyó el contenido nativo o la vista PDF. El ejemplo propio `fixtures/advanced.ai` tiene dos mesas.
2. Seleccioná un elemento en el lienzo o en Capas. Arrastralo o cambiá los valores en Propiedades. Para editar texto hacé doble clic y cambiá Contenido. Confirmá saliendo del campo. Elegí una capa para exportarla a SVG. Recursos permite insertar componentes y descargar imágenes incrustadas.
3. Para reutilizar un diseño, seleccioná un grupo y elegí Crear componente. Extraé la Guía de marca, ajustá colores, fuentes y margen y aprobala. Probá Validar diseño y Crear variantes. La composición usa título, componente y bajada opcional. Podés abrir una variante y seguir editándola.
4. Guardar o Ctrl S descarga el modelo JSON editable. La guía se descarga desde su panel y se importa con Abrir. Cada navegador y puerto conserva únicamente el último proyecto en IndexedDB. Guardá una copia antes de abrir otro. Deshacer y Rehacer funcionan durante la sesión.
5. Exportar ofrece SVG, PNG, PDF y JSON. El PDF contiene la mesa visible rasterizada sobre blanco y una copia del proyecto completo, incluidos objetos ocultos. Para compartir una única mesa sin el modelo usá PNG. El editor no escribe el formato propietario AI.

Los archivos se procesan en esta PC. Usá entradas de confianza. Conservá los originales y revisá las advertencias antes de publicar. El modelo editable aproxima algunas funciones de Illustrator. Consultá [alcance y límites](AI-NATIVO.md). La interfaz utiliza los mismos endpoints REST que un agente.

## Verificación

Con ambos servicios activos, ejecutá desde la raíz del proyecto los siguientes comandos. Para la prueba opcional de interfaz necesitás Node, Playwright y Chrome.

```powershell
uv sync --project python --locked
$urls = @("http://127.0.0.1:8010","http://127.0.0.1:8001")
foreach ($prueba in "regression","native_ai","advanced_ai","ate_ai","linked_ai","appearance","pdf_layers","interop") {
    uv run --project python --locked python "conformance/$prueba.py" @urls
}
node conformance/studio.cjs
node conformance/appearance.cjs
```


## Lector AI avanzado

[Guía de edición, símbolos, mesas y recursos](AI-NATIVO.md) · [Prueba de edición](conformance/advanced_ai.py)

Desde esta carpeta ejecutá `docker compose up -d --build`. Los contratos están en [Python 8010](http://127.0.0.1:8010/openapi.json) y [Rust 8001](http://127.0.0.1:8001/openapi.json).

## Etapas anteriores
[Etapa 2.2 · SVG avanzado y modelo 0.2.0](ETAPA-2.2.md)

[Especificación 0.1.0 y pruebas de conformidad](MODELO.md) · [Etapa 1 · instalación, API y pruebas](ETAPA-1.md)

[Etapa 2 · lector SVG y separación de capas](ETAPA-2-SVG.md)

[API 0.3 · instalación, campaña y límites](TRACK.md) · [Contrato REST](specification/openapi.json) · [Ejemplos](examples/campaign)

Python y Rust ofrecen edición, composición, guías, REST y MCP. [Lectura nativa de Illustrator, capas y componentes](AI-NATIVO.md).

## Plan de desarrollo · propuesta inicial

El primer caso de uso será crear una campaña editable para dos formatos a partir de piezas de referencia. El sistema deberá poder explicar de dónde salió cada componente, qué reglas se aplicaron y qué información se perdió al importar o exportar.

### Decisiones propuestas

- Dos bibliotecas independientes. Una aplicación Python podrá importar el paquete sin instalar Rust. Una aplicación Rust podrá usar el crate sin instalar Python. Los dos motores podrán funcionar sin red, sin Illustrator y sin un modelo de IA.
- Una especificación versionada y una batería común de pruebas. Cada función se diseña una vez y se implementa en ambos lenguajes. Python servirá para iterar primero. Rust se implementará dentro de la misma etapa, antes de ampliar el alcance.
- Código propio para el modelo editable, operaciones, reglas, composición, extracción de componentes, inferencia de lineamientos, lectura y escritura del subconjunto de formatos admitido y diagnóstico de pérdidas. Usar dependencias acotadas para HTTP, XML, compresión, fuentes, rasterizado y códecs. Registrar licencias y versiones. Evitar que una biblioteca externa defina el modelo del producto.
- El motor recibe datos estructurados. Un agente puede proponer decisiones creativas y llamar a las mismas operaciones que una aplicación. La validación de reglas explícitas debe ser reproducible sin consultar al agente.

### Entregas y pruebas de aceptación

| Etapa | Trabajo | Qué demuestra que está lista |
|---|---|---|
| 0 · Contrato y riesgo de Illustrator | Definir documento, operaciones, errores, OpenAPI, JSON Schema y ejemplos. Reunir archivos autorizados con capturas y jerarquía de referencia. Probar primero AI con PDF, sin PDF utilizable y con subcapas ocultas. | Cada caso distingue contenido recuperable, desconocido y descartado. Hay una decisión documentada sobre qué variantes AI se investigarán primero. |
| 1 · Primera API utilizable | Implementar en ambos motores mesas, grupos, capas, rectángulos, trazados simples, texto, estilos y referencias a componentes. Crear desde un lienzo vacío, instanciar un logo, cambiar un título, validar margen y paleta, exportar SVG y JSON. Ofrecer adaptadores FastAPI y Axum. | El mismo pedido HTTP produce una pieza editable en ambos servicios. Una infracción identifica el objeto y la regla. Corregir y volver a validar deja el informe limpio. |
| 2 · Importar y separar | Construir lector SVG por subconjuntos y lector del contenido PDF admitido en AI. Extraer objetos, recursos, transformaciones y capas comprobables. Exportar capas individuales con sus dependencias y vista PNG. | Al recomponer las capas admitidas se reproduce la referencia dentro de la tolerancia acordada. Si se desconoce la jerarquía, el informe lo indica. Nunca se inventan nombres de capas nativas. |
| 3 · Componentes y edición | Detectar grupos repetidos, permitir selección manual, guardar componentes versionados con campos editables y propiedades protegidas. Implementar operaciones atómicas, historial y diferencias. | Extraer una tarjeta de producto, crear diez instancias, variar precios y actualizar el estilo compartido conservando cada precio. Una operación fallida deja intacto el documento. |
| 4 · Guidelines y control | Medir paletas, tipografía, grillas, separación y zonas de protección. Proponer reglas con ejemplos, excepciones, frecuencia y procedencia. Permitir aprobar, editar y versionar por marca y formato. Generar guía visual y reglas JSON desde la misma versión. | Una excepción aislada queda como observación. Solo una regla aprobada puede bloquear la entrega. Se prueban piezas reservadas que no participaron de la inferencia. |
| 5 · Diseño desde cero | Convertir un brief estructurado en jerarquía de contenido. Elegir componentes, distribuirlos con restricciones, medir texto, explorar variantes y ordenar las válidas. Mantener editables texto, geometría y vínculos a componentes. | Crear desde lienzos vacíos una pieza cuadrada y otra vertical con los mismos recursos, sin copiar una plantilla completa. Un título imposible de acomodar genera un conflicto explícito. |
| 6 · Agentes y producción | Exponer operaciones por MCP y REST, añadir previsualización, simulación de cambios, control de revisiones, trabajos por lote y exportación PDF. Preparar imágenes Docker independientes y métricas por motor. | Un agente completa la campaña, inspecciona el resultado y corrige una infracción. Repetir una solicitud con la misma clave no duplica cambios. Una edición sobre una revisión vieja se rechaza. |

### Compatibilidad con Illustrator

Investigar en paralelo desde la etapa 0. El primer hito de API se puede publicar aunque la lectura nativa siga en investigación.

1. Conservar el original y distinguir representación PDF, datos editables nativos y elementos reconstruidos. Comprobar que el contenido PDF sea realmente el diseño.
2. Comparar cada versión de archivo con referencias de Illustrator. Medir por separado aspecto visual, jerarquía, texto editable, máscaras, efectos y color. Una previsualización correcta no prueba editabilidad.
3. Implementar lectura nativa incremental según los resultados. Cuando algo quede fuera del alcance, devolver un diagnóstico por elemento y conservar el original. En modo estricto, detener una exportación que perdería contenido requerido.
4. Entregar primero SVG y PDF interoperables. La escritura de AI nativo queda como hito independiente sujeto a pruebas de reapertura, edición y guardado en Illustrator. Postergar PSD y EPS hasta estabilizar el flujo principal.

### Contrato para aplicaciones y agentes

El paquete local y HTTP compartirán las mismas operaciones. La primera API podrá funcionar sin base de datos, recibiendo y devolviendo el documento completo. Las rutas son propuestas.

| Ruta POST | Resultado |
|---|---|
| /v1/documents | Crea un documento editable a partir de mesas, recursos y operaciones iniciales. |
| /v1/operations | Aplica cambios atómicos o los simula y devuelve las diferencias. |
| /v1/validate | Devuelve estado, regla, gravedad, objeto, ubicación, valor observado y esperado. |
| /v1/export | Devuelve el archivo, formato efectivo y advertencias de pérdida. |
| /v1/import | Devuelve documento, procedencia y capacidades recuperadas. |
| /v1/components/extract | Devuelve un componente reutilizable y sus dependencias. |
| /v1/guidelines/infer | Propone lineamientos con evidencia y excepciones. |
| /v1/compose | Genera alternativas editables con un informe de restricciones por alternativa. |

Ejemplo de entrada futura para la etapa 5

```json
{
  "brief": {"headline": "Colección de verano", "price": "$ 24.900"},
  "guidelines": "marca-demo@3",
  "components": ["logo@2", "precio@1", "producto@4"],
  "artboards": [[1080, 1080], [1080, 1920]],
  "unit": "px",
  "variants_per_artboard": 3,
  "seed": 42
}
```

### Criterios comunes de calidad

- Comparar árboles normalizados, orden de dibujo, códigos de error e identificadores estables. Fijar unidades, redondeo, origen, matrices, espacios de color, fuentes y semillas. Comparar imágenes con tolerancia explícita por caso.
- Para cada regla distinguir cumplimiento, incumplimiento y datos insuficientes. Un texto convertido a curvas no permite certificar la fuente original.
- Desde la primera API limitar tamaño, tiempo, memoria y complejidad. Al importar, aislar el procesamiento, impedir scripts y recursos externos automáticos y limitar la descompresión. Separar recursos de distintas marcas.
- Medir latencia, memoria y fidelidad con el mismo corpus en ambas implementaciones antes de asignar objetivos de rendimiento. Estimar calendario y costo tras las etapas 0 y 1.

### Primer ejercicio de desarrollo

Crear una pieza de 1080 × 1080 px con un logo vectorial de prueba y un título. Exigir 48 px de margen. Colocar el logo a 24 px, detectar la infracción, moverlo a 48 px y exportar el resultado editable. Guardar pedido, respuesta, SVG y diagnóstico de referencia como primer caso compartido. Repetir por biblioteca local y HTTP en ambos lenguajes.
