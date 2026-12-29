# Silk Studio

Editor web para aplicaciones que usan Silk Engine. El paquete instala la versión
correspondiente de silk-engine. Incluye declaraciones TypeScript.

```js
import {mount} from 'silk-studio'
const editor = mount(document.querySelector('main'))
await editor.ready
```

El contenedor necesita altura. Conservá el iframe, Worker y WASM del motor en
sus rutas relativas. Si tu empaquetador no copia estos recursos, serví
node_modules/silk-engine/dist en /silk e importá mount desde /silk/editor.js.
[Integración](https://github.com/chill0101/silk/blob/main/docs/STUDIO_FASTAPI.md).
