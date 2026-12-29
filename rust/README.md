# Silk · SDK Rust

Extraé el archivo .crate y agregá silu como dependencia local en Cargo.toml.

```toml
[dependencies]
silk-engine = { path = "../silk-engine-0.4.0-beta.1" }
```

Usá silk_engine::Design::open para importar y silk_engine::Session para editar revisiones.
[Ejemplo completo](https://github.com/chill0101/silk/tree/main/examples/sdk/rust)
y [límites por formato](https://github.com/chill0101/silk/blob/main/docs/ESTADO.md).
