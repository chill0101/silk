# Distribuir e instalar Silk

Esta versión de desarrollo se instala desde archivos. El [workflow de paquetes](../.github/workflows/packages.yml) genera seis distribuciones y un manifiesto SHA-256. No hay publicación automática a PyPI, npm ni crates.io. Evitá instalar por nombre desde un registro sin confirmar el propietario y la versión.

## Elegir la entrega

| Archivo | Instalación y alcance |
|---|---|
| silu-0.4.0.dev0-py3-none-any.whl | Motor Python 3.11+, CLI y MCP. Algunas dependencias requieren binarios específicos del sistema. |
| silk_studio-0.4.0.dev0-py3-none-any.whl | Editor con WASM incluido y función de montaje para FastAPI/Starlette. El navegador ejecuta el motor web. |
| silu-0.4.0.dev0.tar.gz y silk_studio-0.4.0.dev0.tar.gz | Fuentes de los paquetes Python para reconstruir los wheels. El segundo incluye el WASM ya compilado. |
| silk-studio-engine-0.4.0-dev.0.tgz | SDK web, editor, Worker, tipos y WASM para un frontend independiente. |
| silu-0.4.0-dev.crate | Fuentes de Rust para consumir como dependencia por ruta. |

### FastAPI en una app existente

Copiá los dos wheels verificados a **vendor/** dentro de la app. Desde esa carpeta de proyecto ejecutá lo siguiente con uv.

```powershell
uv add ./vendor/silu-0.4.0.dev0-py3-none-any.whl ./vendor/silk_studio-0.4.0.dev0-py3-none-any.whl
uv add fastapi uvicorn
```

Si ya gestionás FastAPI y un servidor ASGI, conservá tus dependencias. El motor se puede instalar solo. Para montar el editor, agregá estas líneas en tu composición, antes de una ruta comodín. El siguiente archivo **app.py** también funciona como prueba aislada.

```python
from fastapi import FastAPI
from silk_studio import mount_studio

app = FastAPI()
mount_studio(app, "/silk")
```

Ejecutá `uv run uvicorn app:app` y abrí [la tarjeta](http://127.0.0.1:8000/silk/). El wheel incluye los recursos de la interfaz. Para consumirlo no hace falta instalar Node, Cargo ni el checkout. Para incorporar tu documento, importá `mount` desde `/silk/editor.js` en tu página y conectá los callbacks de [la integración hexagonal](STUDIO_FASTAPI.md). El montaje reemplaza la línea que sirve **web/dist**. Conservá tu propio router de borradores. La ruta de ejemplo trabaja en memoria y el montaje no añade autenticación.

### Aplicación web o Rust

- Web. Ejecutá `npm install ./vendor/silk-studio-engine-0.4.0-dev.0.tgz`. Verificá las [rutas de recursos](../web/README.md). La portada de dist corresponde a Tauri. Para navegador usá el módulo editor.js desde tu HTML o el wheel de Studio.
- Rust. Ejecutá `tar -xzf vendor/silu-0.4.0-dev.crate -C vendor`. En las dependencias de Cargo.toml agregá `silu = { path = "vendor/silu-0.4.0-dev" }`. Probá el [consumidor](../examples/sdk/rust/). Conservá Cargo.lock en la aplicación.
- Escritorio. Los ejecutables por plataforma y el ZIP local se preparan por separado con [Operación](OPERACION.md). No forman parte de estos seis paquetes.

## Construir desde un clon limpio

En GitHub Actions elegí **Build and verify Silk packages → Run workflow** y la rama o etiqueta deseada. Descargá el artefacto **silk-packages** del run exitoso. El workflow tiene permiso de lectura sobre el código. Los artefactos de CI tienen retención limitada.

Para reproducirlo localmente usá PowerShell 7, uv, Python 3.12, Rust estable, Node 24 y Chrome en Windows. Seguí los requisitos de [compilación](OPERACION.md). En Linux instalá también Chromium de Playwright después de construir la web.

```powershell
rustup target add wasm32-unknown-unknown
cargo install wasm-bindgen-cli --version 0.2.131 --locked
./tools/build-web.ps1
uv run --no-project --python 3.12 python tools/build_packages.py ../silk-packages
uv run --no-project --python 3.12 python tools/check_packages.py ../silk-packages
```

Usá un directorio de salida nuevo o vacío. La compilación inicial de Rust necesita espacio para dependencias. Volvé a construir WASM tras cada cambio nativo. El generador usa el WASM existente, recompila TypeScript, comprueba versiones, crea el crate con verificación de Cargo y genera SHA256SUMS.txt. Al actualizar las versiones revisá también los scripts de entrega local que contienen nombres fijos.

El verificador instala ambos wheels y el tgz en una carpeta temporal. Abre ejemplos con el SDK Python, comprueba la importación de npm y sirve el wheel de Studio bajo una ruta anidada de FastAPI. En Chrome aplica la corrección de la tarjeta y espera el dictamen aprobado. Los ejemplos de entrada se leen del checkout. La comprobación de instalación no sustituye pruebas de interoperabilidad ni una matriz completa de plataformas.

## Antes de publicar en un registro

1. Elegí una licencia para el proyecto y revisá los derechos de dependencias, tipografías y ejemplos. Que el repositorio sea público no concede por sí solo permisos de redistribución. No hay una licencia de distribución definida en esta versión.
2. Confirmá control y disponibilidad de nombres y scopes. Revisá los identificadores históricos **silu** y **@silk-studio/engine** antes de reservar versiones. El paquete npm conserva private y Cargo conserva publish desactivado.
3. Prepará una versión inmutable desde un commit revisado. Ejecutá los [checks](../.github/workflows/checks.yml), el workflow de paquetes y una instalación de prueba en los sistemas de destino. Revisá contenido, tamaños y manifiesto. Una suma descargada junto al archivo detecta corrupción, pero no autentica al autor.
4. Configurá el registro y las credenciales de publicación por entorno fuera del código. Pedí aprobación para publicar la versión elegida. Guardá commit, inventario, firmas cuando correspondan y notas de migración. Para revertir, reinstalá las versiones fijadas anteriores y restaurá una copia compatible del proyecto.
