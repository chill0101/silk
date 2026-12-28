//! Human-readable feedback without copying artwork text into messages.
use serde_json::Value as V;
use std::{collections::HashMap, sync::LazyLock};
static CAT: LazyLock<V> =
    LazyLock::new(|| serde_json::from_str(include_str!("../specification/feedback.json")).unwrap());
fn s(v: &V) -> &str {
    v.as_str().unwrap_or("")
}
fn number(v: f64) -> String {
    let t = format!("{v:.6}");
    let t = t.trim_end_matches('0').trim_end_matches('.');
    if t == "-0" {
        "0".into()
    } else {
        t.into()
    }
}
fn metric(r: &V, v: f64, unit: &str, rule: &V) -> String {
    let mut parts = vec![];
    let inc = rule["inclusive"] != false
        || (r["min"].is_number() && r["min"].as_f64() == r["max"].as_f64());
    for (key, symbol) in [
        ("exact", "="),
        ("min", if inc { "≥" } else { ">" }),
        ("max", if inc { "≤" } else { "<" }),
        ("minimum", "≥"),
    ] {
        if let Some(n) = r[key].as_f64() {
            parts.push(format!("{symbol} {}", number(n)));
        }
    }
    let mut detail = format!("{}{unit}", number(v));
    if !parts.is_empty() {
        detail += &format!(" (guía {}{unit})", parts.join(" y "));
    }
    if let Some(t) = rule["tolerance"].as_f64().filter(|x| *x != 0.) {
        detail += &format!(" · tolerancia {}{unit}", number(t))
    }
    detail
}
fn describe(f: &V) -> (String, V) {
    let rule = &f["expected"];
    let kind = s(&rule["check"]);
    let labels = &CAT["checks"][kind];
    let status = s(&f["status"]);
    let mut head = format!("{} · {}", s(&labels[0]), s(&CAT["status"][status]));
    if let Some(msg) = CAT["reason"][s(&f["reason"])].as_str() {
        return (format!("{head}. {msg}"), V::Null);
    }
    if status == "unknown" {
        let group = match kind {
            "fontSize" | "fontWeight" | "fontFamily" | "leading" | "characters" | "noOverflow"
            | "requiredText" | "textPattern" => "text",
            "all" | "any" | "not" => "logic",
            _ if rule.get("other").is_some() => "relation",
            _ => kind,
        };
        let missing = &CAT["missing"];
        return (
            format!(
                "{head}. {}",
                s(missing.get(group).unwrap_or(&missing["default"]))
            ),
            V::Null,
        );
    }
    let unit = match s(&labels[2]) {
        "length" => format!(" {}", s(&f["units"])),
        "area" => format!(" {}²", s(&f["units"])),
        "" => String::new(),
        u => format!(" {u}"),
    };
    let obs = &f["observed"];
    if kind == "edgeDistances" && obs.is_object() {
        for edge in ["left", "right", "top", "bottom"] {
            if let (Some(bounds), Some(v)) = (rule.get(edge), obs[edge].as_f64()) {
                head += &format!(
                    ". Margen {} {}",
                    s(&CAT["edges"][edge]),
                    metric(bounds, v, &unit, rule)
                );
            }
        }
    } else if let Some(v) = obs.as_f64() {
        head += &format!(" · {}", metric(rule, v, &unit, rule));
    }
    (
        head + ".",
        if status == "fail" {
            labels[1].clone()
        } else {
            V::Null
        },
    )
}
pub fn enrich(findings: &mut [V], proposals: &mut [V], revision: &V) {
    let mut index = HashMap::new();
    for f in findings {
        let (msg, tip) = describe(f);
        f["explanation"] = V::String(msg);
        f["suggestion"] = tip;
        index.insert(s(&f["id"]), &f["explanation"]);
    }
    for p in proposals {
        p["baseRevision"] = revision.clone();
        if p.get("findingId").is_none() {
            p["findingId"] = p["id"].clone();
        }
        p["reason"] = index[s(&p["findingId"])].clone();
        p["action"] = CAT["action"][s(&p["type"])].clone();
    }
}
