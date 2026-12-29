# Qué resuelve Silk y cómo evaluar si te sirve

Silk aporta más cuando una organización repite la misma revisión sobre muchas piezas. La pregunta central es qué decisión se puede tomar con evidencia verificable. El editor permite corregir el archivo dentro del sistema que ya gestiona el trabajo.

| Necesidad | Instalación mínima | Cuándo alcanza |
|---|---|---|
| Validar archivos al recibirlos | SDK Python o Rust | El sistema ya tiene carga de archivos y una cola de revisión. |
| Que el usuario pueda corregir la pieza | Silk Studio con WASM | El usuario necesita editar, deshacer y comparar en el navegador. |
| Guardar y publicar en una plataforma | Studio + SDK en el servidor | Hay permisos, varios usuarios, historial o una aprobación formal. |
| Automatizar muchas piezas | SDK o CLI | Las entradas, las reglas y los cambios están definidos. |
| Explicar errores con lenguaje natural | SDK + agente del anfitrión | Se necesita interpretar evidencia, ordenar alternativas o pedir aclaraciones. |

[Instalación](PAQUETES.md) · [Recorrido FastAPI](STUDIO_FASTAPI.md) · [Estado comprobado](ESTADO.md)

## Caso completo. Tarjetas y marcas de pago

Un emisor quiere evitar que una tarjeta llegue a producción con el logo equivocado, oculto o en una esquina incorrecta. La [tarjeta ficticia](planning/tarjeta/) usa una marca de ejemplo. Las medidas son ilustrativas. Para una tarjeta real us? las reglas vigentes del emisor y de la red de pagos.

1. **Entrada.** Guardá el original y la revisión. Importá el diseño y revisá las pérdidas. Si solo llega una imagen plana, la posición de los píxeles no identifica las capas originales.
2. **Identidad.** Un responsable vincula el grupo gráfico con el rol de marca y la versión del componente permitido. La palabra «logo» en el nombre de la capa no alcanza.
3. **Reglas.** La [política](planning/tarjeta/rules.json) exige una marca, identidad válida, visibilidad, ancho de 150 a 170 px, distancia de 24 a 40 px a la derecha y 16 a 32 px abajo, y separación del chip. Una distancia mínima sin máximo admitiría marcas en el centro.
4. **Evidencia.** El grupo mide 160 × 64 px. Está a 296 px de la derecha y a 276 px del borde inferior. El hallazgo es `position/group42`.
5. **Corrección.** Simulá mover el grupo de (400, 200) a (664, 452). Queda a 32 y 24 px de los bordes. Compará la vista previa, volvé a ejecutar las seis reglas y pedí confirmación antes de persistir.
6. **Salida.** Registrá versión, actor, reglas, mediciones e informe. Si hay edición concurrente, descartá la simulación anterior y volvé a calcularla.

Desde la raíz del repo, con el wheel del motor instalado en el entorno activo, podés repetir el cálculo sin editor ni proveedor de IA.

```python
import json
from pathlib import Path
from silk_engine import Design

base = Path("docs/planning/tarjeta")
card = Design.open(base / "front.svg")
rules = json.loads((base / "rules.json").read_bytes())
roles = json.loads((base / "semantics.json").read_bytes())
report = card.audit(rules, semantics=roles)
assert report["decision"] == "blocked"
change = next(p for p in report["proposals"] if p["id"] == "position/group42")
trial = card.review(rules, [change["id"]], base_revision=card.revision, semantics=roles)
assert trial["after"]["decision"] == "approved"
assert card.revision == 0
```

La simulación conserva el original. Para aplicar y publicar con actores separados seguí [Permisos](PERMISOS.md).

## Catálogo de flujos

Cada fila describe una intervención concreta. Las aplicaciones son ejemplos de integración. La cobertura técnica se limita a los formatos, operadores y condiciones del enlace correspondiente.

### Ingesta y preparación

| Caso y usuario | Entrada y acción | Resultado útil y límite |
|---|---|---|
| Agencia que recibe originales de Illustrator | Inspeccionar un AI con el [lector nativo](../AI-NATIVO.md) y revisar sus capas, textos, símbolos, mesas y recursos. | Inventario editable en el perfil reconocido. Derivar si faltan datos privados, fuentes o efectos. No se garantiza reconstrucción completa ni escritura nativa AI. |
| Gestor de activos digitales | Abrir SVG, PDF o proyecto con el [SDK](SDK.md), separar una capa o recortar una región. | Miniatura, componente o exportación por mesa. Una representación aplanada puede carecer de objetos editables. |
| Migración de proyectos | Conservar originales, importar, guardar ZIP y volver a abrir en otro SDK. | Proyecto portable con recursos y metadatos. Verificar el [intercambio](../conformance/portable_project.py) y las pérdidas antes de retirar el original. |
| Equipo de marca sin guía estructurada | Extraer paleta, fuentes y márgenes desde el [editor](EDITOR.md). | Borrador de estilo versionable. El diseño de partida también puede contener errores. |
| Equipo que recibe un manual | Cargar evidencia, resolver conflictos y confirmar reglas con [Manuales](MANUALES.md). | Política trazable a sus fuentes. Hace falta validar medidas ambiguas, excepciones y OCR externo. |
| Biblioteca de componentes | Confirmar roles y versiones autorizadas con el [registro de componentes](CONTROLES.md). | Distinguir el activo aprobado de una copia por nombre. Revisar los vínculos cuando cambia la pieza. |

### Control de calidad y corrección

| Caso y usuario | Entrada y acción | Resultado útil y límite |
|---|---|---|
| Portal de proveedores | Auditar al subir el archivo con [FastAPI](FASTAPI.md). | Devolver estado y hallazgos sin abrir el editor. Un HTTP 200 confirma procesamiento, incluso con diseño bloqueado. |
| Packaging | Validar presencia del sello, tamaño en mm, distancia entre elementos, zona permitida y sangrado según [Controles](CONTROLES.md). | Detectar omisiones y colisiones. Verificar las medidas físicas y los contornos soportados. |
| Comercio electrónico | Sustituir foto de fondo, encuadrar dentro de máscara y comprobar cobertura. | Propuesta de ajuste y [comparativa visual](../examples/corrections/). Las transparencias se muestrean. |
| Co-branding | Probar distintos logos y fondos autorizados y comparar el cambio conjunto. | Seleccionar una variante, aplicar en una revisión y deshacer. La aprobación de un activo debe venir del catálogo. |
| Localización | Verificar texto obligatorio, patrones, caracteres, familia, tamaño y desborde. | Detectar textos ausentes o fuera de límites. Texto convertido a curvas o sin métricas puede quedar pendiente. |
| Calidad visual | Controlar paleta, espacio de color y contraste sobre un fondo declarado. | Señalar valores fuera de tolerancia. El cálculo sobre rellenos sólidos no certifica accesibilidad de toda la pieza. |
| Diseño con zonas de exclusión | Medir [distancias por contorno](CONTROLES.md#medir-por-contorno) y comparar alineación. | Distinguir cajas superpuestas de polígonos separados. Curvas o máscaras complejas pueden impedir una decisión. |
| Imprenta | Revisar resolución efectiva, sangrado y perfil admitido antes de [exportar PDF](IMPRESION.md). | Informe de preparación y salida compatible con el perfil probado. Requiere pruebas de imprenta y revisión de color. |
| Control personalizado | Describir selectores, unidades, alcances y tolerancias en JSON o YAML con los [37 operadores](CONTROLES.md#operadores). | Repetir la misma prueba por versión. Para una medición nueva implementá un control en el anfitrión o ampliá el contrato y sus pruebas. |

### Edición, generación e integración

| Caso y usuario | Entrada y acción | Resultado útil y límite |
|---|---|---|
| Operador sin herramientas de diseño | Abrir [Studio](EDITOR.md), insertar logo o imagen, usar una máscara y editar un grupo completo. | Ajustar escala, giro, posición y alineación sin mover cada trazado. Proteger elementos fijos mediante permisos. |
| Creación de una pieza nueva | Partir de mesa vacía o plantilla, elegir componentes y estilo y preparar variantes. | Documentos editables sujetos a auditoría. Para medir texto en WASM puede hacer falta cargar una fuente autorizada. |
| Marketing multiformato | Explorar posiciones y revisar miniaturas con [Campañas](CAMPAÑAS.md). | Elegir entre alternativas que pasan las reglas. El algoritmo no determina cuál comunica mejor. |
| Personalización masiva | Combinar CSV o JSON con los campos editables de una plantilla. | Generar piezas por fila, aislar errores y reanudar. Verificar textos largos y datos sensibles antes de distribuir. |
| Control por lotes | Ejecutar [audit_folder.py](../tools/audit_folder.py) contra una carpeta y una política. | Informes repetibles para una cola interna. Compartir vínculos solo si siguen confirmados en cada documento. |
| Aplicación web con varios equipos | [Embeber Studio](STUDIO_FASTAPI.md), guardar con control de versión y auditar de nuevo en el servidor. | Resolver conflictos sin perder cambios. El ejemplo en memoria requiere persistencia real para producción. |
| Software local de escritorio | Integrar el SDK Rust o ejecutar la [app Tauri](../examples/desktop/). | Editar sin servidor remoto. Verificar instalación, fuentes y firma por plataforma. |
| Asistente de revisión | Entregar al [agente](AGENTES.md) hallazgos, recorte, reglas y propuestas. | Explicar la desviación y simular alternativas. El proveedor, el envío de datos y la autorización pertenecen a la app. |
| Responsable de aprobación | Separar revisor y aprobador en [Workspace](PERMISOS.md), conservar motivo de rechazo y registrar la decisión. | Historial por actor y revisión. Revalidar cuando cambien documento, política o activos. |
| Distribución multicanal | Exportar PNG, JPEG, WebP, SVG o PDF según destino y guardar el proyecto editable. | Entrega final y fuente recuperable. Revisar fuentes, cobertura y pérdidas por formato. |

## Qué hacer con el veredicto

- **blocked**. Mostrá el objeto, la medida observada y el rango permitido. Ofrecé una propuesta si existe.
- **review**. Solicitá los datos faltantes o evaluación humana. El endpoint de ejemplo devuelve también **needs_review** cuando no tiene roles confirmados.
- **approved**. Pasaron las condiciones requeridas evaluables según esa política. Comprobá además los permisos y la vigencia de la revisión antes de publicar.

Un control excluido puede figurar como **not_applicable**. Informá la cobertura junto con el resultado para evitar interpretar una regla omitida como una prueba superada.

## Cómo medir si vale la pena

Elegí un caso repetitivo y tomá una muestra histórica con piezas aceptadas, rechazadas y ambiguas. Separá los ejemplos usados para escribir reglas de los usados para evaluarlas. Compará contra una revisión humana independiente antes de automatizar decisiones.

| Pregunta | Indicador |
|---|---|
| ¿Evita trabajo manual? | Minutos de revisión y corrección por pieza, incluida la verificación final. |
| ¿Deja pasar errores? | Piezas aprobadas por el motor que un revisor rechaza, sobre todas las aprobadas por el motor. |
| ¿Genera retrabajo? | Bloqueos incorrectos sobre el total bloqueado y motivos de rechazo de propuestas. |
| ¿Cuánto puede resolver? | Casos pendientes, cobertura por regla y pérdidas por formato. |
| ¿Compensa mantenerlo? | Horas ahorradas al mes por costo horario, menos integración, operación y mantenimiento de reglas. |

Empezá en modo informativo. Acordá umbrales con los responsables y automatizá solo los controles que hayan mostrado evidencia suficiente. Si el volumen es bajo, el criterio es principalmente estético o la app solo necesita recortar fotos, el costo de mantener el motor y las reglas puede superar el beneficio.
