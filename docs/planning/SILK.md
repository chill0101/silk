# Silk · Plan de producto e implementación

> Versión 0.4 en desarrollo. Consultá el [estado por etapa](../ESTADO.md), los [SDK vigentes](../SDK.md) y [los comandos de verificación](../OPERACION.md). Los ejemplos de interfaz de este plan son propuestas de diseño.

**Motor** Silk · **Editor** Silk Studio

**Identificador técnico propuesto:** `silu`

**Estado:** planificación. Base revisada en `6e75415`. Los paquetes, métodos y contratos nuevos de este documento son propuestas. El directorio Motor-Diseno, el repositorio trazo y los comandos actuales siguen funcionando.

## Qué tiene que poder hacer una persona

Una empresa integra un editor en su plataforma. Su equipo de marca carga manuales, componentes oficiales y ejemplos. Aprueba reglas con alcance, tolerancias y evidencia. Un usuario abre un AI o una plantilla, suelta un fondo dentro de una máscara, reemplaza un logo y recibe indicaciones concretas. Puede comparar una propuesta con el original, aprobarla y descargar un resultado interoperable. Un agente puede realizar ese mismo trabajo con permisos explícitos y dejar un registro reproducible.

**Primera prueba de producto.** Una tarjeta tiene que mostrar exactamente un logo autorizado en la zona inferior derecha. Un grupo sin nombre también debe poder identificarse. Un logo ausente, uno mal ubicado y una pieza aplanada en la que la identidad es incierta requieren tres respuestas distintas. La lógica debe servir también para un sello en un envase o una firma en un anuncio. No se codifica ninguna marca en el motor.

- [Ejemplo visual con una infracción](tarjeta/front.svg)
- [Reglas ilustrativas en JSON](tarjeta/rules.json)
- [Identificación semántica de referencia](tarjeta/semantics.json)
- [Resultados esperados y propuesta de cambio](tarjeta/expected.json)

El ejemplo es una especificación de aceptación con arte ficticio. Sus medidas no pertenecen a una marca real. El endpoint actual de validación aún no interpreta este contrato. Al importar front.svg en los dos motores de la versión base se recuperan los grupos background, issuer, chip y group42. Ambos lectores registran tres avisos por el atributo rx. En la etapa 2 se debe preservar el radio y en la 6 verificar visualmente las esquinas de la máscara tras reemplazar el fondo.

## Punto de partida

| Área | Existe hoy | Trabajo pendiente |
|---|---|---|
| Núcleo | Modelo 0.2.0, funciones locales de Python y Rust, edición por lotes con revisión, historial en memoria | Empaquetado, tipos públicos, aislamiento por proyecto, migraciones y persistencia |
| Archivos | Lectores propios de perfiles SVG y AI, lectura parcial de PDF, extracción de capas, recursos y componentes | Proyecto abierto editable, entrada como recurso, más cobertura y diagnóstico por objeto |
| Illustrator | AI privado y PostScript, mesas, símbolos, imágenes, ATE y algunos efectos | Casos reales de fidelidad, texto complejo, instancias originales, trazados y apariencias. Ver [límites actuales](../../ILLUSTRATOR.md) |
| Control | Reglas de margen y paleta. La guía básica revisa colores, fuentes y márgenes de algunas instancias | Selectores semánticos, reglas combinables, evidencias, corrección y evaluación de cobertura |
| Edición | Aplicación web local conectada por HTTP, selección, capas, fotos incrustadas, textos, efectos e instancias | Edición embebible por instancia, carga directa, máscaras sencillas y permisos |
| Automatización | 18 rutas REST y herramientas MCP, comparación, lotes y composición limitada | Contexto visual y semántico, revisión autónoma controlada y generación restringida |

## Arquitectura

```mermaid
flowchart TB
  Host[Aplicación web o desktop] --> View[Editor embebible]
  View --> TS[SDK TypeScript]
  TS --> W[Worker con WASM]
  W --> R[Core Rust]
  TS --> Bridge[Adaptador nativo o HTTP opcional]
  Bridge --> R
  Bridge --> P[Core Python]
  Agent[Agente] --> Tools[SDK o MCP con permisos]
  Tools --> R
  Tools --> P
  CLI[CLI y API REST] --> R
  CLI --> P
  R --> Contract[Contratos compartidos y pruebas]
  P --> Contract
  Contract --> Files[SVG, recursos, JSON, tokens y ZIP]
```

### Límites de los módulos

| Módulo | Responsabilidad | Implementación |
|---|---|---|
| Modelo y operaciones | Identidades estables, mesas, capas, recursos, estilos, componentes, restricciones, operaciones reversibles | Python con tipos públicos y validación de esquema. Rust con structs, enums y Serde. Entrada por bytes, sin rutas obligatorias |
| Importación y exportación | Distinguir archivo, proyecto y recurso. Informar qué se preservó | Mantener lectores independientes, encapsular XML, PDF, imágenes, compresión y fuentes detrás de interfaces |
| Geometría y render | Medidas, consultas, regiones y evidencia visual | Misma matemática y tolerancias. Puede variar el rasterizado dentro de un umbral documentado |
| Guidelines y reglas | Resolver tokens, selectores, expresiones, restricciones y fuentes | Compiladores independientes hacia un árbol declarativo común. Evaluación local pura |
| Auditoría y correcciones | Informes, simulación, comparación, autorización, historial | Las mismas operaciones versionadas para personas y agentes |
| Aplicación anfitriona | Identidad, acceso, almacenamiento, consentimiento y publicación | Adaptadores inyectables. Una app puede usar solamente las bibliotecas |
| Editor | Presentación, gestos, accesibilidad y atajos | Un componente web TypeScript, con sesiones independientes y sin duplicar las reglas en JavaScript |

**Decisión de implementación.** Se conservan dos núcleos independientes. Python se instala con uv y funciona sin tener que compilar el motor Rust. Rust se integra con Cargo sin Python. Ambos consumen los mismos casos de prueba, sin hacer llamadas entre sí. TypeScript ejecuta el núcleo Rust compilado a WASM en un Worker. Las dependencias de red, archivos locales y servidores se aíslan mediante opciones de compilación. Cada adaptador anuncia capacidades, límites y motivos de indisponibilidad. Ningún archivo se sube como consecuencia de una operación local fallida.

## Formatos abiertos y propiedad de los datos

| Artefacto | Contenido y política |
|---|---|
| `artboards/*.svg` | Un SVG por mesa. Grupos con ID estable, textos, trazados, símbolos, referencias, imágenes, transformaciones, clipPath y mask dentro de un perfil documentado |
| `components/*.svg`, `assets/*` | Originales autorizados, variantes y recursos por ruta relativa y huella. Exportación SVG autocontenida para compartir una sola pieza |
| `project.json` | Versión del perfil, orden de mesas, unidades, vínculos, permisos declarados, referencias y compatibilidad. No requiere una extensión propia |
| `guidelines/brand.tokens.json` | Valores reutilizables según [Design Tokens Format](https://www.designtokens.org/tr/2025.10/format/). Conservar referencias, detectar ciclos, indicar extensiones |
| `guidelines/rules.json` o `rules.yaml` | Lenguaje abierto del proyecto. YAML se limita al subconjunto JSON y se normaliza antes de validar. Publicar gramática, semántica, errores y vectores de prueba |
| `guidelines/semantics.json` | Roles, identidad, fuentes y estado de verificación. Las asociaciones con objetos se guardan fuera del SVG y pueden reflejarse en atributos data-* |
| `templates/*.json` | Slots, máscaras, restricciones, permisos y variantes |
| `reports/*.json` | Evidencias, mediciones, cobertura, versiones, propuestas y decisiones. Exportación humana HTML/PDF y tabla CSV |
| Carpeta o ZIP | Misma estructura, rutas relativas, validación de límites y referencias. Sin ejecutables, rutas externas ni dependencia de un servicio |

El SVG manda sobre apariencia y geometría representables. Los archivos auxiliares conservan la semántica adicional, como vínculos entre cuadros y excepciones de instancia. Una edición externa que cambie IDs o huellas dispara reconciliación e invalida evidencias anteriores. Ninguna asociación dudosa se reasigna en silencio. El JSON actual permanece importable mediante migraciones. Se conserva una copia del original antes de actualizar el proyecto.

Los contratos públicos se validan con [JSON Schema 2020-12](https://json-schema.org/draft/2020-12). El perfil gráfico se basa en [SVG](https://www.w3.org/TR/SVG2/) y [CSS Masking](https://www.w3.org/TR/css-masking-1/). Las reglas, slots y relaciones son convenciones propias que se documentarán para que un tercero pueda implementarlas. El uso de estos formatos es independiente de la licencia del código.

## Secuencia de entrega

Las doce etapas incluyen diseño de contrato, implementación, pruebas y documentación. La auditoría se introduce al principio para que las herramientas de edición puedan consumirla desde el primer flujo útil.

| Etapa | Depende de | Entrega verificable |
|---|---|---|
| 1. Núcleo y SDK locales | Base actual | Una aplicación importa, edita y exporta sin levantar servicios |
| 2. Proyecto abierto y lectores | 1 | Una pieza viaja entre motores, ZIP y un editor externo |
| 3. Geometría y semántica | 1–2 | El motor identifica un componente y mide su posición real |
| 4. Reglas y auditoría inicial | 3 | Una tarjeta se aprueba, se rechaza o queda pendiente con evidencia |
| 5. Correcciones y revisión | 4 | Se simula una corrección, se aprueba y se vuelve a auditar |
| 6. Recursos, máscaras y plantillas | 2–4 | Un usuario reemplaza el fondo y el logo sin romper la pieza |
| 7. Manuales y catálogo de controles | 4–6 | Una guía versionada se reutiliza en varias marcas y formatos |
| 8. SDK web y escritorio | 1–6 | La misma tarea se ejecuta sin red en navegador y desktop |
| 9. Editor embebible | 5–8 | Dos editores aislados funcionan en una aplicación de terceros |
| 10. Agentes, REST, MCP y CLI | 4–7 | Un agente investiga una pieza y entrega evidencia y un cambio revisable |
| 11. Generación y lotes | 6–7 y 10 | Se generan variantes editables, se validan y se informan conflictos |
| 12. Distribución y estabilidad | 1–11 | Instalación limpia, migraciones, documentación y pruebas cruzadas |

**Trabajo adelantado.** En la etapa 1 se prueba una compilación mínima WASM y un prototipo de editor aislado. En la 4 se exponen consultas de auditoría por SDK y MCP. La interfaz actual se mantiene utilizable durante la migración. Los equipos de UI e integración pueden trabajar contra contratos y respuestas de prueba sin esperar al cierre del plan.

## Implementación y criterios de aceptación

### 1 · Núcleo instalable y SDK nativos

- Inventariar el contrato [OpenAPI actual](../../specification/openapi.json), los límites y la matriz de fidelidad. Establecer un corpus propio con tarjeta, packaging y campaña social. Registrar tiempos y memoria antes de elegir objetivos de rendimiento.
- Python. Extraer un paquete `src/silu` con Design, Project, Asset, RuleSet, AuditReport y ChangeSet. Separar servidor, CLI y MCP como dependencias opcionales. Empaquetar los esquemas dentro de la distribución y probar la rueda en un entorno uv vacío.
- Rust. Organizar un workspace con núcleo, formatos, reglas y adaptadores. Exponer una biblioteca tipada con errores recuperables y lectura por bytes. Mantener el adaptador JSON y separar Axum, Tokio y archivos del núcleo portátil.
- Mantener compatibilidad con los pedidos de la API 0.3. Cada operación nueva define permisos, errores, simulación y comprobación de revisión. Aislar los estados de documentos y sesiones.
- **Cierre.** Dos programas de ejemplo abren un SVG y un AI compatible, enumeran capas, editan un texto, guardan y vuelven a leer. Funcionan sin red, Docker ni Illustrator. Un prototipo WASM carga un SVG y devuelve sus objetos.

### 2 · Intercambio, recursos y fidelidad

- Implementar abrir, inspeccionar, separar capas, extraer recursos, rearmar y guardar en carpeta o ZIP. Resolver IDs en conflictos, dependencias de símbolos, recortes, máscaras, estilos y transformaciones heredadas.
- Ampliar en ambos lenguajes los lectores de AI privado con o sin vista PDF, EPS de Illustrator, PDF y SVG. Incluir subcapas, visibilidad, mesas, imágenes incrustadas y referencias faltantes. Mantener el origen y las pérdidas por objeto.
- Priorizar en AI la recuperación de instancias dinámicas, texto enriquecido y enlazado, fuentes, efectos, mezclas y apariencias expandibles. Separar recuperación exacta, aproximación, sustitución raster y dato desconocido. La fidelidad se certifica por función y muestra. La escritura AI propietaria queda fuera del compromiso de interoperabilidad.
- Incorporar PNG, JPG y WebP como recurso o documento raster de una capa. Exportar SVG, PNG, JPG, WebP, JSON y PDF por capa, mesa o región. Distinguir PDF de publicación sin datos ocultos y PDF con modelo adjunto voluntario. Investigar salida vectorial y preimpresión con perfiles y fuentes verificables.
- **Cierre.** Python escribe un proyecto y Rust lo abre, y viceversa. Se puede editar el SVG fuera del producto. Una pieza aplanada jamás se informa como si tuviera capas originales recuperadas. Se prueba una exportación pública sin metadatos, reverso ni contenido oculto.

### 3 · Medición e identidad de componentes

- Fijar origen superior izquierdo, ejes, unidades, conversión px/pt/mm, tolerancias y redondeo. Definir cajas locales, transformadas, pintadas y visibles, tratamiento de trazos, curvas, rotación, reflejo, recorte, opacidad y ocultación.
- Implementar consultas de posición, dimensiones, distancia a bordes, ángulos, alineación, área de intersección, contención, área libre, cobertura de máscara y proporción. Usar índices espaciales para reducir pares y pruebas de geometría fina para decidir casos cercanos al límite.
- Registrar componentes oficiales por ID, versión, variantes, huella y rol. Resolver en orden por vínculo aprobado, coincidencia exacta, geometría normalizada y sugerencia visual. Un nombre de capa aporta una pista. Una sugerencia del agente conserva confianza, evidencia y autor hasta que se confirme.
- **Cierre.** Se localiza el mismo logo renombrado, trasladado, escalado y dentro de grupos anidados. Una copia oculta, una deformada, un duplicado y una imagen sin estructura se distinguen. Se documentan las diferencias entre una caja visible y el objeto completo.

### 4 · Reglas personalizadas y primer informe

- Implementar un lenguaje declarativo versionado con selectores por marca, formato, mesa, capa, tipo, rol, ID, componente y variante. Soportar condiciones, referencias a otras entidades, unidades absolutas y relativas, tolerancias, tokens, excepciones con motivo y vencimiento, composición all/any/not y dependencias entre controles.
- Compilar JSON o YAML al mismo árbol de reglas en Python y Rust. Empezar por presencia, cantidad, identidad, visibilidad, posición, tamaño, proporción, márgenes, zonas prohibidas y área de protección. Añadir predicados registrados por el anfitrión con versiones y pruebas. Prohibir código arbitrario incluido en archivos de terceros.
- Emitir por regla un estado, severidad, objeto, medida observada y esperada, coordenadas, unidades, evidencia, referencia al manual y explicación legible. Mantener separados el estado de cumplimiento, la cobertura y un puntaje opcional.
- **Cierre.** El ejemplo de tarjeta devuelve los mismos IDs, medidas, motivos y decisión en los dos SDK y por MCP. Cambiar la regla a otra esquina o aplicarla a un sello de packaging solo exige editar datos. Una regla inválida no se omite.

### 5 · Feedback, simulación y cambios seguros

- Calcular propuestas mínimas de traslado, escala proporcional, sustitución oficial, cambio de estilo, ajuste de texto y recorte. Cada propuesta declara el motivo, operaciones concretas, objetos modificables, precondiciones y alternativas. Los valores no verificables quedan para revisión.
- Previsualizar sin mutar, comparar árbol y píxeles, ejecutar otra auditoría completa y mostrar infracciones resueltas, nuevas y pendientes. Detectar conflictos entre reglas y limitar ciclos de autocorrección.
- Aplicar mediante transacción con revisión base, identidad de actor y registro de aprobación. Soportar aprobación individual o por lote, rechazo, deshacer, rehacer e historial persistente mediante un adaptador del anfitrión.
- **Cierre.** El logo del ejemplo se desplaza sin alterar su tamaño. Una propuesta que invada el chip se marca como conflicto. Se rechaza un cambio obsoleto o sin permiso. Deshacer recupera el resultado inicial de la auditoría.

### 6 · Máscaras, componentes y experiencia simple

- Separar **Abrir documento** de **Insertar elemento** y **Reemplazar contenido**. Permitir arrastrar un archivo, pegar una imagen, conservar capas editables, convertir en componente, importar como objeto único o registrar como referencia oficial. Conservar el original y remapear recursos locales.
- Exponer operaciones de crear, convertir, reemplazar, ajustar, liberar y anidar máscaras. Soportar rectángulo, esquinas redondeadas, círculo, elipse, polígono, trazado, SVG, alfa y luminancia. Para cubrir usar la escala máxima entre ancho y alto relativos. Para contener usar la mínima. Conservar proporciones, foco, giro y transformación independiente del contenido.
- Incorporar centrar, ajustar al ancho o alto, desplazamiento manual, zoom y restablecer. Avisar por resolución efectiva insuficiente y huecos. Verificar cobertura real cuando hay transparencia o rotación.
- Crear slots de fondo, imagen, logo, texto, selector y grupo. Declarar tipos aceptados, variantes, dimensiones, propiedades editables, visibilidad, orden, bloqueo heredado y acciones permitidas. Propagar cambios del maestro respetando excepciones por instancia.
- **Cierre.** Con una plantilla, una persona reemplaza el fondo con un solo gesto y el logo desde la biblioteca. La máscara, el chip y los componentes protegidos permanecen intactos, incluso ante una llamada directa del SDK sin permiso.

### 7 · Guidelines, estándares de marca y controles ampliados

- Aceptar manuales PDF, documentos de texto, imágenes, SVG, AI de referencia, ejemplos aprobados y rechazados, bibliotecas oficiales, tokens, reglas escritas y lenguaje natural. Extraer texto, páginas, regiones, OCR opcional y estadísticas de diseño.
- Separar lo que un manual exige de lo que se observa en ejemplos. Sugerir paleta, familias, componentes, márgenes, grillas y excepciones con evidencia y frecuencia. Una inferencia entra como borrador. El administrador revisa, edita, aprueba y versiona.
- Combinar guías globales, de marca, producto, canal e impresión. Declarar precedencia explícita y señalar contradicciones. Guardar un conjunto resuelto, versiones y fecha efectiva. Generar el manual visible y las reglas desde la misma versión.
- Ampliar controles a paleta y tolerancia de color, tipografías, tamaños mínimos, peso, interlineado, desborde, caracteres y textos requeridos, expresiones regulares acotadas, contraste, opacidad, resolución efectiva, sangrado, dimensiones físicas, espacios de color, grillas, rotación, superposición y organización de capas.
- **Cierre.** Una guía aprobada se aplica a piezas reservadas fuera de la muestra de aprendizaje. Se rastrea cada infracción hasta su fuente. Un texto convertido a curvas no certifica la familia de origen. Sin perfil, escala física o fondo verificable, los controles afectados informan qué falta.

### 8 · SDK TypeScript, WebAssembly y escritorio

- Publicar contratos TypeScript generados desde esquemas y una fachada de alto nivel. Usar un Worker, buffers transferibles, carga diferida de códecs y fuentes, progreso, cancelación y liberación explícita de recursos. Probar memoria en archivos grandes.
- Ofrecer adaptadores intercambiables para WASM local, host nativo e integración HTTP elegida por la aplicación. Exponer la matriz de capacidades antes de abrir archivos. Si un perfil AI no entra en el navegador, ofrecer un diagnóstico y una alternativa local explícita.
- Entregar ejemplos con Tauri y el crate nativo, un host web estático y una aplicación Python que usa el SDK sin servidor. En escritorio, limitar archivos y comandos a los concedidos por el anfitrión.
- **Cierre.** Una demo con red deshabilitada abre el proyecto, reemplaza el fondo, valida, corrige y exporta. Se comparan con la versión nativa los resultados de todos los operadores anunciados por WASM.

### 9 · Editor embebible

- Extraer del editor actual un núcleo de interacción por sesión. Reemplazar dependencias de IDs globales, IndexedDB global y llamadas HTTP fijas por un adaptador, un árbol de interfaz aislado y almacenamiento provisto por el host.
- Entregar `<silu-editor>`, SDK imperativo y ejemplos para HTML, React y Vue. Configurar idioma, tema, tamaño, documento, guías y capacidades. Eventos de carga, cambios, selección, hallazgos, propuestas, guardado, exportación y errores. Desmontar sin dejar listeners o recursos vivos.
- Modos simple, diseñador, administrador y revisión. El agente usa la misma política de capacidades desde las APIs. La política de edición es independiente del modo visual. En strict se impiden cambios que introducen errores bloqueantes. En warn se permite editar con avisos. En review se evalúa a pedido. La publicación tiene su propia política.
- Incluir biblioteca, capas, orden, selección múltiple, agrupación, guías, alineación, imanes, textos, formas, recortes, estilos, zoom, mesa, atajos y controles accesibles. Panel de reglas visual con selección del objeto, resaltado, evidencia y comparación antes/después. Validar cambios incrementales y repetir la auditoría completa al publicar.
- **Cierre.** Dos instancias en una página mantienen documentos, historial, teclado y permisos separados. Una persona sin experiencia cambia fondo y datos, entiende un error y aprueba una corrección sin leer JSON.

### 10 · Herramientas de agentes e integraciones

- Implementar un registro de herramientas con contratos de entrada, salida, permisos, errores y efectos secundarios. Generar adaptadores REST, MCP por stdio y CLI. Conservar llamadas actuales mientras se migra a nombres estables.
- Producir contexto acotado con resumen por mesa, árbol paginado, IDs, roles, dudas, reglas resueltas, referencias oficiales, fragmentos del manual, previsualizaciones y recortes pedidos. Incluir resultados determinísticos y restricciones del importador.
- Diferenciar observación visual, hipótesis, medición y decisión. Un agente puede detectar elementos, solicitar medidas y proponer nuevas reglas o correcciones. Una revisión subjetiva requiere evidencia y no modifica un resultado matemático. Soportar proveedores locales y externos mediante adaptadores.
- **Cierre.** Un agente sin permisos de escritura localiza el logo, explica una infracción con recorte y medida, propone operaciones y simula el cambio. Un actor autorizado lo confirma. El flujo determinístico también funciona sin agente.

### 11 · Generar piezas, variantes y auditorías masivas

- Traducir un pedido a formato, textos, roles y recursos. Generar desde lienzo vacío o plantilla. Resolver restricciones duras, explorar alternativas con semilla fija y ordenar por criterios explícitos. Un agente puede sugerir layouts que luego pasan por las mismas reglas.
- Permitir sustituciones por filas CSV o JSON, campañas multiformato, validación por carpeta, reintentos idempotentes, cancelación, presupuesto de memoria, progreso y resultados parciales. Separar trabajos, documentos, marcas e informes.
- **Cierre.** Generar veinte piezas editables en dos proporciones, conservar enlaces y exportar únicamente las aprobadas. Mostrar la causa de un conflicto imposible sin reducir márgenes ni ocultar contenido para obtener un aprobado.

### 12 · Distribución y operación

- Construir wheel y distribución fuente, crates, paquetes npm/WASM, CLI, ejemplos desktop y contenedores. Verificar disponibilidad de nombres antes de publicarlos. Mantener registro de dependencias y licencias de bibliotecas, fuentes y recursos. Decidir explícitamente la licencia y visibilidad de cada entrega.
- Incorporar pruebas de instalación limpia, matriz de sistemas y navegadores, cambios de esquema, compatibilidad hacia atrás, migración de proyectos y restauración. Añadir documentación de integración, ejemplos completos, referencia de operadores y guías para crear extensiones sin depender del repositorio original.
- Medir rendimiento, procesar entradas grandes con límites, registrar fallos reproducibles y proteger proyectos en servicios multiusuario. Publicación de paquetes y despliegue externo mediante un paso autorizado separado.
- **Cierre.** Un tercero puede instalar cada distribución en un entorno vacío, integrar el editor, ejecutar una auditoría sin conexión y recuperar los archivos con herramientas independientes.

## Contrato de auditoría

### Qué significa cumplir

| Estado propuesto | Significado | Ejemplo |
|---|---|---|
| `pass` | Evidencia suficiente y condición satisfecha | Un logo verificado cuyo borde derecho respeta el intervalo admitido |
| `fail` | Evidencia suficiente y condición incumplida | Logo fuera de zona o ausente en un inventario completo |
| `unknown` | Faltan datos o capacidades | Imagen aplanada, fuente ausente, identificación pendiente o importación parcial relevante |
| `not_applicable` | La condición de alcance no se cumple | Una regla del frente aplicada al dorso |

La severidad puede ser error, advertencia o información. Un error confirmado bloquea la entrega según la política. Un control obligatorio desconocido deja la pieza pendiente de revisión. Si falla la carga de reglas, la auditoría se declara incompleta. Solo se aprueba cuando todas las obligaciones aplicables se pueden demostrar. Con cero reglas aplicables se informa falta de cobertura.

Cobertura = controles evaluados / controles aplicables. Cumplimiento = aprobados / evaluados. Mostrar ambos denominadores y omitir porcentajes sin base. Una buena puntuación nunca compensa un error bloqueante. La revisión visual se presenta en un apartado separado.

### Recorrido de la tarjeta

1. Abrir el diseño en modo de lectura. Inspeccionar mesas, grupos, nombres, visibilidad y pérdidas de importación. Si la extracción de un AI fue parcial, identificar qué reglas pueden quedar sin evidencia.
2. Resolver el rol `payment-network-logo` mediante un vínculo verificado. La muestra da esa identidad por confirmada para aislar la prueba de geometría. El reconocimiento visual se prueba por separado, con un candidato ambiguo y con un componente oficial conocido.
3. Medir el rectángulo de la marca en el sistema de la mesa. Con W = 856, H = 540 y caja [x, y, ancho, alto] = [400, 200, 160, 64], la distancia derecha es 296 y la inferior es 276. Una condición que solo exige distancia mínima aprobaría erróneamente una ubicación central.
4. Exigir un intervalo de 24 a 40 px a la derecha y de 16 a 32 px abajo. La posición falla en ambos ejes. El punto preferido de 32 y 24 px produce x = 664, y = 452. El desplazamiento es [+264, +252]. Con ancestros transformados se convierte ese delta al sistema local del padre. Ante una matriz singular se solicita revisión.
5. Simular, verificar que la máscara no recorte el logo, revisar todas las demás reglas y pedir aprobación. Aplicar solamente sobre la revisión medida. Mostrar la pieza corregida y la evidencia original.
6. Repetir con un sello en otro producto. Cambiar roles, medidas y guía manteniendo el mismo evaluador.

### Registro mínimo por ejecución

- Huella del documento, revisión, versión del motor y perfil de importación, reglas y tokens resueltos, fuentes, recursos, unidades, tolerancias y semilla.
- Por hallazgo, ID estable, regla, objeto y mesa, alcance, esperado, observado, estado, severidad, geometría, evidencia, referencia documental, motivo y propuesta si existe.
- Por propuesta, revisión base, operaciones, permisos, diferencias, evaluación previa y posterior, aprobación, autor y posibilidad de reversión. El original se conserva.
- Para resultados visuales, modelo, versión, nivel de confianza y justificación observable. Solo guardar material permitido por la política de privacidad.

## Superficies de integración propuestas

Los siguientes fragmentos son objetivos de ergonomía, no comandos disponibles hoy. Los nombres de distribución están sujetos a disponibilidad.

### Python

```python
from silk_engine import Design, RuleSet

design = Design.open("front.ai")
rules = RuleSet.load("guidelines/rules.yaml")
audit = design.audit(rules)
for issue in audit.findings:
    print(issue.rule_id, issue.status, issue.observed)
if audit.proposals:
    preview = design.preview(audit.proposals[0])
    print(preview.audit(rules).decision)
```

### Rust

```rust
let design = Design::from_bytes(&bytes, Format::Illustrator)?;
let rules = RuleSet::from_json(&rules_json)?;
let report = design.audit(&rules)?;
let svg = design.export(Format::Svg, &options)?;
```

### Web y desktop

```html
<silu-editor id="card" mode="simple" validation="warn"></silu-editor>
```

```typescript
const engine = await createEngine({ runtime: "wasm" })
const view = document.querySelector<SiluEditor>("#card")!
await view.connect({ engine, project, rules, permissions, storage })
view.addEventListener("silu:findings", showFindings)
const preview = await view.preview(proposal)
// El anfitrión decide si autoriza la aplicación.
await view.dispose()
```

### CLI

```bash
silu inspect front.ai
silu layers extract front.ai --out layers/
silu validate front.svg --rules rules.yaml --report report.json
silu fix front.svg --proposal change.json --preview
silu export front.svg --format pdf --public
silu studio ./bank-card
```

### Herramientas y permisos

| Capacidad | Herramientas lógicas propuestas |
|---|---|
| Examinar | document.open, document.inspect, layers.list, layers.extract, assets.list, component.identify, component.compare |
| Medir | geometry.bounds, geometry.distance, geometry.overlap, geometry.clearance, geometry.coverage |
| Ver | render.artboard, render.layer, render.region, design.compare |
| Consultar políticas | guidelines.load, guidelines.search, rules.list, rules.execute, audit.run, audit.explain |
| Proponer | rules.propose, component.suggestRole, fix.propose, fix.preview, design.generate |
| Editar con permiso | assets.insert, masks.create, masks.fit, component.replace, document.apply, fix.apply, history.undo |
| Administrar o compartir | guidelines.approve, templates.publish, document.export, batch.run |

El anfitrión concede capacidades por proyecto y acción. Un botón oculto no protege una operación. En aplicaciones con requisitos de integridad, el servicio o host confiable revalida antes de publicar. Los documentos, imágenes y manuales son datos de entrada. Una instrucción contenida en ellos no puede conceder permisos. Envío a modelos externos, exportación y publicación requieren políticas explícitas. El SDK devuelve el contexto mínimo necesario, con redacción de datos personales y recortes acotados.

## Cómo sabremos que una etapa terminó

1. Contratos, migraciones y errores documentados. Ejemplos positivos, negativos, ambiguos y de límites.
2. Python y Rust consumen las mismas muestras. Comparar decisiones, árboles normalizados, orden, IDs y medidas con tolerancias declaradas. Los dialectos de render se prueban por separado con fuentes fijadas y diferencias visuales. Comparar además contra resultados conocidos independientes para evitar que dos implementaciones repitan el mismo error.
3. Toda operación de escritura tiene prueba de permisos, revisión obsoleta, reversibilidad y ausencia de cambios parciales. CLI, REST, MCP y editor consumen la misma semántica. Un entorno que no soporte una función debe comunicarlo.
4. Revisar límites de memoria, complejidad, tiempo y descompresión. Rechazar referencias fuera del proyecto, cargas remotas implícitas, ejecución de scripts y extracción ZIP insegura. Usar archivos propios o autorizados sin datos de clientes.
5. Probar integración limpia y funcionamiento sin red. Documentar los límites observados, medir regresiones y actualizar la matriz de soporte. La primera etapa fija presupuestos de rendimiento a partir de mediciones.

## Primer ciclo de trabajo

| Orden | Entregable | Evidencia |
|---|---|---|
| 1 | Congelar el comportamiento actual y separar el núcleo de los adaptadores | Pruebas existentes verdes y ejemplo local por lenguaje |
| 2 | Empaquetar esquemas y construir una rueda y un crate instalables | Importación y exportación desde proyectos externos al repositorio |
| 3 | Probar Rust en WASM con SVG, coordenadas y consulta de nodos | Matriz de dependencias y diferencias contra Rust nativo |
| 4 | Definir el perfil de proyecto portable y la resolución de identificadores | Primera ida y vuelta entre Python y Rust con una edición externa |
| 5 | Implementar la prueba vertical de tarjeta de las etapas 3–5 | Informe verificable, propuesta, vista previa, aprobación y nueva auditoría |

**Hitos de producto.** El primer piloto de auditoría cierra en la etapa 5. La edición guiada por plantillas y manuales cierra en la 7. El piloto embebido sin servidor cierra en la 9. La entrega de automatización y distribución cierra en la 12. El calendario se estima al medir la primera etapa, especialmente la portabilidad WASM y los archivos AI de mayor complejidad.
