# Controles, evidencia y propuestas

Una regla necesita un objeto medible, un criterio y evidencia. El motor nunca consulta un modelo de lenguaje para decidir si una medida cumple. El agente puede pedir recortes y aportar observaciones. Las observaciones no cambian los resultados del motor.

## Cómo leer un resultado

Cada hallazgo de `audit/run` incluye una explicación en español (`explanation`), una orientación para corregir incumplimientos (`suggestion`) y un código estable (`reason`). Si falta evidencia, la explicación indica qué verificar. El agente debe decidir sus siguientes consultas con `status`, `reason`, `expected`, `observed`, `units` y `target`. Los textos redondean las medidas a seis decimales y omiten el contenido del arte. El informe completo puede contener reglas y datos privados.

En la tarjeta ficticia, `position/group42` informa “Márgenes · Incumple la guía. Margen derecho 296 px (guía ≥ 24 y ≤ 40 px). Margen inferior 276 px (guía ≥ 16 y ≤ 32 px).” La propuesta incluye `reason` con esa explicación, `action` con el cambio sugerido y `baseRevision`. El desplazamiento exacto está en `delta`. Al simular la operación los márgenes quedan en 32 y 24 px. Cambiar la guía cambia los valores que se comparan.

La orientación puede requerir trabajo manual. Solo las entradas en `proposals` contienen operaciones ejecutables. Antes de aplicar hay que simular, comprobar conflictos y obtener aprobación. La [tabla compartida](../specification/feedback.json) define los mensajes de los 35 operadores. Python, Rust y WASM la incluyen localmente.

## Un sello de packaging

Este ejemplo sirve para cualquier producto con un objeto de ID estable. Requiere exactamente un sello y ubicarlo en la esquina superior izquierda. Guardalo como YAML o JSON equivalente.

```yaml
version: draft-1
id: packaging
units: mm
selector:
  id: sello
rules:
  - id: requerido
    check: count
    exact: 1
  - id: ubicacion
    check: edgeDistances
    left: {min: 4, max: 6, preferred: 5}
    top: {min: 4, max: 6, preferred: 5}
    proposal: translate
  - id: proporcion
    check: aspectRatio
    exact: 1
    tolerance: 0.01
```

Los selectores admiten `id`, `name`, `type`, `artboard`, `layer`, `component`, `role`, `variant`, `brand` y `format`. Los atributos presentes se combinan por igualdad. El selector propio de una regla reemplaza el selector general. El alcance `scope` se mantiene. La marca y el formato provienen de `context`. La mesa es el ID del documento. Para una pieza de mesa única se acepta el alias `semantics.artboard`.

La condición `when` filtra candidatos. Las dependencias `dependsOn` apuntan hacia reglas anteriores y dejan el control pendiente si no pasaron. Los controles compuestos también referencian reglas anteriores. No se reordenan ni se ejecuta código de una guía. En YAML usá únicamente valores compatibles con JSON, fechas entre comillas y sin alias o etiquetas específicas. El contrato rechaza operadores desconocidos, referencias inválidas y claves fuera del esquema.

## Qué significa el resultado

| Estado | Interpretación |
|---|---|
| pass | Hay evidencia para afirmar que se cumple |
| fail | Hay evidencia para señalar un incumplimiento |
| unknown | Faltan datos o la medición es incierta |
| not_applicable | La condición o el alcance excluyen la pieza, o hay una excepción vigente |

Se considera `blocked` si falla una regla de severidad `error`. Un error obligatorio desconocido o la ausencia de evaluaciones dejan el resultado en `review`. En los demás casos se devuelve `approved`. Una regla puede tener severidad `warning` o `info`. Para no aprobar una pieza sin una marca obligatoria, incluí siempre un control `count` con un alcance adecuado. Si se requiere validar una mesa que puede faltar, controlá también el inventario en el anfitrión.

El informe tiene `states` por regla y `findings` por objeto. Si varios objetos coinciden, la prioridad de agregación es falla, pendiente, cumple y fuera de alcance. La cobertura se calcula con `evaluated / applicable` y el cumplimiento con `passed / evaluated`. Si el denominador es cero se omite el porcentaje. `record` contiene las huellas normalizadas del diseño, las reglas y los roles, además de la versión del motor, unidad y contexto. Son huellas para diagnóstico. Las revisiones y el control de escritura del anfitrión protegen la confirmación.

## Operadores

| Controles | Parámetros y alcance |
|---|---|
| count, width, height, aspectRatio, area, angle, opacity | `min`, `max` o `exact`, con `tolerance`. El área corresponde a la caja por defecto. Ángulo en grados |
| boardWidth, boardHeight | Dimensiones de la mesa del objeto elegido |
| edgeDistances | Intervalos por lado. `preferred` fija un objetivo dentro del rango. Una cota mínima sola permite un elemento centrado |
| minDistance, noOverlap, containedBy, aligned | `other` selecciona otros objetos de la misma mesa. Usan cajas alineadas con los ejes por defecto. Para alinear elegí `axis` |
| outsideZone | `zone: [x,y,ancho,alto]`. Verifica que la intersección de cajas no supere la tolerancia |
| grid | `step` y `axis` opcional entre x, y o both. Compara la esquina superior izquierda |
| fullyVisible, insideArtboard | Visibilidad heredada, límites y posible oclusión. Ante un recorte o una oclusión no demostrable se devuelve unknown |
| approvedComponent | `allowed` lista identificadores oficiales. Requiere identidad confirmada |
| palette, colorSpace | `allowed` de colores hexadecimales o espacios. `maxChannelDelta` es tolerancia por canal sRGB de 0 a 255 |
| contrast | `background`, `minimum` y `reference`. Compara luminancia de un relleno sólido opaco con el color de fondo declarado. El anfitrión verifica la declaración |
| fontFamily, fontSize, fontWeight, leading | Familia en `allowed` o límites numéricos. Los atributos faltantes y los textos convertidos a curvas requieren revisión |
| characters, requiredText, textPattern, noOverflow | Recuento de caracteres, subcadena `value`, patrón acotado o señal explícita de desborde. Usá patrones simples con clases y anclas. Los motores de expresiones regulares son distintos |
| effectiveDpi, bleed | `minimum`. Para píxeles, la resolución requiere `context.pixelsPerInch`. El sangrado se comprueba sobre el alcance de un rectángulo plano. No certifica preimpresión |
| all, any, not | `children` o `child` por ID. Las reglas auxiliares siguen teniendo su severidad propia. Usá `info` para auxiliares cuyo fallo individual sea aceptable |

El origen está arriba a la izquierda. X crece a la derecha e Y hacia abajo. Cada transformación es `[a,b,c,d,e,f]`. Se acumulan las matrices de los grupos. Se admiten px, pt y mm según 96 px por pulgada y 72 pt por pulgada. En porcentajes se usa el ancho para X y el alto para Y. Las dimensiones de texto sin una caja fiable, los arcos sin medición, ciertas uniones de trazo, máscaras y efectos pueden dejar controles pendientes. Las cajas pintadas y geométricas se piden mediante `bounds`. Las comparaciones inclusivas usan un margen numérico de 0,000001.

## Identidad y fuentes

En `geometry/measure` obtené la huella de un elemento oficial, revisá el activo y registralo en una biblioteca de confianza. Pasá `library: [{id, role, version, fingerprint}]` y `document` a `components/identify`. Una coincidencia única sin deformación ni ambigüedad puede crear un vínculo confirmado. Una hipótesis visual conserva `verification: candidate` hasta la revisión humana. La huella usa el contenido, estilos y transformaciones internas del subárbol con precisión de cinco decimales. Ignora su nombre y movimiento externo. No reconoce automáticamente todas las equivalencias visuales entre trazados diferentes.

Los vínculos manuales tienen `node`, `role`, `verification` y opcionalmente `component`, `variant`, `fingerprint`, `author`, `evidence` y `confidence`. Si la imagen está aplanada o la extracción fue parcial, marcá `inventory` como `flattened` o `partial`. Los nombres de capa son pistas. La [tarjeta de prueba](planning/tarjeta/semantics.json) tiene vínculos manuales para separar el problema de identidad del de posición.

## Manuales y versiones

1. Extraé texto con `excerpts` o entregá los fragmentos a `guidelines/evidence`. Para imágenes se admite una función OCR del anfitrión. Conservá referencia, página, región y procedencia de cada fragmento.
2. Usá `guidelines/infer` sobre documentos aprobados para sugerir colores, tipografías, márgenes y grillas. El resultado inicial es borrador. Las observaciones de ejemplos rechazados quedan como evidencia.
3. El administrador revisa y aprueba las reglas. `guidelines/resolve` combina `guides` con ID, versión, referencia `source`, `approved`, prioridad `precedence` y controles. Ordena de menor a mayor prioridad. Un control repetido requiere `overrides` y una prioridad mayor. Con conflictos, `rules` es nulo. `effective` permite fijar una fecha de entrada en vigor. Una excepción individual registra `author`, `reason` y `until` inclusivo. Pasá una fecha ISO explícita en `context.date`.
4. `rules/compile` toma un borrador y tokens JSON. Una referencia como `{spacing.min}` busca `tokens.spacing.min.$value`. Las dimensiones deben coincidir con la unidad del borrador. Se rechazan ciclos y referencias faltantes. Es un subconjunto de Design Tokens.
5. `Registry.register` recibe nombre, versión y función local que traduce una regla personalizada al lenguaje portable. Solo el anfitrión registra funciones. Guardá el resultado compilado con la guía y probalo contra muestras independientes.

### Registrar una regla local

Los ejemplos de [Python](../examples/sdk/python_demo.py) y [Rust](../examples/sdk/rust/src/main.rs) registran una extensión `square` de versión 1. La guía recibe una tolerancia de 0,01 y selecciona el objeto `sello`. El registro produce un control `aspectRatio` con objetivo 1 y referencia a la sección de origen. Al auditar exclusivamente la proporción, el cuadrado pasa y el sello de 60 × 30 px falla. La [guía completa de packaging](../examples/packaging/rules.yaml) además comprueba presencia y ubicación, por lo que la muestra inicial queda bloqueada.

Para compartir la guía exportá `guide.rules` en Python o `guide.rules()` en Rust como JSON. El receptor puede ejecutar los controles compilados sin instalar la función. Para propiedades que no pueden expresarse con los operadores disponibles hace falta ampliar el contrato y crear la misma evaluación en ambos motores. Mantené aparte los comentarios subjetivos del agente.

## Corrección segura

`proposal: translate` genera un traslado. `fix: {type: scale}` ajusta ancho o alto proporcionalmente alrededor del origen local. También se admiten `fix: {type: setText, value: ...}` y `fix: {type: setStyle, style: ...}`. Cada propuesta declara operaciones concretas. `audit/preview` recalcula toda la guía sobre una copia y devuelve conflictos, hallazgos resueltos y pendientes. `compare` calcula las diferencias de píxeles entre dos documentos. Una región o línea base visual requiere las mismas fuentes y condiciones de render.

`audit/apply` requiere revisión base, propuestas, `approved: true` y actor. Rechaza revisiones viejas, varias propuestas para el mismo destino o infracciones nuevas. No hay un bucle de corrección automática. Descartá la propuesta para rechazarla. Para publicar, repetí la auditoría sobre la versión persistida. La aplicación anfitriona es responsable de validar la identidad del actor y conservar su decisión.

## Medir por contorno

La guía [ejemplos de geometría](../examples/geometry/rules.json) se puede ejecutar sobre [art.svg](../examples/geometry/art.svg) con cualquiera de los motores.

```powershell
uv run --project python --locked silu audit examples/geometry/art.svg --rules examples/geometry/rules.json
rust/target/debug/silu.exe audit examples/geometry/art.svg --rules examples/geometry/rules.json
```

Elegí `precision: "outline"` para medir contornos lineales y `precision: "box"` para medir cajas alineadas a los ejes. Si se omite la propiedad se conserva la semántica anterior. Los rectángulos inclinados de la muestra tienen una distancia de 10 px. Sus cajas se superponen en 4050 px². Para un margen de seguridad rectangular la caja puede ser el criterio correcto. Para medir el espacio entre las piezas impresas usá el contorno.

| Operador | Medición por contorno |
|---|---|
| `area` | Área interior del polígono en unidades cuadradas |
| `minDistance` | Menor distancia a los objetos del selector `other` en la mesa. Contacto, superposición y contención dan cero |
| `noOverlap` | Mayor área compartida con un objeto del selector, en unidades cuadradas. Se permite contacto sin área |
| `outsideZone` | Área que interseca el rectángulo `[x, y, ancho, alto]` de la guía |
| `containedBy` | Cumple si un solo objeto de referencia contiene la pieza. En modo contorno la tolerancia representa el área permitida fuera del contenedor. En modo caja sigue siendo una distancia por eje |

Para porcentajes se normalizan los ejes independientemente respecto de la mesa. El área resultante se expresa en puntos porcentuales cuadrados. Para tamaños físicos elegí mm o pt. Las coordenadas incluyen las transformaciones heredadas, incluso reflejos. El motor excluye el propio elemento al buscar el más cercano.

**Alcance.** Se admiten rectángulos de esquinas rectas y un único polígono cerrado de entre 3 y 128 vértices, también cóncavo, sin cruces propios. El lector debe haberlo normalizado a M, L y Z. Con `bounds: "painted"` se requiere un relleno visible opaco, sin trazo, máscara ni efectos que impidan conocer el borde. `bounds: "geometry"` permite evaluar la forma base sin el trazo o el recorte. Curvas, formas compuestas, grupos, texto, imágenes y otros perfiles incompatibles dejan la evaluación pendiente. Si un objeto de referencia seleccionado es incierto, la comparación de esa mesa queda pendiente. El motor conserva la caja en el hallazgo para localizar el recorte del agente.

**Método y límites.** Un árbol de cajas por mesa descarta ramas que no pueden cambiar la separación mínima o la superposición máxima. Para contornos, la intersección se integra en franjas verticales delimitadas por vértices y cruces. En cada franja la longitud de solapamiento varía linealmente. Se usa aritmética de punto flotante y un presupuesto de cuatro millones de unidades de trabajo geométrico por auditoría. Un exceso produce `LIMIT` en lugar de una aprobación incompleta.

La [prueba nativa](../conformance/geometry.py) compara los dos motores, incluye un contraste por fuerza bruta y procesa 1300 objetos. La [prueba del navegador](../web/scripts/geometry-test.mjs) crea una regla desde el editor. Para contrastar el algoritmo con GEOS usá `uv run --project python --locked --extra server --with shapely python conformance/geometry_oracle.py`. Shapely se usa solo como referencia de pruebas.
