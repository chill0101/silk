# Integrar Silk Studio y Silk en una app FastAPI hexagonal

[Instalar el motor y Silk Studio desde paquetes](PAQUETES.md) · [Casos de uso](CASOS_DE_USO.md)

La [demo ejecutable](../examples/hexagonal/studio.py) sirve la interfaz, el motor web y la API desde un solo origen. Usa la tarjeta de referencia del repositorio. Si tu aplicación solo recibe archivos, empezá por el [endpoint de revisión sin interfaz](FASTAPI.md).

![Silk Studio con el informe de Python sobre la tarjeta](images/studio-fastapi.png)

## 1. Arrancar desde un clon limpio

En PowerShell 7, desde la raíz del repo, usá Python 3.11 o superior, uv, Node con npm, Rust estable y las [herramientas de compilación](OPERACION.md). Para la prueba de navegador necesitás Chrome. La primera instalación requiere conexión.

```powershell
uv sync --project python --locked --extra server
rustup target add wasm32-unknown-unknown
cargo install wasm-bindgen-cli --version 0.2.131 --locked
./tools/build-web.ps1
uv run --project python --locked --extra server python -m examples.hexagonal.check
uv run --project python --locked --extra server uvicorn examples.hexagonal.studio:app --host 127.0.0.1 --port 8020
```

Si ya tenés el directorio **web/dist** actualizado y las dependencias web instaladas, podés omitir la compilación. Usá un proceso y un usuario local. Al reiniciar se pierde el borrador. Esta aplicación incluye las rutas de la demo sin interfaz y usa su mismo puerto. Ejecutá una sola de las dos.

1. Abrí [la tarjeta](http://127.0.0.1:8020/) y [el contrato HTTP local](http://127.0.0.1:8020/docs). La barra superior pertenece al anfitrión. La decisión inicial de Python es `blocked`.
2. En la izquierda, **Comparar cambio** muestra la corrección del logo. La regla exige entre 24 y 40 px a la derecha y entre 16 y 32 px abajo. El ejemplo empieza en 296 y 276 px.
3. Elegí **Aprobar y aplicar**. El editor aplica la propuesta local y guarda el documento. Python evalúa otra vez y devuelve `approved` para esas reglas. Recargá para recuperar el borrador. Este resultado preliminar no autoriza su distribución.
4. Para comprobar concurrencia, abrí dos pestañas en la misma versión. Editá en una y esperá el guardado. Al intentar guardar desde la otra recibís 409. Conservá una copia de tus cambios antes de recargar.

**Prueba automática.** En una segunda terminal ejecutá `node examples/hexagonal/check-studio.mjs` contra una instancia recién iniciada, sin usuarios activos. El [test](../examples/hexagonal/check-studio.mjs) modifica y restaura la tarjeta, comprueba la recarga y verifica el rechazo de documentos inválidos, reglas enviadas por el cliente y versiones vencidas. Para repetirlo tras editar la demo, reiniciá el proceso.

## 2. Ubicar cada pieza en tu aplicación

```mermaid
flowchart LR
    UI[Silk Studio] --> WASM[Rust en Worker]
    UI -->|GET y PUT| HTTP[Router FastAPI]
    HTTP --> UC[Casos de uso]
    UC --> P[Puertos Auditor y DraftEngine]
    P --> A[Adaptadores Silk]
    A --> SDK[SDK Python]
    UC -. producción .-> DB[Repositorio de revisiones]
```

| Destino sugerido | Implementación de referencia | Responsabilidad |
|---|---|---|
| application/reviews | [application.py](../examples/hexagonal/application.py) | Puerto Auditor y caso ReviewDesign para archivos originales. |
| application/drafts | [draft.py](../examples/hexagonal/draft.py) | Puerto DraftEngine, lectura, control de versión y guardado. La memoria con Lock sirve para una instancia. |
| infrastructure/silk | [adapter.py](../examples/hexagonal/adapter.py) | Importar, validar el modelo y ejecutar reglas con el SDK Python. |
| interfaces/http | [http_api.py](../examples/hexagonal/http_api.py) y [studio.py](../examples/hexagonal/studio.py) | Limitar bytes, validar campos y delegar las operaciones síncronas a un hilo. |
| bootstrap | [studio.py](../examples/hexagonal/studio.py) | Componer dependencias y montar recursos. |
| frontend | [studio.html](../examples/hexagonal/studio.html) | Abrir la sesión, autoguardar y mostrar el veredicto remoto. |

El motor Rust corre en el navegador por WebAssembly. FastAPI importa el motor Python directamente en su proceso. No hace falta un servicio Rust, MCP ni un proveedor de IA para editar, detectar el error y simular la corrección.

## 3. Incorporarlo en un proyecto existente

Desde la raíz de tu app instalá **una** de estas opciones. El wheel se genera según [Operación](OPERACION.md). Los ejemplos y la tarjeta se encuentran en el repo, fuera del wheel.

```powershell
# Desarrollo con los dos repositorios en carpetas hermanas
uv add --editable ../Motor-Diseno/python
# Alternativa para una entrega versionada
uv add ./vendor/silk_engine-0.4.0b1-py3-none-any.whl
```

Copiá los módulos de la tabla respetando las importaciones relativas o adaptalas a tu paquete. Usá tu propia instancia de FastAPI. Para montar las rutas del ejemplo con prefijo, transformá los decoradores de **studio.py** en rutas de un `APIRouter`, mové la creación de `Drafts` a tu composición e inyectala por proyecto. El siguiente fragmento conecta la revisión de archivos y los recursos estáticos una vez que tenés esos módulos en tu paquete.

```python
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from .adapter import SilkAuditor
from .application import ReviewDesign
from .http_api import router

def install(app, policies: Path, dist: Path):
    app.include_router(router(ReviewDesign(SilkAuditor(policies))), prefix="/api")
    app.mount("/silk", StaticFiles(directory=dist), name="silk")
```

Pasá la carpeta que contiene **front.svg**, **rules.json** y **semantics.json** de [la tarjeta](planning/tarjeta/) y la ruta absoluta a **web/dist**. Para el guardado agregá también las dos rutas de borrador de **studio.py**. Si las montás bajo `/api`, actualizá ambos fetch en el frontend. Para tu propio dominio reemplazá la política fija con una consulta por organización, proyecto y versión aprobada.

### Frontend

Serví el árbol completo de **dist** bajo el mismo origen de la página. Conservá los módulos, el Worker, **wasm/** y **studio/** en sus rutas relativas. El iframe se controla desde la página anfitriona. El servidor debe devolver el archivo WASM como `application/wasm` y los módulos como JavaScript. Evitá que el fallback de tu SPA devuelva HTML para esas rutas.

Usá el [HTML funcional](../examples/hexagonal/studio.html) como referencia para manejar errores. Este es el ciclo mínimo después de obtener el borrador.

```js
import {mount} from '/silk/editor.js'

let {state, version} = await (await fetch('/draft', {cache:'no-store'})).json()
const editor = mount(document.querySelector('main'), {
  initial: state,
  policy: 'warn',
  permissions: {configure: false},
  async save({name, doc}) {
    const res = await fetch('/draft', {
      method: 'PUT', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({version, name, doc})
    })
    if (!res.ok) throw Error('Guardado HTTP ' + res.status)
    const next = await res.json()
    version = next.version
    console.log(next.report.decision)
  }
})
await editor.ready
editor.session.select('group42')
const report = await editor.session.audit()
// Al desmontar la vista, llamá a editor.remove()
```

El contenedor necesita altura. El componente tiene un mínimo de 420 px. Si usás los módulos npm, instalá ambos con `npm install ./vendor/silk-engine-0.4.0-beta.1.tgz ./vendor/silk-studio-0.4.0-beta.1.tgz`. El import del editor es `silk-studio`. Verificá que tu empaquetador conserve el iframe y los recursos relativos, o usá la distribución estática anterior. Hay ejemplos para [React](../examples/react/) y [Vue](../examples/vue/).

- `initial` recibe nombre, documento, índice de mesa, selección, reglas y vínculos semánticos. Si configurás `load`, un estado recuperado tiene prioridad.
- `save` recibe una copia del estado en cada autoguardado. Rechazá la promesa si falla. **Guardar** descarga una copia editable. El evento `silu-saved` indica que terminó el autoguardado. Escuchá `silu-error` para errores y `silu-findings` para hallazgos de la revisión.
- [EditorOptions y Controls](../web/src/editor.ts) definen los modos, permisos y métodos disponibles. Usá `session.snapshot()`, `apply`, `undo`, `redo`, `insert`, `replace` y `review` después de `ready`. Al retirar el componente se libera su Worker propio. Si inyectaste un SDK compartido, cerralo desde el anfitrión cuando termine la última sesión.

## 4. Contrato y persistencia

| Ruta local | Entrada | Resultado |
|---|---|---|
| GET /draft | Sin cuerpo | `{version,state,report}`. Estado inicial o último guardado. |
| PUT /draft | JSON con exactamente `version`, `name` y `doc` | `{version,report}`. Devuelve una nueva versión aun si hay controles fallidos. |
| POST /designs/review/{format} | Bytes directos de svg, ai o pdf | Decisión, IDs fallidos y propuestas. [Ejemplo de llamada](FASTAPI.md). |

El límite es 8 MiB por carga, contando la serialización JSON en el PUT. 413 indica exceso de tamaño, 415 tipo de contenido incorrecto para el PUT, 422 entrada inválida y 409 conflicto de versión. Ante un conflicto recuperá el estado más reciente y conciliá las ediciones. Reenviar automáticamente el documento anterior con la versión nueva sobrescribiría trabajo ajeno.

El POST solo reconoce los bytes de referencia para los roles de la demo. Para otros diseños importables responde `needs_review`. El PUT reutiliza los vínculos de la tarjeta para dar feedback provisional. Al recargar recupera nombre y documento, reinicia la selección y la mesa, y repone las reglas y roles del servidor. No persiste el historial de deshacer, las guías creadas localmente ni el estado visual de la sesión.

### Pasar de la demo a producción

1. Agregá autenticación y autorización a cada operación. Derivá actor y organización de la sesión. Para cookies implementá protección CSRF. Aislá los archivos y limitá concurrencia, tiempo y memoria al procesar cargas externas.
2. Separá el almacenamiento con un puerto de repositorio. Guardá original inmutable, documento JSON, recursos, inspección y pérdidas, versión de reglas, vínculos confirmados e informe. La versión del guardado es independiente de `doc.revision`. Usá una actualización atómica por organización, proyecto y versión esperada. Si ninguna fila cambia, devolvé 409.
3. Para archivos reales usá [Design.from_bytes y Project](SDK.md), revisá [formatos y límites](ESTADO.md) y confirmá qué objeto representa cada rol. Un ID coincidente por sí solo no acredita un logo. La [guía visual](EDITOR.md) describe el estilo observado. Los [controles](CONTROLES.md) establecen condiciones verificables. Revisá las reglas extraídas de [manuales](MANUALES.md) antes de activarlas.
4. Para publicación usá [Workspace](PERMISOS.md) sobre la revisión de confianza. Volvé a medir con la política vigente, verificá cobertura, roles y pérdidas, registrá actor, propuesta, decisión y versión. Generá la salida oficial en el servidor desde esa revisión. Los permisos del frontend, una descarga local y el resultado preliminar del PUT no otorgan autorización.
5. Para [agentes](AGENTES.md), exponé únicamente operaciones permitidas sobre esa misma revisión. Separá lectura y simulación de aprobación y publicación. Guardá motivos de rechazo y evidencia de la revisión. Para PDF e imprenta revisá [las condiciones de salida](IMPRESION.md).
