# Silk 0.4.0-beta.1

Primera beta preparada para distribución pública. La licencia del proyecto es [MIT](../LICENSE), con atribución a Silk Contributors. El repositorio incluye código y herramientas de empaquetado. Un commit en GitHub no significa que los nombres estén reservados o que haya versiones publicadas.

## Qué contiene

| Registro | Motor | Editor |
|---|---|---|
| PyPI | `silk-engine==0.4.0b1` | `silk-studio==0.4.0b1` |
| npm | `silk-engine@0.4.0-beta.1` | `silk-studio@0.4.0-beta.1` |
| crates.io | `silk-engine = "=0.4.0-beta.1"` | El ejemplo Tauri sigue como aplicación local. |

El motor importa, mide, edita y audita. Studio ofrece el lienzo y la revisión asistida. En npm el editor depende de la versión exacta del motor y reutiliza sus recursos. El wheel de Studio incluye el motor web y funciona solo con el anfitrión ASGI. Para auditar en Python instalá también el wheel de Silk Engine.

### Migrar desde la versión de desarrollo

- Python. Actualizá la dependencia anterior de distribución `silu` a `silk-engine` en tu proyecto. Usá un entorno nuevo para evitar dos distribuciones instalando las mismas rutas. La API pública admite `from silk_engine import Design` y mantiene `from silu import Design`. Los comandos anteriores siguen disponibles.
- JavaScript. Reemplazá `@silk-studio/engine` por `silk-engine` y el import del submódulo de editor por `silk-studio`. Los eventos `silu-*`, etiquetas anteriores y proyectos guardados siguen siendo compatibles.
- Rust. Actualizá la dependencia del motor en Cargo.toml y cambiá las referencias del código a `silk_engine::`. Como transición podés usar `silu = { package = "silk-engine", version = "=0.4.0-beta.1" }` en lugar del nombre nuevo. El binario histórico sigue llamándose `silu`.
- La versión del documento y los identificadores de reglas no cambian al actualizar los paquetes. Conservá el original y los informes anteriores.

## Preparar y verificar

Usá [Paquetes](PAQUETES.md) desde un checkout limpio del commit a distribuir. Para el recorrido completo de revisión y autoguardado consultá [FastAPI](STUDIO_FASTAPI.md). Revisá los [límites conocidos](ESTADO.md), especialmente Illustrator, fuentes, permisos y los casos que requieren revisión humana.

Desde la raíz, con PowerShell 7, indicá la carpeta de los siete paquetes verificados. Los comandos de este bloque simulan la publicación.

```powershell
$out = (Resolve-Path ../silk-packages).Path
$py = (Get-ChildItem $out -File | Where-Object Name -Match '\.(whl|tar.gz)$').FullName
uv publish --dry-run --trusted-publishing never $py
npm publish "$out/silk-engine-0.4.0-beta.1.tgz" --dry-run --tag beta --access public --ignore-scripts
npm publish "$out/silk-studio-0.4.0-beta.1.tgz" --dry-run --tag beta --access public --ignore-scripts
cargo publish --dry-run --locked --manifest-path rust/Cargo.toml
```

Los simulacros no reservan nombres ni confirman permisos. Verificá el propietario, el destino y el estado de cada versión antes de publicar. Revisá SHA256SUMS.txt y las licencias incluidas. Los paquetes con WebAssembly llevan THIRD_PARTY_NOTICES.txt con los avisos de las dependencias de Cargo. Para distribuir creaciones de usuarios hay que verificar sus fuentes y recursos aparte.

## Publicación manual por el responsable

Los siguientes comandos **suben archivos públicos**. Usalos únicamente con autorización, desde el mismo commit limpio y después de autenticar cada registro. No guardes tokens en el repositorio. En npm conservá el canal beta para evitar sustituir latest. Publicá el motor antes del editor y comprobá que la consulta intermedia resuelva la versión correcta. Si falla una etapa, detené el proceso y comprobá qué archivos ya existen antes de reintentar.

```powershell
uv publish $py
npm publish "$out/silk-engine-0.4.0-beta.1.tgz" --tag beta --access public --ignore-scripts
npm view silk-engine@0.4.0-beta.1 version
npm publish "$out/silk-studio-0.4.0-beta.1.tgz" --tag beta --access public --ignore-scripts
cargo publish --locked --manifest-path rust/Cargo.toml
```

Cargo vuelve a empaquetar desde el código local. Tras la publicación verificá la procedencia de cada paquete, instalá desde los registros en proyectos limpios, repetí la tarjeta de prueba y asociá el commit, sumas y notas a la entrega. Ante una regresión, fijá la versión anterior en las aplicaciones afectadas y prepará una versión nueva.

## Instalación una vez publicada

```sh
uv add "silk-engine==0.4.0b1" "silk-studio==0.4.0b1"
npm install --save-exact silk-engine@0.4.0-beta.1 silk-studio@0.4.0-beta.1
cargo add "silk-engine@=0.4.0-beta.1"
```

Referencias de publicación de [uv](https://docs.astral.sh/uv/guides/package/), [npm](https://docs.npmjs.com/cli/v11/commands/npm-publish/) y [Cargo](https://doc.rust-lang.org/cargo/commands/cargo-publish.html).
