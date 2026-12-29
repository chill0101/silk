# Silk Studio · Web SDK

Instalá el motor con npm install ./silk-engine-0.4.0-beta.1.tgz.
Si usás el import silk-studio, agregá también ./silk-studio-0.4.0-beta.1.tgz.
Serví el contenido de dist bajo /silk en el mismo origen que la aplicación,
con tipos MIME de JavaScript y WebAssembly. No abras los archivos por file://.

```js
import {mount} from '/silk/editor.js'
const editor = mount(document.querySelector('main'))
await editor.ready
// Al salir de la vista
// editor.remove()
```

El contenedor necesita altura. El SDK también exporta Silk desde
silk-engine y mount desde silk-studio.
[Integración y persistencia](https://github.com/chill0101/silk/blob/main/docs/STUDIO_FASTAPI.md)
