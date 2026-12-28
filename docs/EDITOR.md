# Editor embebible

Para usarlo ahora abrí la [demo](http://127.0.0.1:8030/) o el [editor con API](http://127.0.0.1:8010/). La [guía de compilación](OPERACION.md) explica cómo iniciarlos. Para una prueba con dos instancias usá [esta página](http://127.0.0.1:8030/?two).

## Integrar en una página

Serví `web/dist` completo desde el mismo origen, con MIME `application/wasm` para el binario. Conservá la estructura relativa de scripts, Worker, estudio y WASM. Evitá `file://`. El paquete npm privado también contiene esa carpeta. Con un empaquetador que transforma URLs, copiá dist como archivos estáticos.

```html
<div id="editor" style="height:85vh"></div>
<script type="module">
import {Silu} from '/dist/index.js'
import {mount} from '/dist/editor.js'
import card from '/dist/example.js'
const sdk = new Silu()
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

El elemento `<silu-editor>` crea una sesión por instancia. Los modos son `simple`, `designer`, `admin` y `review`. Usá `session.snapshot()`, `select`, `insert`, `replace`, `apply`, `undo`, `redo` y `review` para integraciones imperativas. El editor emite eventos con prefijo `silu-`. [Tipos y ciclo de vida](../web/src/editor.ts) · [React](../examples/react) · [Vue](../examples/vue) · [HTML](../web/demo/index.html).

En el panel Insertar agregá un archivo. Elegí un fondo para encuadrarlo, editá la máscara y ajustá el contenido. Reemplazar conserva el marco. Verificá la cobertura de bordes y transparencias antes de exportar. Shift permite ampliar la selección. En Controles podés abrir el ejemplo, inspeccionar la regla, revisar la diferencia y aplicar el cambio. La vista previa mantiene intacta la pieza original.

## Elección del motor

`new Silu()` inicia Rust local en un Worker. `new Silu(new Http(base))` usa el adaptador REST. `Host` delega en una función de la aplicación. En el navegador registrá las fuentes autorizadas mediante `await wasm.registerFont(arrayBuffer)` antes de rasterizar texto. El Worker carece de acceso a las fuentes del sistema. Comprobá `losses` y usá exportación estricta para impedir degradaciones. Una fuente visible en la página puede faltar en la imagen exportada.

El [ejemplo Windows con Tauri](../examples/desktop) incorpora la interfaz local y enlaza Rust mediante IPC. Requiere WebView2. Cerrá la aplicación para liberar la sesión. El ejecutable de desarrollo se entrega sin firma ni instalador.
