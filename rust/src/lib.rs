#![recursion_limit = "256"]
mod feedback;
mod manual;
mod corrections;
mod identity;
mod measure;
mod spatial;
use serde_json::Value;
use std::collections::{HashMap, HashSet};
use std::sync::OnceLock;

pub const SCHEMA: &str = include_str!("../specification/model.schema.json");
static CHECK: OnceLock<jsonschema::Validator> = OnceLock::new();
type ResultCode = Result<(), &'static str>;

fn walk(
    nodes: &Value,
    component: bool,
    depth: usize,
    seen: &mut HashSet<String>,
    resource: bool,
    refs: &mut Vec<(String, &'static str)>,
) -> ResultCode {
    if let Some(items) = nodes.as_array() {
        for n in items {
            if depth > 32 {
                return Err("LIMIT");
            }
            if !seen.insert(n["id"].as_str().unwrap().to_owned()) {
                return Err("DUPLICATE");
            }
            let c = &n["content"];
            if component && c["type"] == "instance" {
                return Err("NESTING");
            }
            if c["type"] == "path" && c["commands"][0]["type"] != "M" {
                return Err("PATH");
            }
            for field in ["mask", "clipPath"] {
                if let Some(id) = n[field].as_str() {
                    if resource {
                        return Err("NESTING");
                    }
                    refs.push((id.to_owned(), field));
                }
            }
            for cmd in engine::a(&c["commands"]) {
                if cmd["type"] == "A" {
                    let p = engine::a(&cmd["points"]);
                    if engine::f(&p[0]) < 0.
                        || engine::f(&p[1]) < 0.
                        || !p[3..5].iter().all(|x| matches!(engine::f(x), 0. | 1.))
                    {
                        return Err("PATH");
                    }
                }
            }
            if let Some(k) = n["origin"]["source"].as_str() {
                refs.push((k.to_owned(), "source"));
            }
            for (field, kind) in [
                ("style", "styles"),
                ("component", "components"),
                ("asset", "image"),
                ("source", "source"),
            ] {
                if let Some(k) = c[field].as_str() {
                    refs.push((k.to_owned(), kind));
                }
            }
            walk(&c["children"], component, depth + 1, seen, resource, refs)?;
        }
    }
    Ok(())
}
pub fn validate(doc: &Value) -> ResultCode {
    let check = CHECK
        .get_or_init(|| jsonschema::validator_for(&serde_json::from_str(SCHEMA).unwrap()).unwrap());
    if !check.is_valid(doc) {
        return Err("SHAPE");
    }
    let mut seen = HashSet::from([doc["id"].as_str().unwrap().to_owned()]);
    let mut kinds = HashMap::new();
    let mut refs = Vec::new();
    for collection in ["styles", "assets", "components", "artboards"] {
        for item in doc[collection].as_array().unwrap() {
            let id = item["id"].as_str().unwrap();
            if !seen.insert(id.to_owned()) {
                return Err("DUPLICATE");
            }
            kinds.insert(id, item["kind"].as_str().unwrap_or(collection));
        }
    }
    for collection in ["components", "artboards"] {
        for item in doc[collection].as_array().unwrap() {
            walk(
                &item["children"],
                collection == "components",
                1,
                &mut seen,
                false,
                &mut refs,
            )?;
        }
    }
    for item in engine::a(&doc["resources"]) {
        let id = engine::s(&item["id"]);
        if !seen.insert(id.to_owned()) {
            return Err("DUPLICATE");
        }
        kinds.insert(
            id,
            if item["stops"].is_array() {
                "gradient"
            } else {
                engine::s(&item["type"])
            },
        );
        walk(&item["children"], true, 1, &mut seen, true, &mut refs)?;
    }
    for style in engine::a(&doc["styles"]) {
        for paint in [&style["fill"], &style["stroke"]["color"]] {
            if let Some(id) = paint["ref"].as_str() {
                refs.push((id.to_owned(), "gradient"))
            }
        }
    }
    for asset in engine::a(&doc["assets"]) {
        if let Some(data) = asset["data"].as_str() {
            if asset["kind"] != "image"
                || svg_advanced::embedded(data).ok().as_deref() != asset["sha256"].as_str()
            {
                return Err("SHAPE");
            }
        }
    }
    for (id, kind) in refs {
        if kinds.get(id.as_str()) != Some(&kind) {
            return Err("REFERENCE");
        }
    }
    pipeline::bindings(doc)?;
    for loss in doc["losses"].as_array().unwrap() {
        if let Some(id) = loss["target"].as_str() {
            if !seen.contains(id) {
                return Err("REFERENCE");
            }
        }
    }
    Ok(())
}
pub mod agent;
mod appearance;
mod engine;
mod illustrator;
mod media;
mod pipeline;
mod portable;
mod vector_pdf;
mod scene;
mod svg;
pub use engine::execute;
#[cfg(feature = "server")]
pub mod api;
mod svg_advanced;
mod svg_geometry;
mod svg_reader;

#[cfg(target_arch = "wasm32")]
#[wasm_bindgen::prelude::wasm_bindgen]
pub fn request(route: &str, body: &str) -> String {
    let response = serde_json::from_str(body)
        .map_err(|_| engine::err("SHAPE", ""))
        .and_then(|v| execute(route, &v));
    match response {
        Ok(v) | Err(v) => v.to_string(),
    }
}
mod sdk;
mod workspace;
pub use workspace::Workspace;
pub use sdk::{Design, Error, Export, Format, Session};
pub mod project;
pub use project::Project;
mod audit;
pub use audit::load_rules;
mod frames;

#[cfg(target_arch = "wasm32")]
#[wasm_bindgen::prelude::wasm_bindgen]
pub fn pack_project(document: &str, metadata: &str) -> Result<Vec<u8>, String> {
    let d = serde_json::from_str(document).map_err(|_| "SHAPE")?;
    let mut project = Project::new(Design::from_document(d).map_err(|e| e.to_string())?);
    project.metadata = serde_json::from_str(metadata).map_err(|_| "SHAPE")?;
    if !project.metadata.is_object() {
        return Err("SHAPE".into());
    }
    project.to_bytes().map_err(|e| e.to_string())
}
#[cfg(target_arch = "wasm32")]
#[wasm_bindgen::prelude::wasm_bindgen]
pub fn unpack_project(data: &[u8]) -> Result<String, String> {
    let p = Project::from_bytes(data).map_err(|e| e.to_string())?;
    Ok(serde_json::json!({"document":p.design.document(),"metadata":p.metadata,"changed":p.changed}).to_string())
}
mod template;
pub use template::Template;
mod policy;
mod workflows;
mod layout;
mod campaign;
pub use campaign::CampaignPages;
pub use policy::{excerpts, Asset, AuditReport, ChangeSet, Registry, RuleSet};
