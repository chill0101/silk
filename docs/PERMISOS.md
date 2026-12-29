# Permisos por proyecto y revisión asistida

`Workspace` mantiene el documento actual, la política y el historial en la biblioteca nativa. Una aplicación usa una instancia por proyecto. El anfitrión autentica a cada persona o agente y elige el actor al llamar. Los datos de la petición contienen la revisión y los parámetros de la acción. Se rechazan otros campos, incluido un actor enviado por el cliente. Una identidad o capacidad ausente queda denegada.

## Ejecutar un flujo en Python

```python
from pathlib import Path
import json
from silk_engine import Design, Workspace

root = Path("docs/planning/tarjeta")
host = Workspace(Design.open(root / "front.svg"), {
    "rules": json.loads((root / "rules.json").read_bytes()),
    "semantics": json.loads((root / "semantics.json").read_bytes()),
    "grants": {
        "revisor": ["summary", "audit", "preview", "brief", "crop"],
        "responsable": ["approve", "reject", "publish"]
    },
    "mode": "strict"
})
base = {"baseRevision": 0}
report = host.call("revisor", "audit", base)
proposal = report["proposals"][0]["id"]
crop = host.call("revisor", "crop", {**base, "finding": proposal})
change = {**base, "proposals": [proposal]}
trial = host.call("revisor", "preview", change)
assert trial["after"]["decision"] == "approved"
assert host.snapshot()["revision"] == 0
# La aplicación presenta la simulación. En esta prueba el responsable acepta.
receipt = host.call("responsable", "approve", change)
out = host.call("responsable", "publish", {
    "baseRevision": receipt["revision"],
    "format": "png",
    "artboard": host.snapshot()["artboards"][0]["id"]
})
assert out["width"] == 856
print(host.journal())
```

## Usarlo en Rust

```rust
use serde_json::{json, Value};
use silk_engine::{Design, Workspace};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let root = std::path::Path::new("docs/planning/tarjeta");
    let load = |name| -> Result<Value, Box<dyn std::error::Error>> {
        Ok(serde_json::from_slice(&std::fs::read(root.join(name))?)?)
    };
    let mut host = Workspace::new(Design::open(root.join("front.svg"))?, json!({
        "rules": load("rules.json")?,
        "semantics": load("semantics.json")?,
        "grants": {"revisor":["audit","brief","preview"], "responsable":["approve"]}
    }))?;
    let report = host.call("revisor","audit",&json!({"baseRevision":0}))?;
    let change = json!({"baseRevision":0,"proposals":[report["proposals"][0]["id"]]});
    let preview = host.call("revisor","preview",&change)?;
    assert_eq!(preview["after"]["decision"],"approved");
    assert!(host.journal().is_empty());
    Ok(())
}
```

## Capacidades

| Acción | Alcance |
|---|---|
| `summary` | Decisión, cobertura y revisión |
| `brief`, `externalBrief` | Hasta 25 hallazgos con referencias temporales, operador, estado, severidad, medidas y umbrales numéricos. Usá `offset` y `next`. Concedé el segundo permiso solo para compartir esos datos externamente |
| `audit`, `context` | Auditoría y contexto detallado con IDs, reglas y posibles textos sensibles. El contexto acepta `offset` y `limit` |
| `crop` | PNG de una caja de hallazgo fallido o incierto, de 1 a 512 unidades por lado. Se toma la posición del informe. Revisá la posible presencia de datos de terceros dentro de la región |
| `preview` | Simulación de una lista `proposals`. Incluye operaciones e informes detallados sin adjuntar el modelo completo |
| `reject` | Registra el rechazo de una propuesta vigente y deja el diseño, la decisión y la revisión intactos |
| `approve` | Aplica exclusivamente las propuestas recalculadas por el motor para esa revisión. No admite operaciones enviadas por el agente |
| `fill` | Acepta `changes` para los `slots` declarados por el anfitrión. Usalo para un operador limitado a campos y fondos |
| `edit` | Edición general mediante `operations`. Reservala para diseñadores de confianza |
| `undo`, `redo` | Recuperación del historial compartido. Ambas acciones incrementan la revisión y vuelven a validar |
| `publish` | Solicita `artboard` y `format`. Ejecuta nuevamente la guía y exige aprobación. Admite PNG, JPG, WebP y PDF público con exportación estricta. En varias mesas exige un control aprobado con ID de mesa coincidente |

Las políticas aceptan `mode`, `rules`, `semantics`, `context`, `slots` y `grants`. El modo predeterminado `strict` impide agregar infracciones o incertidumbres obligatorias. También protege el estado aprobado al deshacer. En `warn` y `review` los cambios pueden guardarse pendientes. Los SDK incluyen la decisión en el recibo en los tres modos. La publicación exige aprobación en todos.

## Adaptador de análisis

El anfitrión proporciona una función que llama al modelo o servicio de su elección. `advise` entrega un resumen numérico sin nombres, imágenes, fragmentos de manuales, valores de texto, patrones ni IDs del proyecto. Puede contener medidas confidenciales. El ejemplo simula una respuesta local y se ejecuta sobre una instancia recién creada.

```python
def local_model(data):
    return [{"ref": f["ref"], "kind": "suggestion", "confidence": 0.9,
             "text": "Revisar los márgenes de la marca"}
            for f in data["findings"] if f["check"] == "edgeDistances" and f["status"] == "fail"]

feedback = host.advise("revisor", {"baseRevision": 0}, model="demo-local",
                       provider=local_model, remote=False)
```

En Rust la firma de uso es `host.advise(actor, &request, model, remote, provider)`. El proveedor recibe `&serde_json::Value` y devuelve `Result<serde_json::Value, silk_engine::Error>`. La aplicación controla las credenciales, transporte, plazos, versión del modelo y destino. Python exige permiso externo por defecto. Rust requiere elegir explícitamente el destino. Los dos SDK comprueban el permiso antes de invocar al proveedor.

La respuesta conserva las mediciones y separa hasta 25 notas de tipo `observation`, `hypothesis` o `suggestion`. Cada nota debe referirse a una medición de la página, incluir un texto de hasta 1024 caracteres y una confianza entre 0 y 1. Nunca apliques el texto de una nota como instrucciones de ejecución. Las decisiones se calculan en el motor. Las pruebas usan proveedores simulados sin red.

## Integración y persistencia

El cliente envía al anfitrión una acción y su petición. Derivá proyecto y actor de la sesión autenticada. Pasá la acción por `Workspace.call`. Mantené privados `snapshot`, `journal`, `execute` y el constructor de la política. Los adaptadores REST y MCP de desarrollo continúan siendo herramientas genéricas. Para aplicar estas restricciones exponé solo el servicio del anfitrión. Evitá ofrecer en paralelo un canal de edición directa.

## Restaurar un proyecto

Usá `Workspace.checkpoint(project)` para serializar el modelo, las pilas de deshacer y rehacer y los recibos recientes. `Workspace.restore(project, saved, policy)` en Python y `Workspace::restore(project, saved, policy)` en Rust recuperan un estado `workspace/1`. El identificador de proyecto debe incluir el ámbito de la cuenta. Los permisos se leen de la política vigente. Si se revoca el acceso de un actor, sus permisos anteriores quedan fuera de la restauración.

Los SDK comprueban la identidad del proyecto, la suma de integridad, los límites de historial y la huella de reglas, roles, campos, contexto y modo. Un cambio de política distinto de permisos requiere iniciar otra sesión con el documento validado y archivar el historial anterior. La suma permite detectar corrupción accidental. Un tercero con acceso de escritura podría modificar datos y recalcularla. Usá exclusivamente almacenamiento privado controlado por el anfitrión. Nunca aceptes un estado del navegador ni lo incluyas en archivos de publicación.

### Adaptador transaccional

El [ejemplo SQLite](../tools/review_store.py) guarda cada revisión y su recibo en una única transacción. Usa una generación de almacenamiento adicional porque publicar o rechazar una propuesta registra una decisión sin alterar la revisión del dibujo. Cada llamada carga desde la base una instancia aislada. Un escritor desactualizado recibe `REVISION`. Si falla el registro del recibo, la escritura del documento también se revierte.

```python
import json
from pathlib import Path
from silk_engine import Design
from tools.review_store import ReviewStore

source = json.loads(Path("studio/corrections.json").read_bytes())
policy = dict(rules=source["rules"], mode="warn",
              grants={"responsable": ["approve", "undo", "audit"]})
project = "empresa/ejemplo"
store = ReviewStore(Path("privado.sqlite"))
store.create(project, Design(source["document"]), policy)  # Solo al crear el proyecto.
generation, host = store.load(project, policy)
request = dict(baseRevision=host.snapshot()["revision"],
               proposals=["logoVersion/logo", "background/photo"])
generation, receipt = store.call(project, policy, "responsable", "approve",
                                 request, generation=generation)
print(generation, receipt["decision"])
```

Al reiniciar usá `load` sin llamar otra vez a `create`. El adaptador de referencia mantiene las piezas y los recibos en claro. En producción, el anfitrión debe administrar protección del almacenamiento, copias, retención y autorización. La [prueba de recuperación cruzada](../conformance/corrections.py) pasa de Python a Rust y de vuelta, y la [prueba SQLite](../conformance/review_store.py) simula dos escritores y una transacción fallida.

El historial mantiene 25 estados en cada sentido y 256 recibos en memoria. Los recibos incluyen actor y revisión, huellas antes y después de cada cambio y el ID de las propuestas aprobadas. Al publicar se registra el formato y la mesa. Guardá el documento y los recibos en una transacción con comprobación de la revisión del almacenamiento. Con varios procesos coordiná ese bloqueo entre ellos. En Python la instancia serializa cambios con un bloqueo. Rust usa préstamo mutable exclusivo. La biblioteca no administra usuarios, almacenamiento duradero ni red.

[Pruebas cruzadas](../conformance/workspace.py) · [Consumidor Rust de pruebas](../rust/examples/workspace.rs) · [Permisos del editor](EDITOR.md)
