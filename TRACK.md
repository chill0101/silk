# Motor de Diseño · API 0.3.0

La implementación de las etapas 2 a 6 permite producir una campaña desde una referencia. Cada motor puede ejecutarse por separado. El contrato de documento sigue en 0.2.0. El código fuente y las dependencias bloqueadas están en python y rust. Usá la raíz del proyecto como directorio de trabajo.

## Probar la campaña

Con Docker Desktop en modo Linux, levantá los servicios. Podés agregar python o rust al final del primer comando para iniciar uno solo.

```powershell
docker compose up -d --build
uv sync --project python --locked
uv run --project python --locked python conformance/track.py http://127.0.0.1:8010
uv run --project python --locked python conformance/track.py http://127.0.0.1:8001
```

Para correr sin Docker, elegí un motor. Cada servidor ocupa su propia terminal.

```powershell
uv run --project python --locked uvicorn api:app --app-dir python --host 127.0.0.1 --port 8010
cargo run --locked --manifest-path rust/Cargo.toml --bin server -- 127.0.0.1:8001
```

Para regenerar los archivos de examples/campaign con la biblioteca Python, ejecutá `uv run --project python --locked python conformance/track.py --record`. Este comando reemplaza los ejemplos. Sin --record funciona como prueba. La otra implementación se puede integrar desde Rust mediante design_contract::execute. Consultá specification/openapi.json y specification/model.schema.json para los tipos y límites.

## Del SVG a una pieza nueva

El ejemplo ejecutable en conformance/track.py contiene las solicitudes completas. Todas las rutas reciben JSON por POST bajo /v1/. Para empezar desde PowerShell con cualquiera de los servicios, ajustá el puerto y ejecutá lo siguiente.

```powershell
$api = 'http://127.0.0.1:8010/v1'
function Invoke-DesignRequest($route, $payload) {
    $json = ConvertTo-Json -InputObject $payload -Depth 100 -Compress
    Invoke-RestMethod -Method Post -Uri "$api/$route" -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($json))
}
$svg = Get-Content -Raw -Encoding utf8 fixtures/litoral.svg
$sourceDoc = (Invoke-DesignRequest 'import' @{format='svg';data=$svg;strict=$true}).document
Invoke-DesignRequest 'assets/extract' @{document=$sourceDoc}
$guide = Invoke-DesignRequest 'guidelines/infer' @{brand='Litoral';documents=@($sourceDoc)}
$guide | ConvertTo-Json -Depth 20
```

1. **Lectura y selección.** import devuelve el modelo y las capas. assets/extract identifica textos y grupos candidatos. Usá components/extract sobre card con límites 792 × 792 y el campo price. Conservá el identificador devuelto en component.fields porque se reasignan los identificadores internos.
2. **Edición.** components/instantiate acepta valores individuales. El ejemplo crea diez pases. operations con setFill modifica el estilo compartido y conserva los precios. Usá dryRun para simular y baseRevision para impedir escrituras sobre una versión vieja.
3. **Reglas.** guidelines/infer agrupa observaciones de color, fuentes y geometría. Los valores presentes en al menos la mitad de las referencias pueden entrar en la propuesta. Con pocas muestras revisá cada excepción. Ajustá el margen en las unidades del documento y revisá la paleta antes de guidelines/approve. guidelines/preview genera un documento para exportar. guidelines/check informa incumplimientos y bloqueo. La aplicación debe controlar quién aprueba y exigir el control antes de publicar.
4. **Composición.** compose recibe la guía aprobada, biblioteca, componente elegido, textos, valores y formatos. El ejemplo explora dos variantes por tamaño y conserva texto e instancias editables. Revisá conflicts si el texto no entra. La distribución se especializa en título, componente y subtítulo. Los márgenes inferidos son estimaciones geométricas. Usá compare para revisar los cambios de nodos y píxeles.
5. **Entrega.** export admite SVG, JSON y salidas binarias PNG o PDF en base64. Para aislar una capa indicá layer y artboard. El rasterizador propio cubre rectángulos simples. Para las escenas complejas se usa resvg. Las fuentes dependen del sistema y pueden sustituirse. Verificá el resultado en el entorno de destino.
6. **Historial.** history/commit recibe workspace, requestId y batch de operaciones. Reutilizá la clave para reintentos de la misma solicitud. history/read recupera revisiones en memoria del proceso. batch ejecuta trabajos independientes y devuelve el resultado por trabajo. metrics devuelve contadores locales.

## PDF e Illustrator

Para Illustrator consultá [lectura nativa](AI-NATIVO.md). Esta sección describe la ruta PDF que se selecciona con aiSource igual a pdf. En import enviá format igual a pdf o ai y data en base64 sin prefijo. Para AI usá strict en false y leé inspection y document.losses. Los archivos PDF compatibles pueden aportar mesas, trazados, transformaciones y colores. Los bloques de contenido opcional /OC se separan usando su clave de recurso PDF. La visibilidad y los nombres originales de Illustrator quedan sin comprobar. El color de cuatro canales se aproxima en RGB sin gestión ICC. Los operadores desconocidos se informan. Texto PDF, imágenes, máscaras, recortes y efectos pueden faltar. La ruta PDF omite los bloques privados y las instrucciones PostScript. Conservá siempre el archivo original por separado.

**Privacidad del PDF.** La salida muestra una mesa rasterizada sobre blanco. Al exportar una mesa completa se incrusta el modelo editable entero en /DesignModel, incluso otras mesas, componentes y objetos ocultos. Para compartir un PDF prepará primero un documento depurado. La exportación de capa omite el modelo. El lector prioriza el modelo incrustado y no certifica su correspondencia con la imagen. Para vectores usá SVG.

## Agentes y verificación

Los servidores MCP leen y escriben JSON-RPC por stdio. Iniciá uno desde la raíz con `uv run --project python --locked python python/mcp_server.py` o compilá con `cargo build --locked --manifest-path rust/Cargo.toml --bin mcp` y configurá rust/target/debug/mcp.exe. Usá tools/list para descubrir las 18 herramientas. Cada entrada corresponde al cuerpo de la operación REST. El cliente de prueba realiza una corrección de margen y solicita la imagen final.

```powershell
uv run --project python --locked python conformance/mcp_track.py
uv run --project python --locked python conformance/mcp_track.py rust/target/debug/mcp.exe
uv run --project python --locked python conformance/regression.py http://127.0.0.1:8010 http://127.0.0.1:8001
uv run --project python --locked python conformance/pdf_layers.py http://127.0.0.1:8010 http://127.0.0.1:8001
uv run --project python --locked python conformance/interop.py http://127.0.0.1:8010 http://127.0.0.1:8001
docker compose down
```

Las pruebas cruzadas escriben en work. El servicio está preparado para desarrollo local y entradas de confianza. No expongas los puertos públicamente. Antes de procesar archivos de terceros incorporá aislamiento por trabajo, límites de descompresión y tiempo, autenticación, autorización por marca, persistencia y control de concurrencia compartido entre réplicas. Las peticiones HTTP grandes pueden superar el límite de entrada de 48 MiB incluso cuando el motor pudo generar el archivo.
