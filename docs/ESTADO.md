# Silk y Silk Studio · Estado de la versión 0.4 de desarrollo

La versión permite un piloto local y una [integración con FastAPI](FASTAPI.md). Para desplegarla como servicio multiusuario el anfitrión debe resolver identidad, permisos, almacenamiento, aislamiento y límites de carga. Probá los archivos y las guías de tu organización antes de habilitar publicación automática.

Esta matriz distingue recorridos probados y límites de uso. El [plan completo](planning/SILK.md) conserva los criterios originales. Los nombres ejecutables y contratos vigentes están en las guías de esta versión.

| Etapa | Implementación y evidencia | Alcance |
|---|---|---|
| 1. Núcleo | [Ejemplos](../examples/sdk) de Python y Rust, instalación de wheel y crate, capas, texto y revisiones | Bibliotecas locales independientes |
| 2. Formatos | [ZIP cruzado](../conformance/portable_project.py), [raster, recorte y PDF público](../conformance/raster.py) | [AI parcial](../ILLUSTRATOR.md), PDF rasterizado y [perfil vectorial](IMPRESION.md) con sangrado y canales CMYK |
| 3. Identidad | [Medición y asociaciones](../conformance/controls.py), roles, huellas de componentes e [índice espacial](../conformance/geometry.py) | La forma visual por sí sola no acredita la marca |
| 4. Auditoría | [Guías y reglas](CONTROLES.md), seis reglas de tarjeta, variantes y ejemplo YAML de packaging | [Explicaciones y sugerencias](CONTROLES.md#cómo-leer-un-resultado) para los 37 controles dentro del perfil medible |
| 5. Correcciones | [Prueba HTTP](../conformance/http_review.py) de vista previa, conflictos, aprobación y nueva auditoría | [Aceptación y rechazo](PERMISOS.md) por actor. [Alternativas, encuadre y lotes](../conformance/corrections.py) con [historial SQLite](../conformance/review_store.py) |
| 6. Edición | [Controles](../conformance/controls.py) de encuadre, sustitución, plantillas y protección | La cobertura de transparencia se muestrea |
| 7. Manuales | [Manuales, ejemplos y aprobación](MANUALES.md), [resolución de conflictos](../conformance/workflows.py) y tokens | El OCR y la confirmación editorial dependen del anfitrión |
| 8. Plataformas | [Worker y WASM](../web/scripts/test.mjs), [Tauri](../examples/desktop) | Chrome, Firefox y WebKit de Playwright en Windows. [Repetir pruebas](OPERACION.md#matriz-de-navegadores). [37 operadores comparados](../web/scripts/parity.mjs) sobre un documento. Las fuentes dependen del anfitrión |
| 9. Editor | [Dos instancias](../web/scripts/editor-test.mjs), permisos, revisión e historial | Interfaz en español, integración React y Vue de ejemplo |
| 10. Agentes | [Dos revisores restringidos y CLI](../conformance/agent_review.py), REST y MCP | [Permisos y resumen numérico](PERMISOS.md). El anfitrión conecta el proveedor |
| 11. Lotes | [Veinte resultados editables](../conformance/workflows.py) y filas inválidas aisladas | [Búsqueda de ubicaciones y reanudación](CAMPAÑAS.md) en plantillas de una mesa. [Prueba de restricciones](../conformance/layout.py) |
| 12. Entrega | [Compilación y pruebas](OPERACION.md), [migración y recuperación](SDK.md#migrar-y-recuperar-una-pieza), paquetes privados y flujo manual de CI | Sin publicación en registros, firma de ejecutables ni certificación multiplataforma |

## Interpretación de la evidencia

En la tarjeta ficticia el grupo `group42` ocupa inicialmente [400, 200, 160, 64] px. La nueva posición es [664, 452] px. Se conservan tamaño e identidad y pasan los seis controles. La guía ilustra una política de ejemplo. Para evaluar una tarjeta real hacen falta el componente aprobado, las medidas oficiales aplicables y su versión.

![Vista previa de la corrección en Chrome](images/card-preview.png)

El [recorrido HTTP](../tools/check-live.ps1) incluye AI con página PDF vacía y bloques privados DEFLATE y Zstandard, tipografía, marcos enlazados, símbolos y apariencias. Los casos de AI cubren muestras seleccionadas.

Las pruebas locales incluyeron 47 escenarios base, 50 de SVG y 29 avanzados contra ambos servicios. Las pruebas de lote, archivos, agentes y navegador son adicionales. [Pruebas de autorización](../conformance/workspace.py) y [publicación desde el editor](../web/scripts/permissions-test.mjs) cubren conflictos de revisión, roles y acciones concurrentes. Los casos de rechazo intencionado suman errores en las métricas del servidor. Estos resultados corresponden al entorno local. El flujo remoto de CI queda disponible para ejecución manual.

## Límites de fidelidad

El lector recupera registros compatibles de AI, incluidas muestras con textos enlazados, símbolos y apariencia. No garantiza equivalencia con Illustrator en composiciones tipográficas, efectos propietarios ni archivos sin datos interpretables. Conservá el original. La impresión profesional requiere validar perfiles, separaciones y fuentes en un flujo de preimpresión independiente.

Las medidas entre objetos usan por defecto cajas alineadas a los ejes. El perfil opcional [por contorno](CONTROLES.md#medir-por-contorno) calcula distancia e intersección de polígonos simples. Ante trazos, máscaras o solapamientos complejos pueden resultar conservadoras. Revisá el objeto real antes de tomar una decisión de impresión. No hay reconocimiento visual universal ni garantía de descubrir todos los errores posibles de un manual. Cada aprobación queda limitada a reglas aplicables, evidencia y versión.
