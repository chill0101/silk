# Compilación, verificación y entrega privada

[Instalar el motor y Silk Studio desde paquetes](PAQUETES.md) · [Casos de uso](CASOS_DE_USO.md)

Ejecutá los comandos en PowerShell 7 desde la raíz. Probado en Windows con uv 0.11.25, Python 3.12, Rust estable con Cargo, Node 24, Chrome y Docker Desktop. Rust nativo en Windows usa las herramientas C++ de Visual Studio y Windows SDK. La primera construcción descarga dependencias. El uso local posterior de las bibliotecas y del editor WASM puede funcionar sin conexión.

## Servicios HTTP

```powershell
docker compose up --build -d --wait --wait-timeout 90
docker compose ps
./tools/check-live.ps1
```

Para las pruebas Python prepará el entorno con `uv sync --project python --extra server --locked`. `Iniciar-Silk-Studio.cmd --sin-ventana` levanta y comprueba ambos servicios. Python usa 8010, configurable por `DESIGN_PY_PORT`. Rust usa 8001. Para probar otros puertos usá `./tools/check-live.ps1 -PythonPort 8011 -RustPort 8002`. El script incluye AI privado, textos enlazados, apariencias, capas PDF, exportación cruzada, auditoría HTTP y regresiones. Consultá `docker compose logs --tail 50` para diagnóstico y `docker compose stop` para detenerlos. El servidor de demo de Node se detiene por separado con Ctrl+C.

Ambos servicios escuchan en loopback del anfitrión. `POST /v1/metrics` con `{}` devuelve contadores de proceso. No expongas estos puertos a clientes sin autenticación, límites de trabajo, aislamiento de documentos y registro de aprobaciones. Mantené los originales en almacenamiento privado. Los archivos exportados y reportes pueden contener texto y elementos sensibles.

## Motores y navegador

```powershell
./tools/check.ps1
rustup target add wasm32-unknown-unknown
cargo install wasm-bindgen-cli --version 0.2.131 --locked
./tools/build-web.ps1
Push-Location web
node scripts/test.mjs --editor --parity
Pop-Location
node web/scripts/serve.mjs
```

El primer script sincroniza Python, genera esquemas, compila Rust con servidor y prueba contratos, operaciones, formatos, lotes, CLI y MCP. El segundo construye WASM y TypeScript. En Linux instalá Chromium mediante Playwright desde web. La prueba de navegador impide llamadas externas y llamadas a la API. `--parity` requiere los dos binarios nativos y compara los informes completos para todos los operadores del contrato, redondeando números a siete decimales. `--editor` comprueba dos sesiones y sustitución de fondo. La [demo](http://127.0.0.1:8030/) se sirve en el último paso.

### Matriz de navegadores

Después de compilar los motores nativos y la web, ejecutá desde la raíz los siguientes comandos. Playwright descarga sus propios navegadores en el primer paso.

```powershell
Push-Location web
try {
  node node_modules/playwright/cli.js install chromium firefox webkit
  if ($LASTEXITCODE) { throw "Playwright" }
  foreach ($browser in "chromium","firefox","webkit") {
    node scripts/test.mjs --editor --parity "--browser=$browser"
    if ($LASTEXITCODE) { throw $browser }
  }
} finally {
  Pop-Location
}
```

Para usar Chrome instalado elegí `--browser=chrome`. El flujo manual de GitHub ejecuta los tres motores en Linux con `--editor`. La comparación `--parity` requiere los binarios locales. WebKit de Playwright no certifica Safari ni iOS.

### Actualizar contratos

Para cambios de contrato editá `specification/`, ejecutá `python/.venv/Scripts/python.exe specification/build.py` y regenerá el SDK web. Revisá los cambios de esquema en ambos paquetes. El [flujo de CI](../.github/workflows/checks.yml) se dispara manualmente. Para probar las interfaces del servidor con Chrome y los servicios arriba ejecutá `node conformance/studio.cjs` y `node conformance/appearance.cjs`.

## Entrega local Windows

Después de las pruebas anteriores, en una nueva consola desde la raíz, con escritorio y CLI compilados en el mismo directorio de destino.

```powershell
$out = Join-Path (Split-Path $PWD) '_Entregas/Silk'
New-Item -Force -ItemType Directory $out | Out-Null
$env:CARGO_TARGET_DIR = "$PWD/rust/target"
$env:CARGO_PROFILE_DEV_DEBUG = '0'
cargo build --manifest-path examples/desktop/Cargo.toml --locked
rust/target/debug/silk-studio.exe --smoke-test
uv build python --out-dir $out
cargo package --manifest-path rust/Cargo.toml --locked
Push-Location web
npm pack --pack-destination $out
Pop-Location
python/.venv/Scripts/python.exe tools/package_local.py $out
```

El script requiere los nombres exactos de la versión 0.4 de desarrollo. Usá una carpeta dedicada, porque reemplaza las entregas del mismo nombre. El ZIP web contiene el servidor estático, HTML y archivos ya compilados. Extraelo y ejecutá `node scripts/serve.mjs`. La etiqueta `etiqueta-cmyk.json` tiene una prueba vectorial `etiqueta-cmyk.pdf` generada con 3 mm de sangrado. `tarjeta.zip` se abre como proyecto y también se puede inspeccionar con un descompresor. `silu.exe` y `mcp.exe` son los ejecutables Rust. Para verificar integridad compará `Get-FileHash` con `SHA256SUMS.txt`. Para revertir una actualización conservá el juego de paquetes anterior junto con las copias originales y sus esquemas.

`dependencies.json` registra metadatos de Cargo para el host, el lock de npm y el entorno de Python. Una licencia vacía requiere revisión. Es un inventario técnico parcial, sin dictamen sobre redistribución. Las fuentes cargadas por el anfitrión y los diseños del usuario quedan a su cargo. Esta entrega se mantiene privada. Los comandos no publican en npm, crates.io ni PyPI.

### Verificar los paquetes en una instalación temporal

Ejecutá `python/.venv/Scripts/python.exe tools/verify_delivery.py $out` con Python 3.12 y las cachés de uv, Cargo y npm ya pobladas. Usá únicamente paquetes propios de confianza. En una máquina con poco espacio, la variable opcional `SILK_VERIFY_TARGET` permite indicar una carpeta absoluta de compilación de Cargo existente. En ese modo se reutilizan dependencias y no se verifica una compilación desde cero. Por defecto el script verifica las sumas locales, crea un entorno nuevo, instala el wheel y el paquete de JavaScript, descomprime el crate y compila un consumidor. Las pruebas leen ejemplos del repositorio y compilan el consumidor Rust con un directorio de destino vacío, sin reutilizar los binarios del proyecto. Los SDK se cargan desde la distribución. También compara las auditorías de la tarjeta y recupera su SVG y JSON con la biblioteca estándar.
