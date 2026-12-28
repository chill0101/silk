//! Project-owned authority. Never accept the actor or the policy from command payloads.
use crate::{engine::err, execute, sdk::Result, Design};
use serde_json::{json, Value as V};
use std::collections::{HashSet, VecDeque};

pub struct Workspace {
    doc: V,
    policy: V,
    undo: VecDeque<V>,
    redo: VecDeque<V>,
    journal: VecDeque<V>,
}
fn fields(action: &str) -> Option<&'static [&'static str]> {
    Some(match action {
        "summary" | "audit" | "undo" | "redo" => &[],
        "brief" | "externalBrief" => &["offset"],
        "crop" => &["finding"],
        "context" => &["offset", "limit"],
        "approve" | "preview" => &["proposals"],
        "reject" => &["proposal", "reason"],
        "edit" => &["operations"],
        "fill" => &["changes"],
        "publish" => &["artboard", "format"],
        _ => return None,
    })
}
fn limited(queue: &mut VecDeque<V>, entry: V, max: usize) {
    if queue.len() >= max {
        queue.pop_front();
    }
    queue.push_back(entry)
}
fn blockers(report: &V) -> HashSet<(&str, &str)> {
    crate::engine::a(&report["findings"])
        .iter()
        .filter(|f| {
            f["severity"] == "error" && matches!(f["status"].as_str(), Some("fail" | "unknown"))
        })
        .map(|f| (f["id"].as_str().unwrap(), f["status"].as_str().unwrap()))
        .collect()
}
impl Workspace {
    pub fn new(design: Design, policy: V) -> Result<Self> {
        let allowed = ["rules", "grants", "semantics", "slots", "context", "mode"];
        if !policy.as_object().is_some_and(|o| {
            o.keys().all(|k| allowed.contains(&k.as_str()))
                && o.contains_key("rules")
                && o.contains_key("grants")
        }) || policy
            .get("mode")
            .is_some_and(|m| !matches!(m.as_str(), Some("strict" | "warn" | "review")))
        {
            return Err(err("SHAPE", "/policy").into());
        }
        if !policy["grants"].as_object().is_some_and(|o| {
            o.iter().all(|(k, v)| {
                !k.trim().is_empty()
                    && v.as_array().is_some_and(|arr| {
                        arr.iter().all(|a| a.as_str().and_then(fields).is_some())
                    })
            })
        }) {
            return Err(err("SHAPE", "/grants").into());
        }
        let this = Self {
            doc: design.document().clone(),
            policy,
            undo: VecDeque::new(),
            redo: VecDeque::new(),
            journal: VecDeque::new(),
        };
        execute("audit/run", &this.input(&this.doc))?;
        if let Some(slots) = this.policy.get("slots") {
            execute(
                "templates/apply",
                &json!({"document":this.doc,"baseRevision":this.doc["revision"],"changes":[],"slots":slots,"dryRun":true}),
            )?;
        }
        Ok(this)
    }
    fn policy_id(&self) -> String {
        let mut policy = self.policy.clone();
        policy.as_object_mut().unwrap().remove("grants");
        crate::campaign::fingerprint(&json!({"workspacePolicy":policy}))
    }
    /// Private host checkpoint. Store outside the project export.
    pub fn checkpoint(&self, project: &str) -> Result<V> {
        if project.trim().is_empty() || project.chars().count() > 256 {
            return Err(err("SHAPE", "/project").into());
        }
        let mut data = json!({"profile":"workspace/1","project":project,"policy":self.policy_id(),"document":self.doc,"undo":self.undo,"redo":self.redo,"journal":self.journal});
        data["checksum"] = json!(crate::campaign::fingerprint(&json!({"checkpoint":data})));
        Ok(data)
    }
    /// Restore only from host-owned storage. Access grants come from current policy.
    pub fn restore(project: &str, mut saved: V, policy: V) -> Result<Self> {
        if project.trim().is_empty()
            || project.chars().count() > 256
            || saved["profile"] != "workspace/1"
            || !saved.as_object().is_some_and(|o| {
                o.len() == 8
                    && [
                        "profile", "project", "policy", "document", "undo", "redo", "journal",
                        "checksum",
                    ]
                    .iter()
                    .all(|k| o.contains_key(*k))
            })
        {
            return Err(err("SHAPE", "/checkpoint").into());
        }
        let checksum = saved.as_object_mut().unwrap().remove("checksum").unwrap();
        if saved["project"] != project
            || checksum != crate::campaign::fingerprint(&json!({"checkpoint":saved}))
        {
            return Err(err("REVISION", "/checkpoint").into());
        }
        let mut host = Self::new(Design::from_document(saved["document"].take())?, policy)?;
        if saved["policy"] != host.policy_id() {
            return Err(err("REVISION", "/policy").into());
        }
        for (name, q, max) in [
            ("undo", &mut host.undo, 25),
            ("redo", &mut host.redo, 25),
            ("journal", &mut host.journal, 256),
        ] {
            let entries = saved[name]
                .as_array_mut()
                .filter(|v| v.len() <= max)
                .ok_or_else(|| err("LIMIT", "/checkpoint"))?;
            for entry in entries.drain(..) {
                if !entry.is_object() {
                    return Err(err("SHAPE", "/checkpoint").into());
                }
                if name != "journal" {
                    crate::validate(&entry).map_err(|code| err(code, "/document"))?;
                    if entry["id"] != host.doc["id"]
                        || crate::engine::f(&entry["revision"])
                            >= crate::engine::f(&host.doc["revision"])
                    {
                        return Err(err("REVISION", "/history").into());
                    }
                }
                q.push_back(entry);
            }
        }
        Ok(host)
    }
    pub fn snapshot(&self) -> &V {
        &self.doc
    }
    pub fn journal(&self) -> &VecDeque<V> {
        &self.journal
    }
    fn input(&self, doc: &V) -> V {
        let mut base = json!({"document":doc,"rules":self.policy["rules"]});
        for k in ["semantics", "context"] {
            if let Some(value) = self.policy.get(k) {
                base[k] = value.clone();
            }
        }
        base
    }
    pub fn call(&mut self, actor: &str, action: &str, req: &V) -> Result<V> {
        if !crate::engine::a(&self.policy["grants"][actor])
            .iter()
            .any(|a| a == action)
        {
            return Err(err("LOCKED", "/permission").into());
        }
        let keys = fields(action).ok_or_else(|| err("LOCKED", "/permission"))?;
        if !req.as_object().is_some_and(|o| {
            o.keys()
                .all(|k| k == "baseRevision" || keys.contains(&k.as_str()))
        }) {
            return Err(err("SHAPE", "/request").into());
        }
        let rev = self.doc["revision"].as_u64().unwrap();
        if req["baseRevision"].as_u64() != Some(rev) {
            return Err(err("REVISION", "/baseRevision").into());
        }
        let mut base = self.input(&self.doc);
        if action == "context" {
            for k in keys {
                if let Some(value) = req.get(*k) {
                    base[*k] = value.clone();
                }
            }
            return Ok(execute("agent/context", &base)?);
        }
        let report = execute("audit/run", &base)?;
        match action {
            "summary" => {
                return Ok(
                    json!({"revision":rev,"decision":report["decision"],"coverage":report["coverage"]}),
                )
            }
            "brief" | "externalBrief" => return brief(&report, req),
            "audit" => return Ok(report),
            "reject" => {
                if !matches!(
                    req["reason"].as_str(),
                    Some("wrongTarget" | "conflict" | "manualEdit" | "other")
                ) {
                    return Err(err("SHAPE", "/reason").into());
                }
                if !crate::engine::a(&report["proposals"])
                    .iter()
                    .any(|p| p["id"] == req["proposal"])
                {
                    return Err(err("REFERENCE", "/proposal").into());
                }
                let entry = json!({"actor":actor,"action":action,"revision":rev,"proposal":req["proposal"],"reason":req["reason"],"record":report["record"],"decision":report["decision"]});
                limited(&mut self.journal, entry.clone(), 256);
                return Ok(entry);
            }
            "crop" => {
                let f = crate::engine::a(&report["findings"])
                    .iter()
                    .find(|f| {
                        f["id"] == req["finding"]
                            && matches!(f["status"].as_str(), Some("fail" | "unknown"))
                            && f["box"].is_array()
                    })
                    .ok_or_else(|| err("REFERENCE", "/finding"))?;
                if !(2..4)
                    .all(|i: usize| (1.0..=512.0).contains(&f["box"][i].as_f64().unwrap_or(0.0)))
                {
                    return Err(err("LIMIT", "/finding").into());
                }
                return Ok(execute(
                    "export",
                    &json!({"document":self.doc,"format":"png","strict":true,"artboard":f["artboard"],"region":f["box"]}),
                )?);
            }
            "publish" => {
                if report["decision"] != "approved"
                    || !matches!(req["format"].as_str(), Some("png" | "pdf" | "webp" | "jpg"))
                {
                    return Err(err("LOCKED", "/publication").into());
                }
                if crate::engine::a(&self.doc["artboards"]).len() > 1
                    && !crate::engine::a(&report["findings"]).iter().any(|f| {
                        f["status"] == "pass"
                            && f["artboard"].is_string()
                            && f["artboard"] == req["artboard"]
                    })
                {
                    return Err(err("LOCKED", "/artboard").into());
                }
                let output = execute(
                    "export",
                    &json!({"document":self.doc,"artboard":req["artboard"],"format":req["format"],"strict":true}),
                )?;
                limited(
                    &mut self.journal,
                    json!({"actor":actor,"action":action,"revision":rev,"record":report["record"],"format":req["format"],"artboard":req["artboard"]}),
                    256,
                );
                return Ok(output);
            }
            _ => (),
        }
        if rev >= 2147483647 && action != "preview" {
            return Err(err("LIMIT", "/revision").into());
        }
        let candidate = match action {
            "approve" | "preview" => {
                base["proposals"] = req["proposals"].clone();
                base["baseRevision"] = rev.into();
                if action == "preview" {
                    let mut result = execute("audit/preview", &base)?;
                    result.as_object_mut().unwrap().remove("document");
                    return Ok(result);
                }
                base["approved"] = true.into();
                base["actor"] = actor.into();
                execute("audit/apply", &base)?["document"].take()
            }
            "edit" | "fill" => {
                let mut input = req.clone();
                input["document"] = self.doc.clone();
                input["dryRun"] = false.into();
                let route = if action == "fill" {
                    if crate::engine::a(&self.policy["slots"]).is_empty()
                        || crate::engine::a(&req["changes"]).is_empty()
                    {
                        return Err(err("LOCKED", "/slots").into());
                    }
                    input["slots"] = self.policy["slots"].clone();
                    "templates/apply"
                } else {
                    "operations"
                };
                execute(route, &input)?["document"].take()
            }
            "undo" | "redo" => {
                let history = if action == "undo" {
                    &self.undo
                } else {
                    &self.redo
                };
                let mut prev = history
                    .back()
                    .ok_or_else(|| err("REFERENCE", "/history"))?
                    .clone();
                prev["revision"] = (rev + 1).into();
                prev
            }
            _ => return Err(err("LOCKED", "/permission").into()),
        };
        let after = execute("audit/run", &self.input(&candidate))?;
        if self.policy["mode"].as_str().unwrap_or("strict") == "strict"
            && (!blockers(&after).is_subset(&blockers(&report))
                || (report["decision"] == "approved" && after["decision"] != "approved"))
        {
            return Err(err("LOCKED", "/policy").into());
        }
        match action {
            "undo" => {
                self.undo.pop_back();
            }
            "redo" => {
                self.redo.pop_back();
            }
            _ => self.redo.clear(),
        }
        let old = std::mem::replace(&mut self.doc, candidate);
        limited(
            if action == "undo" {
                &mut self.redo
            } else {
                &mut self.undo
            },
            old,
            25,
        );
        let mut entry = json!({"actor":actor,"action":action,"baseRevision":rev,"revision":self.doc["revision"],"before":report["record"],"after":after["record"],"decision":after["decision"]});
        if action == "approve" {
            entry["proposals"] = req["proposals"].clone();
        }
        limited(&mut self.journal, entry.clone(), 256);
        Ok(entry)
    }
}

fn numeric(v: &V) -> V {
    if v.is_number() {
        return v.clone();
    }
    if !v.is_object() {
        return V::Null;
    }
    let mut out = json!({});
    for key in [
        "min",
        "max",
        "exact",
        "minimum",
        "preferred",
        "tolerance",
        "left",
        "right",
        "top",
        "bottom",
        "step",
    ] {
        if v[key].is_number() || v[key].is_object() {
            out[key] = numeric(&v[key]);
        }
    }
    out
}
fn brief(report: &V, req: &V) -> Result<V> {
    let offset = match req.get("offset") {
        None => 0,
        Some(v) => v
            .as_u64()
            .filter(|x| *x <= 100000)
            .ok_or_else(|| err("SHAPE", "/offset"))? as usize,
    };
    let all = crate::engine::a(&report["findings"]);
    let page:Vec<_>=all.iter().enumerate().skip(offset).take(25).map(|(i,f)|json!({
 "ref":format!("f{i}"),"check":f["expected"]["check"],"units":f["units"],"status":f["status"],
 "severity":f["severity"],"observed":numeric(&f["observed"]),"limits":numeric(&f["expected"])
 })).collect();
    Ok(
        json!({"revision":report["revision"],"decision":report["decision"],"findings":page,"next":(offset+25<all.len()).then_some(offset+25)}),
    )
}
impl Workspace {
    /// The host configures both the transport and whether disclosure is external.
    pub fn advise(
        &mut self,
        actor: &str,
        request: &V,
        model: &str,
        remote: bool,
        provider: impl FnOnce(&V) -> Result<V>,
    ) -> Result<V> {
        if model.trim().is_empty() || model.chars().count() > 120 {
            return Err(err("SHAPE", "/model").into());
        }
        let data = self.call(
            actor,
            if remote { "externalBrief" } else { "brief" },
            request,
        )?;
        let response = provider(&data)?;
        let notes = response
            .as_array()
            .filter(|n| n.len() <= 25)
            .ok_or_else(|| err("SHAPE", "/notes"))?;
        for note in notes {
            if !note.as_object().is_some_and(|v| v.len() == 4)
                || !crate::engine::a(&data["findings"])
                    .iter()
                    .any(|f| f["ref"] == note["ref"])
                || !matches!(
                    note["kind"].as_str(),
                    Some("observation" | "hypothesis" | "suggestion")
                )
                || !note["confidence"]
                    .as_f64()
                    .is_some_and(|n| (0.0..=1.0).contains(&n))
                || !note["text"]
                    .as_str()
                    .is_some_and(|s| !s.trim().is_empty() && s.chars().count() <= 1024)
            {
                return Err(err("SHAPE", "/notes").into());
            }
        }
        Ok(json!({"measurements":data,"model":model,"remote":remote,"notes":response}))
    }
}
