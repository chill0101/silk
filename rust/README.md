# Silk · SDK Rust

Extraé el archivo .crate y agregá silu como dependencia local en Cargo.toml.

```toml
[dependencies]
silu = { path = "../silu-0.4.0-dev" }
```

Usá silu::Design::open para importar y silu::Session para editar revisiones.
[Ejemplo completo](https://github.com/chill0101/silk/tree/main/examples/sdk/rust)
y [límites por formato](https://github.com/chill0101/silk/blob/main/docs/ESTADO.md).
