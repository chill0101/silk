# Silk · SDK Python

Instalá el wheel silk-engine de la entrega con uv add y Python 3.11 o superior.

```python
from silk_engine import Design
design = Design.open("pieza.svg")
print(design.layers, design.inspection)
design.export("vista.png")
```

Para revisar reglas usá design.audit(rules, semantics=roles) con los diccionarios
de la política y los vínculos confirmados. Verificá las pérdidas de importación,
especialmente en AI y PDF. El paquete incluye los comandos silk y silk-mcp.

[Guía de uso](https://github.com/chill0101/silk/blob/main/docs/SDK.md)
