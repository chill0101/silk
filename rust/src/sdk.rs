//! Immutable design snapshots and bounded, application-owned edit sessions.
use crate::{engine::err, execute, validate};
use base64::{engine::general_purpose::STANDARD, Engine};
use serde_json::{json, Value};
use std::fmt;
#[cfg(not(target_arch = "wasm32"))]
use std::path::Path;

#[derive(Debug, Clone, PartialEq)]
pub struct Error(pub Value);
impl From<Value> for Error {
    fn from(v: Value) -> Self {
        Self(v)
    }
}
impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.0)
    }
}
impl std::error::Error for Error {}
impl From<std::io::Error> for Error {
    fn from(e: std::io::Error) -> Self {
        Self(json!({"code":"IO","message":e.to_string()}))
    }
}
pub type Result<T> = std::result::Result<T, Error>;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Format {
    Illustrator,
    Svg,
    Json,
    Pdf,
    Png,
    Jpeg,
    Webp,
}
impl Format {
    pub fn name(self) -> &'static str {
        match self {
            Self::Illustrator => "ai",
            Self::Svg => "svg",
            Self::Json => "json",
            Self::Pdf => "pdf",
            Self::Png => "png",
            Self::Jpeg => "jpeg",
            Self::Webp => "webp",
        }
    }
    pub fn parse(value: &str) -> Result<Self> {
        Ok(
            match value.trim_start_matches('.').to_ascii_lowercase().as_str() {
                "ai" | "eps" => Self::Illustrator,
                "svg" => Self::Svg,
                "json" => Self::Json,
                "pdf" => Self::Pdf,
                "png" => Self::Png,
                "jpg" | "jpeg" => Self::Jpeg,
                "webp" => Self::Webp,
                _ => return Err(err("OPERATION", "/format").into()),
            },
        )
    }
    #[cfg(not(target_arch = "wasm32"))]
    fn from_path(path: &Path) -> Result<Self> {
        Self::parse(path.extension().and_then(|v| v.to_str()).unwrap_or(""))
    }
}
#[derive(Debug, Clone)]
pub struct Export {
    pub data: Vec<u8>,
    pub media_type: String,
    pub losses: Vec<Value>,
}
#[derive(Debug, Clone)]
pub struct Design {
    pub(crate) document: Value,
    pub(crate) inspection: Value,
}

pub(crate) fn walk<'a>(ns: &'a Value, items: &mut Vec<&'a Value>) {
    for n in crate::engine::a(ns) {
        items.push(n);
        walk(&n["content"]["children"], items)
    }
}
impl Design {
    pub fn new(width: f64, height: f64) -> Result<Self> {
        Self::from_document(
            json!({"schemaVersion":"0.2.0","id":"design","revision":0,"unit":"px","assets":[],"styles":[],"resources":[],"components":[],"losses":[],"artboards":[{"id":"board","name":"Artboard","width":width,"height":height,"children":[]}]}),
        )
    }
    pub fn from_document(document: Value) -> Result<Self> {
        validate(&document).map_err(|c| err(c, "/document"))?;
        Ok(Self {
            document,
            inspection: json!({}),
        })
    }
    #[cfg(not(target_arch = "wasm32"))]
    pub fn open(path: impl AsRef<Path>) -> Result<Self> {
        let p = path.as_ref();
        if p.metadata()?.len() > 48 * 1024 * 1024 {
            return Err(err("LIMIT", "/data").into());
        }
        Self::from_bytes(&std::fs::read(p)?, Format::from_path(p)?)
    }
    pub fn from_bytes(bytes: &[u8], format: Format) -> Result<Self> {
        Self::import(bytes, format, false, "auto")
    }
    pub fn import(bytes: &[u8], format: Format, strict: bool, ai_source: &str) -> Result<Self> {
        if bytes.len() > 48 * 1024 * 1024
            || (!matches!(format, Format::Svg | Format::Json) && bytes.len() > 24 * 1024 * 1024)
        {
            return Err(err("LIMIT", "/data").into());
        }
        let utf8 = || {
            std::str::from_utf8(bytes)
                .map(|t| t.trim_start_matches('\u{feff}'))
                .map_err(|_| err("SHAPE", "/data"))
        };
        if format == Format::Json {
            return Self::from_document(
                serde_json::from_str(utf8()?).map_err(|_| err("SHAPE", "/data"))?,
            );
        }
        let mut req = json!({"format":format.name(),"strict":strict});
        req["data"] = if format == Format::Svg {
            utf8()?.into()
        } else {
            STANDARD.encode(bytes).into()
        };
        if format == Format::Illustrator {
            req["aiSource"] = ai_source.into()
        }
        let mut out = execute("import", &req)?;
        Ok(Self {
            document: out["document"].take(),
            inspection: if out["inspection"].is_object() {
                out["inspection"].take()
            } else {
                json!({})
            },
        })
    }
    pub fn document(&self) -> &Value {
        &self.document
    }
    pub fn inspection(&self) -> &Value {
        &self.inspection
    }
    pub fn revision(&self) -> u64 {
        crate::engine::f(&self.document["revision"]) as u64
    }
    pub fn components(&self) -> &[Value] {
        crate::engine::a(&self.document["components"])
    }
    pub fn layers(&self) -> Vec<&Value> {
        let mut items = Vec::new();
        for b in crate::engine::a(&self.document["artboards"]) {
            walk(&b["children"], &mut items)
        }
        items.retain(|n| n["content"]["type"] == "layer");
        items
    }
    pub fn assets(&self) -> Vec<crate::Asset> {
        crate::engine::a(&self.document["assets"])
            .iter()
            .map(|v| crate::Asset {
                id: v["id"].as_str().unwrap().into(),
                kind: v["kind"].as_str().unwrap().into(),
                sha256: v["sha256"].as_str().unwrap().into(),
                data: v["data"].as_str().map(String::from),
            })
            .collect()
    }
    pub fn measure(&self, semantics: &Value) -> Result<Value> {
        let mut req = json!({"document":self.document});
        if !semantics.is_null() {
            req["semantics"] = semantics.clone();
        }
        Ok(execute("geometry/measure", &req)?)
    }
    pub fn audit(&self, rules: &Value, semantics: &Value) -> Result<Value> {
        let mut req = json!({"document":self.document,"rules":rules});
        if !semantics.is_null() {
            req["semantics"] = semantics.clone();
        }
        Ok(execute("audit/run", &req)?)
    }
    pub fn review(
        &self,
        rules: &Value,
        semantics: &Value,
        ids: &[&str],
        base_revision: u64,
        approved_by: Option<&str>,
    ) -> Result<Value> {
        let mut req = json!({"document":self.document,"rules":rules,"proposals":ids,"baseRevision":base_revision});
        if !semantics.is_null() {
            req["semantics"] = semantics.clone();
        }
        let route = if let Some(actor) = approved_by {
            req["actor"] = actor.into();
            req["approved"] = true.into();
            "audit/apply"
        } else {
            "audit/preview"
        };
        Ok(execute(route, &req)?)
    }
    pub fn inspect(&self) -> Result<Value> {
        let mut boards = self.document["artboards"].clone();
        for b in boards.as_array_mut().unwrap() {
            b.as_object_mut().unwrap().remove("children");
        }
        let layers: Vec<_> = self.layers().into_iter().map(|n| &n["id"]).collect();
        let inventory = execute("assets/extract", &json!({"document":self.document}))?;
        Ok(
            json!({"id":self.document["id"],"revision":self.revision(),"unit":self.document["unit"],"layers":layers,"artboards":boards,"inspection":self.inspection,"losses":self.document["losses"],"inventory":inventory}),
        )
    }
    pub fn apply(&self, ops: &[Value], base_revision: u64) -> Result<Self> {
        self.change(ops, base_revision, false)
    }
    pub fn preview(&self, ops: &[Value]) -> Result<Self> {
        self.change(ops, self.revision(), true)
    }
    fn change(&self, ops: &[Value], base_revision: u64, dry: bool) -> Result<Self> {
        let mut out = execute(
            "operations",
            &json!({"document":self.document,"operations":ops,"baseRevision":base_revision,"dryRun":dry}),
        )?;
        Ok(Self {
            document: out["document"].take(),
            inspection: self.inspection.clone(),
        })
    }
    pub fn render(&self, format: Format, options: &Value) -> Result<Export> {
        let mut req = options.as_object().cloned().unwrap_or_default();
        req.insert("format".into(), format.name().into());
        req.insert("document".into(), self.document.clone());
        req.entry("artboard")
            .or_insert_with(|| self.document["artboards"][0]["id"].clone());
        req.entry("strict").or_insert(false.into());
        let out = execute("export", &Value::Object(req))?;
        let raw = crate::engine::s(&out["data"]);
        let data = if out["encoding"] == "base64" {
            STANDARD.decode(raw).map_err(|_| err("SHAPE", "/data"))?
        } else {
            raw.as_bytes().to_vec()
        };
        Ok(Export {
            data,
            media_type: crate::engine::s(&out["mediaType"]).into(),
            losses: crate::engine::a(&out["losses"]).to_vec(),
        })
    }
    #[cfg(not(target_arch = "wasm32"))]
    pub fn export(&self, path: impl AsRef<Path>) -> Result<Export> {
        let p = path.as_ref();
        let out = self.render(Format::from_path(p)?, &json!({}))?;
        std::fs::write(p, &out.data)?;
        Ok(out)
    }
}

pub struct Session {
    current: Design,
    undo: Vec<Design>,
    redo: Vec<Design>,
    limit: usize,
}
impl Session {
    pub fn new(design: Design) -> Self {
        Self {
            current: design,
            undo: vec![],
            redo: vec![],
            limit: 25,
        }
    }
    pub fn current(&self) -> &Design {
        &self.current
    }
    pub fn apply(&mut self, ops: &[Value], base_revision: u64) -> Result<&Design> {
        let next = self.current.apply(ops, base_revision)?;
        self.undo.push(std::mem::replace(&mut self.current, next));
        if self.undo.len() > self.limit {
            self.undo.remove(0);
        }
        self.redo.clear();
        Ok(&self.current)
    }
    fn restore(&mut self, undo: bool) -> Result<&Design> {
        let (source, dest) = if undo {
            (&mut self.undo, &mut self.redo)
        } else {
            (&mut self.redo, &mut self.undo)
        };
        let rev = self.current.revision() + 1;
        if rev > 2147483647 {
            return Err(err("LIMIT", "/revision").into());
        }
        let mut next = source.pop().ok_or_else(|| err("OPERATION", ""))?;
        next.document["revision"] = rev.into();
        dest.push(std::mem::replace(&mut self.current, next));
        Ok(&self.current)
    }
    pub fn undo(&mut self) -> Result<&Design> {
        self.restore(true)
    }
    pub fn redo(&mut self) -> Result<&Design> {
        self.restore(false)
    }
}
