use crate::{engine::err, execute};
use axum::response::IntoResponse;
use axum::{
    body::to_bytes,
    extract::{Path, Request},
    http::StatusCode,
    routing::{get, post},
    Json, Router,
};
use serde::{
    de::{Error, MapAccess, SeqAccess, Visitor},
    Deserialize, Deserializer,
};
use serde_json::Value;
use std::fmt;

struct Unique(Value);
struct Reader;
impl<'de> Deserialize<'de> for Unique {
    fn deserialize<D: Deserializer<'de>>(d: D) -> Result<Self, D::Error> {
        d.deserialize_any(Reader)
    }
}
impl<'de> Visitor<'de> for Reader {
    type Value = Unique;
    fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
        f.write_str("unique JSON keys")
    }
    fn visit_map<M: MapAccess<'de>>(self, mut map: M) -> Result<Unique, M::Error> {
        let mut out = serde_json::Map::new();
        while let Some(key) = map.next_key::<String>()? {
            if out.contains_key(&key) {
                return Err(M::Error::custom("duplicate"));
            }
            out.insert(key, map.next_value::<Unique>()?.0);
        }
        Ok(Unique(Value::Object(out)))
    }
    fn visit_seq<S: SeqAccess<'de>>(self, mut seq: S) -> Result<Unique, S::Error> {
        let mut out = vec![];
        while let Some(item) = seq.next_element::<Unique>()? {
            out.push(item.0)
        }
        Ok(Unique(Value::Array(out)))
    }
    fn visit_unit<E>(self) -> Result<Unique, E> {
        Ok(Unique(Value::Null))
    }
    fn visit_bool<E>(self, v: bool) -> Result<Unique, E> {
        Ok(Unique(v.into()))
    }
    fn visit_str<E>(self, v: &str) -> Result<Unique, E> {
        Ok(Unique(v.into()))
    }
    fn visit_i64<E>(self, v: i64) -> Result<Unique, E> {
        Ok(Unique(v.into()))
    }
    fn visit_u64<E>(self, v: u64) -> Result<Unique, E> {
        Ok(Unique(v.into()))
    }
    fn visit_f64<E>(self, v: f64) -> Result<Unique, E> {
        Ok(Unique(v.into()))
    }
}
async fn handle(Path(route): Path<String>, req: Request) -> (StatusCode, Json<Value>) {
    let reply = match to_bytes(req.into_body(), 50331648).await {
        Err(_) => Err(err("LIMIT", "")),
        Ok(bytes) => tokio::task::spawn_blocking(move || {
            let body = serde_json::from_slice::<Unique>(&bytes).map_err(|_| err("SHAPE", ""))?;
            execute(&route, &body.0)
        })
        .await
        .unwrap_or_else(|_| Err(err("SHAPE", ""))),
    };
    match reply {
        Ok(out) => (StatusCode::OK, Json(out)),
        Err(error) => {
            let status = match error["code"].as_str() {
                Some("LOCKED" | "REVISION") => 409,
                Some("LIMIT") => 413,
                _ => 422,
            };
            (StatusCode::from_u16(status).unwrap(), Json(error))
        }
    }
}
fn studio(name: &str) -> impl axum::response::IntoResponse {
    let mime = match name {
        "index.html" => "text/html; charset=utf-8",
        "app.js" => "text/javascript; charset=utf-8",
        "studio.css" => "text/css; charset=utf-8",
        "marea.json" | "card.json" | "corrections.json" => "application/json",
        _ => "",
    };
    let folder = std::env::var_os("STUDIO_DIR")
        .map(std::path::PathBuf::from)
        .unwrap_or_else(|| std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../studio"));
    let bytes = if mime.is_empty() {
        None
    } else {
        std::fs::read(folder.join(name)).ok()
    };
    (
        if bytes.is_some() {
            StatusCode::OK
        } else {
            StatusCode::NOT_FOUND
        },
        [
            ("content-type", mime),
            ("cache-control", "no-cache"),
            ("x-content-type-options", "nosniff"),
        ],
        bytes.unwrap_or_default(),
    )
}
pub fn router() -> Router {
    Router::new()
        .route("/", get(|| async { studio("index.html") }))
        .route(
            "/studio/{name}",
            get(|Path(name): Path<String>| async move { studio(&name).into_response() }),
        )
        .route("/v1/{*route}", post(handle))
        .route(
            "/openapi.json",
            get(|| async {
                Json(
                    serde_json::from_str::<Value>(include_str!("../specification/openapi.json"))
                        .unwrap(),
                )
            }),
        )
}
