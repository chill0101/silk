# Silk Studio para FastAPI

Instalá el wheel generado por tools/build_packages.py junto con FastAPI y Uvicorn.
Guardá este código como app.py y ejecutá uv run uvicorn app:app.

```python
from fastapi import FastAPI
from silk_studio import mount_studio

app = FastAPI()
mount_studio(app)
```

Abrí http://127.0.0.1:8000/silk/ para editar la tarjeta de ejemplo en memoria.
El navegador ejecuta Rust con WebAssembly. Para embeber el editor importá
mount desde /silk/editor.js en la misma aplicación. Para validar en el servidor
instalá además el wheel silk-engine. El paquete no configura usuarios ni persistencia.

[Ejemplo y arquitectura](https://github.com/chill0101/silk/blob/main/docs/STUDIO_FASTAPI.md)
