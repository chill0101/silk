//! Extensions translate host-approved versioned controls into portable data.
use crate::{
    engine::{a, err, Reply},
    sdk::Result,
    Design, Error,
};
use serde_json::{json, Value as V};
use std::collections::HashMap;
pub fn compile_tokens(b: &V) -> Reply {
    fn resolve(v: &V, b: &V, chain: &mut Vec<String>, count: &mut usize) -> Reply {
        *count += 1;
        if *count > 32768 || chain.len() > 16 {
            return Err(err("LIMIT", "/tokens"));
        }
        match v {
            V::Object(obj) => {
                let mut out = json!({});
                for (key, x) in obj {
                    out[key] = resolve(x, b, chain, count)?
                }
                Ok(out)
            }
            V::Array(items) => Ok(V::Array(
                items
                    .iter()
                    .map(|x| resolve(x, b, chain, count))
                    .collect::<std::result::Result<Vec<_>, _>>()?,
            )),
            V::String(text) if text.starts_with('{') && text.ends_with('}') => {
                let name = &text[1..text.len() - 1];
                if chain.iter().any(|x| x == name) {
                    return Err(err("NESTING", "/tokens"));
                }
                let mut token = &b["tokens"];
                for k in name.split('.') {
                    token = token.get(k).ok_or_else(|| err("REFERENCE", "/tokens"))?;
                }
                let mut value = token.get("$value").ok_or_else(|| err("SHAPE", "/tokens"))?;
                if value["unit"] == b["draft"]["units"].as_str().unwrap_or("px") {
                    value = &value["value"];
                }
                chain.push(name.to_owned());
                let out = resolve(value, b, chain, count);
                chain.pop();
                out
            }
            _ => Ok(v.clone()),
        }
    }
    let rules = resolve(&b["draft"], b, &mut vec![], &mut 0)?;
    crate::load_rules(rules.to_string().as_bytes(), "json").map_err(|e| e.0)
}
#[derive(Debug, Clone)]
pub struct Asset {
    pub id: String,
    pub kind: String,
    pub sha256: String,
    pub data: Option<String>,
}
#[derive(Debug, Clone)]
pub struct RuleSet(V);
#[derive(Debug, Clone)]
pub struct AuditReport(pub V);
#[derive(Debug, Clone)]
pub struct ChangeSet(pub V);
impl RuleSet {
    pub fn from_bytes(data: &[u8], format: &str) -> Result<Self> {
        Ok(Self(crate::load_rules(data, format)?))
    }
    pub fn rules(&self) -> &V {
        &self.0
    }
    pub fn audit(&self, design: &Design, semantics: &V) -> Result<AuditReport> {
        Ok(AuditReport(design.audit(&self.0, semantics)?))
    }
    pub fn review(
        &self,
        design: &Design,
        semantics: &V,
        ids: &[&str],
        revision: u64,
        actor: Option<&str>,
    ) -> Result<ChangeSet> {
        Ok(ChangeSet(
            design.review(&self.0, semantics, ids, revision, actor)?,
        ))
    }
}
impl AuditReport {
    pub fn decision(&self) -> &str {
        self.0["decision"].as_str().unwrap_or("review")
    }
    pub fn findings(&self) -> &[V] {
        a(&self.0["findings"])
    }
    pub fn proposals(&self) -> &[V] {
        a(&self.0["proposals"])
    }
}
impl ChangeSet {
    pub fn design(&self) -> Result<Design> {
        Design::from_document(self.0["document"].clone())
    }
    pub fn after(&self) -> AuditReport {
        AuditReport(self.0["after"].clone())
    }
    pub fn conflicts(&self) -> &[V] {
        a(&self.0["conflicts"])
    }
}
type Extension = Box<dyn Fn(&V) -> Result<V> + Send + Sync>;
#[derive(Default)]
pub struct Registry {
    extensions: HashMap<(String, u64), Extension>,
}
impl Registry {
    pub fn register(
        &mut self,
        name: &str,
        version: u64,
        callback: impl Fn(&V) -> Result<V> + Send + Sync + 'static,
    ) -> Result<()> {
        let key = (name.to_owned(), version);
        if self.extensions.contains_key(&key) {
            return Err(err("DUPLICATE", "/extension").into());
        }
        self.extensions.insert(key, Box::new(callback));
        Ok(())
    }
    pub fn compile(&self, draft: &V, tokens: &V) -> Result<RuleSet> {
        let mut data = draft.clone();
        if let Some(rules) = data["rules"].as_array_mut() {
            for r in rules {
                if let Some(name) = r["extension"].as_str() {
                    let version = r["version"]
                        .as_u64()
                        .ok_or_else(|| err("SHAPE", "/extension"))?;
                    let extension = self
                        .extensions
                        .get(&(name.to_owned(), version))
                        .ok_or_else(|| err("REFERENCE", "/extension"))?;
                    *r = extension(r)?;
                }
            }
        }
        Ok(RuleSet(
            crate::execute("rules/compile", &json!({"draft":data,"tokens":tokens}))
                .map_err(Error)?,
        ))
    }
}

/// Read selectable text from a manual or an independently supplied OCR result.
pub fn excerpts(
    bytes: &[u8],
    source: &str,
    format: &str,
    ocr: Option<&dyn Fn(&[u8]) -> Result<String>>,
) -> Result<Vec<V>> {
    if bytes.len() > 24 * 1024 * 1024 {
        return Err(err("LIMIT", "/source").into());
    }
    let mut kind = "manual";
    let texts = match format {
        "pdf" => {
            let pdf = lopdf::Document::load_mem(bytes).map_err(|_| err("SHAPE", "/source"))?;
            if pdf.is_encrypted() {
                return Err(err("LOSS", "/source").into());
            }
            let pages = pdf.get_pages();
            if pages.len() > 64 {
                return Err(err("LIMIT", "/source").into());
            }
            pages
                .keys()
                .map(|n| pdf.extract_text(&[*n]).map_err(|_| err("LOSS", "/source")))
                .collect::<std::result::Result<Vec<_>, _>>()?
        }
        "png" | "jpeg" | "jpg" | "webp" => {
            kind = "ocr";
            vec![ocr.ok_or_else(|| err("OPERATION", "/ocr"))?(bytes)?]
        }
        "svg" | "eps" | "ai" => {
            let design = Design::from_bytes(bytes, crate::Format::parse(format)?)?;
            vec![crate::pipeline::nodes(design.document())
                .into_iter()
                .filter_map(|n| n["content"]["value"].as_str())
                .collect::<Vec<_>>()
                .join("\n")]
        }
        _ => vec![std::str::from_utf8(bytes)
            .map_err(|_| err("SHAPE", "/source"))?
            .trim_start_matches(char::from_u32(0xfeff).unwrap())
            .to_owned()],
    };
    let mut out = vec![];
    for (i, text) in texts.iter().enumerate() {
        let mut chars = text.chars();
        loop {
            let part: String = chars.by_ref().take(32768).collect();
            if part.is_empty() {
                break;
            }
            out.push(json!({"source":source,"kind":kind,"page":i+1,"text":part}));
            if out.len() > 64 {
                return Err(err("LIMIT", "/source").into());
            }
        }
    }
    if out.is_empty() {
        return Err(err("LOSS", "/source").into());
    }
    Ok(out)
}
