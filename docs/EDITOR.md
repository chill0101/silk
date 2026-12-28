# Silk Studio · Editor embebible

[Montar Silk Studio en FastAPI con autoguardado, revisión en Python y control de versiones](STUDIO_FASTAPI.md).

[Crear una guía desde una tarjeta y un manual](MANUALES.md#probar-con-una-tarjeta).

Para usarlo ahora abrí la [demo](http://127.0.0.1:8030/) o el [editor con API](http://127.0.0.1:8010/). La [guía de compilación](OPERACION.md) explica cómo iniciarlos. Para una prueba con dos instancias usá [esta página](http://127.0.0.1:8030/?two).

Con un objeto seleccionado y reglas cargadas en una pieza de una mesa, abrí **Controles → Explorar posiciones**. El editor compara miniaturas y permite aplicar una posición aprobada. [Ejemplo de uso y límites](CAMPAÑAS.md).

## Guía de marca

En **Reglas del diseño** revisá qué controles están cargados. Para comprobar que un logo está abajo a la derecha necesitás una regla de posición y el logo identificado en la pieza. Podés cargar reglas en JSON o trabajar desde un manual.

![Reglas de la tarjeta](images/guia-reglas.png)

En **Estilo visual** elegí **Extraer guía**. Revisá la paleta, las tipografías y el margen estimado antes de aprobarlos. La extracción parte del diseño actual, que puede tener errores. La posición observada del logo por sí sola no establece dónde debería ir.

![Borrador de estilo visual](images/guia-estilo.png)

**Aprobar guía** guarda una versión que podés usar con **Validar diseño**. Si editás los valores, la versión aprobada se conserva hasta que apruebes la siguiente. **Descargar guía JSON** incluye los cambios pendientes como borrador. Este archivo de estilo y las reglas del diseño se revisan por separado.

Para generar variantes en el navegador, cargá la fuente local TTF u OTF si el motor la solicita. Se usa durante la sesión. La vista previa puede usar fuentes disponibles en el navegador aunque el motor todavía necesite el archivo para medir el texto.

Las [pruebas web de la guía](../web/scripts/guide-test.mjs) cubren versiones, descarga y tamaños de pantalla. Las [pruebas del editor](../conformance/studio.cjs) verifican el flujo con las API de Python y Rust.

## Encontrar y revisar una pieza

En **Capas**, buscá por nombre, texto, identificador o etiqueta del rol confirmado. Enter sobre un resultado selecciona el objeto. Escape dentro del buscador limpia el filtro. Los nombres visibles de los roles conservan los identificadores originales del archivo.

Con una guía activa y revisión automática, el primer error aparece bajo las capas si hay espacio. Para la tarjeta, la tabla muestra los márgenes actuales y permitidos. **Comparar cambio** abre la simulación cuando el motor tiene una propuesta. **Revisar diseño** abre el informe completo y muestra primero los errores y los controles sin verificar.

En pantallas de hasta 980 px, abrí **Capas** o **Propiedades** desde la barra inferior. Cerrá la bandeja con la cruz para recuperar el alto completo del lienzo. La [prueba de interfaz](../web/scripts/studio-ui-test.mjs) cubre búsqueda, aplicación, deshacer y cambios de tamaño.

## Mover un logo entero

En **Conjunto**, arrastrá desde cualquier letra o desde el fondo del logo. El editor prioriza un rol confirmado, un marco, el grupo exterior o la capa contenedora del trazado. Si hay varias piezas en la misma capa podés seleccionar la que te interesa desde **Capas**. Para editar un detalle hacé doble clic, Ctrl + clic (Cmd en Mac) o elegí **Elemento**. En modo simple el contenido de un marco se mueve con su máscara.

Usá Shift + clic para sumar o quitar objetos. Soltá Shift y arrastrá uno de los seleccionados para moverlos juntos. Si tienen el mismo padre, **Agrupar selección** crea un grupo permanente. La selección múltiple se expone en `session.snapshot().selection`. El movimiento se valida y se deshace en una sola operación. Con un descendiente bloqueado el conjunto permanece en su lugar.

Las flechas desplazan una unidad del documento y Shift + flecha desplaza diez. Escape cancela el arrastre o limpia la selección. [Prueba del editor](../web/scripts/move-test.mjs).

## Transformar desde el lienzo

- Arrastrá desde una zona vacía, desde el margen exterior o desde un fondo que cubra la mesa para seleccionar los objetos que toca el rectángulo. Shift suma a la selección. Para mover el fondo seleccionalo primero desde Capas.
- Arrastrá una esquina para cambiar ambas dimensiones o un tirador lateral para cambiar una. Shift mantiene las proporciones y Alt toma el centro como referencia. Durante el gesto se muestran las dimensiones en unidades del documento.
- Girá con el control circular superior. Shift ajusta el giro en pasos de 15°. Una selección múltiple gira alrededor del centro común.
- Al mover, las guías rosas ajustan los centros y bordes a menos de cinco píxeles en pantalla. Con la grilla activa se prioriza su ajuste. Alt suspende ambos imanes.
- Escape cancela el gesto. La edición se confirma al soltar y se puede deshacer en un paso. Los marcos de selección se basan en las cajas SVG del navegador. La auditoría usa las medidas del motor.

[Pruebas de gestos](../web/scripts/gestures-test.mjs).

## Aprobar correcciones juntas

En **Controles → Probar cambios de logo y fondo** se abre una pieza local de ejemplo. Elegí **Probar warm** para inspeccionar una alternativa. Para corregir el conjunto, marcá **Incluir warm en el lote** e **Incluir photo en el lote**. Se puede elegir una variante por objeto y hasta 64 objetos. **Comparar lote** muestra los resultados por mesa y las propiedades modificadas. **Comparar píxeles** genera un mapa a 512 px de ancho en el motor activo. Un error de render estricto se informa en esa vista. Las fuentes locales pueden cambiar el resultado.

**Aprobar y aplicar** usa una sola revisión. **Deshacer** recupera el estado previo del lote en modo de advertencia. En modo estricto se conservan las restricciones sobre infracciones nuevas. `silu-approval` incluye `changes` en correcciones generadas por el auditor. Para rechazar con motivo usá la propuesta individual y el callback `reject`.

![Revisión de lote](images/corrections.png)

## Integrar en una página

Serví `web/dist` completo desde el mismo origen, con MIME `application/wasm` para el binario. Conservá la estructura relativa de scripts, Worker, estudio y WASM. Evitá `file://`. El paquete npm privado también contiene esa carpeta. Con un empaquetador que transforma URLs, copiá dist como archivos estáticos.

```html
<div id="editor" style="height:85vh"></div>
<script type="module">
import {Silk} from '/dist/index.js'
import {mount} from '/dist/editor.js'
import card from '/dist/example.js'
const sdk = new Silk()
const doc = await sdk.open(card.svg, 'svg')
const editor = mount(document.querySelector('#editor'), {
  engine: sdk.engine, mode: 'designer', theme: 'light', policy: 'warn',
  initial: {name:'Frente', doc, rules:card.rules, semantics:card.semantics, index:0, sel:null},
  save: async state => localStorage.setItem('mi-demo', JSON.stringify(state))
})
const session = await editor.ready
console.log(await session.audit())
window.addEventListener('pagehide', () => {
  editor.remove()
  sdk.dispose()
}, {once:true})
</script>
```

El almacenamiento local del ejemplo es para datos de prueba pequeños. En producción conectá `load` y `save` a tu repositorio de versiones. El anfitrión debe autenticar al actor. Las opciones `edit`, `configure`, `approve`, `save` y `export` dentro de `permissions` controlan la interfaz. Validá cada operación también en el proceso de confianza.

El elemento `<silk-studio>` y su variante compatible `<silu-editor>` crean una sesión por instancia. Los modos son `simple`, `designer`, `admin` y `review`. Usá `session.snapshot()`, `select`, `insert`, `replace`, `apply`, `undo`, `redo` y `review` para integraciones imperativas. El editor emite eventos con prefijo `silu-`. [Tipos y ciclo de vida](../web/src/editor.ts) · [React](../examples/react) · [Vue](../examples/vue) · [HTML](../web/demo/index.html).

En el panel Insertar agregá un archivo. Elegí un fondo para encuadrarlo, editá la máscara y ajustá el contenido. Reemplazar conserva el marco. Verificá la cobertura de bordes y transparencias antes de exportar. Shift permite ampliar la selección. En Controles podés abrir el ejemplo, inspeccionar la regla, revisar la diferencia y aplicar el cambio. La vista previa mantiene intacta la pieza original.

En Exportar podés elegir [PDF vectorial o solo CMYK](IMPRESION.md). Para probar el sangrado cargá [esta etiqueta editable](../examples/print/label.json).

## Elección del motor

`new Silk()` inicia Rust local en un Worker. `new Silk(new Http(base))` usa el adaptador REST. `Host` delega en una función de la aplicación. En el navegador registrá las fuentes autorizadas mediante `await wasm.registerFont(arrayBuffer)` antes de rasterizar texto. El Worker carece de acceso a las fuentes del sistema. Comprobá `losses` y usá exportación estricta para impedir degradaciones. Una fuente visible en la página puede faltar en la imagen exportada.

El [ejemplo Windows con Tauri](../examples/desktop) incorpora la interfaz local y enlaza Rust mediante IPC. Requiere WebView2. Cerrá la aplicación para liberar la sesión. El ejecutable de desarrollo se entrega sin firma ni instalador.

Consultá [Permisos por proyecto y revisión asistida](PERMISOS.md) para integrar la sesión nativa con la identidad autenticada de cada persona o agente.

## Política y ciclo de escritura

Usá `await session.undo()`, `await session.redo()` y `await session.publish("png")`. El modo estricto comprueba tanto las operaciones como los cambios de componentes y el historial. Una operación rechazada conserva el documento y la posición del historial. El modo de revisión y `permissions.save: false` desactivan el autoguardado del anfitrión. Los guardados se envían en orden y cada uno recibe una copia de la revisión correspondiente.

Con `requireApproval: true` el editor audita antes de descargar el diseño o el proyecto. Los borradores que recibe el callback de persistencia siguen siendo editables aunque fallen controles. La descarga se cancela si cambian la revisión, los vínculos o las reglas durante la comprobación. Para limitar la distribución de proyectos completos o datos internos, desactivá la exportación en el cliente y usá `host.call(actor, "publish", payload)` en el proceso autorizado.

Si el anfitrión proporciona `reject(request)`, el panel de propuesta permite elegir un motivo y registrar el rechazo. El callback recibe `{baseRevision, proposal, reason}`. Enviá esos campos a `Workspace.call` con la acción `reject` y el actor autenticado. Los motivos disponibles son `wrongTarget`, `conflict`, `manualEdit` y `other`. Si falla el registro, rechazá la promesa para conservar el panel y permitir reintentar. El evento `silu-rejection` se emite tras la confirmación. La demo conserva estas decisiones en memoria. Volver sin aplicar solo cierra la propuesta.

El rechazo registra una decisión sobre una sugerencia. Mantiene vigentes la infracción y la posibilidad de reconsiderar la propuesta. Para conservar las decisiones entre sesiones guardá los recibos en el almacenamiento del anfitrión.

El evento `silu-approval` incluye actor declarado, revisión de origen, revisión resultante, propuestas, operaciones y registros de auditoría. `silu-saved` confirma un guardado exitoso del anfitrión. Los eventos del navegador son informativos. Para la trazabilidad autoritativa registrá la acción en el servicio que autentica al actor.
