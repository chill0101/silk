//! Slot policy owned by the embedding application.
use crate::{engine::*, pipeline::nodes, sdk::Result, Design};
use serde_json::{json, Value as V};
use std::collections::{HashMap, HashSet};
pub struct Template {
    design: Design,
    slots: V,
}
impl Template {
    pub fn new(design: Design, slots: V) -> Result<Self> {
        let t = Self { design, slots };
        t.preview(&[], t.design.revision())?;
        Ok(t)
    }
    pub fn design(&self) -> &Design {
        &self.design
    }
    fn edit(&self, changes: &[V], revision: u64, preview: bool) -> Result<Design> {
        let mut result = execute(
            "templates/apply",
            &json!({"document":self.design.document(),"slots":self.slots,"baseRevision":revision,"dryRun":preview,"changes":changes}),
        )?;
        Ok(Design {
            document: result["document"].take(),
            inspection: self.design.inspection().clone(),
        })
    }
    pub fn preview(&self, changes: &[V], revision: u64) -> Result<Design> {
        self.edit(changes, revision, true)
    }
    pub fn apply(&mut self, changes: &[V], revision: u64) -> Result<&Design> {
        self.design = self.edit(changes, revision, false)?;
        Ok(&self.design)
    }
}
pub fn apply_slots(b: &V) -> Reply {
    let mut d = b["document"].clone();
    if f(&d["revision"]) != f(&b["baseRevision"]) {
        return Err(err("REVISION", "/baseRevision"));
    }
    let slots: HashMap<_, _> = a(&b["slots"]).iter().map(|x| (s(&x["id"]), x)).collect();
    if slots.len() != a(&b["slots"]).len()
        || slots
            .values()
            .map(|v| s(&v["target"]))
            .collect::<HashSet<_>>()
            .len()
            != slots.len()
    {
        return Err(err("DUPLICATE", "/slots"));
    }
    let changes = a(&b["changes"]);
    if changes
        .iter()
        .map(|v| s(&v["slot"]))
        .collect::<HashSet<_>>()
        .len()
        != changes.len()
    {
        return Err(err("DUPLICATE", "/changes"));
    }
    let ids: HashSet<_> = nodes(&d).iter().map(|n| s(&n["id"])).collect();
    if slots.values().any(|slot| !ids.contains(s(&slot["target"]))) {
        return Err(err("REFERENCE", "/slots"));
    }
    let mut changed = vec![];
    for item in changes {
        let slot = slots
            .get(s(&item["slot"]))
            .filter(|slot| a(&slot["actions"]).contains(&item["action"]))
            .ok_or_else(|| err("LOCKED", "/slots"))?;
        let key = &slot["target"];
        if item["action"] == "replace" {
            if !matches!(s(&slot["type"]), "logo" | "background" | "image" | "group")
                || item["source"].is_null()
            {
                return Err(err("SHAPE", "/changes"));
            }
            let source = &item["source"];
            let kind = if nodes(source)
                .iter()
                .any(|n| n["content"]["type"] == "image")
            {
                "image"
            } else {
                "vector"
            };
            if !slot["accept"].is_null() && !a(&slot["accept"]).contains(&json!(kind)) {
                return Err(err("LOCKED", "/accept"));
            }
            if !slot["size"].is_null()
                && ["width", "height"]
                    .iter()
                    .enumerate()
                    .any(|(i, k)| f(&slot["size"][i]) != f(&source["artboards"][0][*k]))
            {
                return Err(err("SHAPE", "/size"));
            }
            d = crate::frames::change(
                "frames/replace",
                &json!({"document":d,"source":source,"target":key,"baseRevision":d["revision"]}),
            )?["document"]
                .take();
        } else {
            if !matches!(s(&slot["type"]), "text" | "selector") || item["value"].is_null() {
                return Err(err("SHAPE", "/changes"));
            }
            if (!slot["variants"].is_null() || slot["type"] == "selector")
                && !a(&slot["variants"]).contains(&item["value"])
            {
                return Err(err("LOCKED", "/variants"));
            }
            if s(&item["value"]).chars().count()
                > slot["maxLength"].as_f64().unwrap_or(65536.) as usize
            {
                return Err(err("LIMIT", "/value"));
            }
            d=core("operations",&json!({"document":d,"baseRevision":d["revision"],"dryRun":true,"operations":[{"type":"setText","target":key,"value":item["value"]}]}))?["document"].take();
        }
        changed.push(key);
    }
    if !changed.is_empty() {
        let rev = f(&b["baseRevision"]) as u64 + u64::from(b["dryRun"] == false);
        if rev > 2147483647 {
            return Err(err("LIMIT", "/document/revision"));
        }
        d["revision"] = json!(rev);
    }
    Ok(json!({"document":d,"changed":changed,"simulated":b["dryRun"]}))
}
