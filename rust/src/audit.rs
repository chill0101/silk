//! Deterministic design checks. Inputs are validated by the shared schema.
use crate::{
    engine::*,
    measure::{measure, rect},
    spatial,
};
use serde_json::{json, Value as V};
use std::collections::HashSet;
const EDGES: [&str; 4] = ["left", "top", "right", "bottom"];
const EPS: f64 = 1e-6;
fn px(u: &str) -> f64 {
    match u {
        "mm" => 96. / 25.4,
        "pt" => 96. / 72.,
        _ => 1.,
    }
}
fn test(x: f64, r: &V, t: f64, inc: bool) -> Result<bool, V> {
    let lo = r["exact"]
        .as_f64()
        .or(r["min"].as_f64())
        .unwrap_or(f64::NEG_INFINITY);
    let hi = r["exact"]
        .as_f64()
        .or(r["max"].as_f64())
        .unwrap_or(f64::INFINITY);
    let pref = r["preferred"].as_f64().unwrap_or(lo);
    if lo > hi
        || pref < lo
        || pref > hi
        || (!r["exact"].is_null() && (!r["min"].is_null() || !r["max"].is_null()))
    {
        return Err(err("SHAPE", "/rules"));
    }
    Ok(if inc || lo == hi {
        x >= lo - t - EPS && x <= hi + t + EPS
    } else {
        x > lo - t && x < hi + t
    })
}
fn pos([x, y, w, h]: [f64; 4], axis: &V) -> f64 {
    match axis.as_str().unwrap_or("") {
        "left" => x,
        "right" => x + w,
        "top" => y,
        "bottom" => y + h,
        "centerY" => y + h / 2.,
        _ => x + w / 2.,
    }
}
fn propose(row: &V, r: &V, observed: &V, scale: [f64; 2]) -> Option<V> {
    if row["locked"] == true || r["proposal"] != "translate" {
        return None;
    }
    let [aa, b, c, d] = std::array::from_fn(|i| f(&row["parent"][i]));
    let det = aa * d - b * c;
    if det.abs() < EPS {
        return None;
    }
    let mut delta = [0., 0.];
    for (i, key) in EDGES.iter().enumerate() {
        let Some(spec) = r.get(*key) else { continue };
        let value = f(&observed[*key]);
        let desired = spec["preferred"]
            .as_f64()
            .or(spec["exact"].as_f64())
            .unwrap_or_else(|| {
                value
                    .max(spec["min"].as_f64().unwrap_or(f64::NEG_INFINITY))
                    .min(spec["max"].as_f64().unwrap_or(f64::INFINITY))
            });
        delta[i % 2] = (desired - value) * scale[i % 2] * if i < 2 { 1. } else { -1. };
    }
    let [x, y] = delta;
    let mut m = row["transform"].clone();
    m[4] = json!(f(&m[4]) + (d * x - c * y) / det);
    m[5] = json!(f(&m[5]) + (aa * y - b * x) / det);
    Some(
        json!({"id":format!("{}/{}",s(&r["id"]),s(&row["id"])),"type":"translate","target":row["id"],"space":"artboard","delta":delta,"requiresApproval":true,"operations":[{"type":"setTransform","target":row["id"],"transform":m}]}),
    )
}
fn matches(row: &V, q: &V, ctx: &V, alias: &V) -> bool {
    q.as_object().is_none_or(|obj| {
        obj.iter().all(|(k, v)| match k.as_str() {
            "brand" | "format" => ctx[k] == *v,
            "artboard" => v == alias || row[k] == *v,
            _ => row[k] == *v,
        })
    })
}
pub(crate) fn valid_date(x: &str) -> bool {
    if x.len() != 10 || !x.is_ascii() || &x[4..5] != "-" || &x[7..8] != "-" {
        return false;
    }
    let y = x[..4].parse::<usize>().unwrap_or(0);
    let m = x[5..7].parse::<usize>().unwrap_or(0);
    let day = x[8..].parse::<usize>().unwrap_or(0);
    let feb = if y % 4 == 0 && (y % 100 != 0 || y % 400 == 0) {
        29
    } else {
        28
    };
    y > 0
        && day > 0
        && day
            <= [0, 31, feb, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
                .get(m)
                .copied()
                .unwrap_or(0)
}
fn status(value: bool) -> &'static str {
    if value {
        "pass"
    } else {
        "fail"
    }
}
pub(crate) fn evaluate(b: &V) -> Reply {
    let d = &b["document"];
    let book = &b["rules"];
    let sem = &b["semantics"];
    let ctx = &b["context"];
    let texts: std::collections::HashMap<_, _> = crate::pipeline::nodes(d)
        .into_iter()
        .filter_map(|n| n["content"]["value"].as_str().map(|v| (s(&n["id"]), v)))
        .collect();
    let rows = measure(b)?;
    let mut shapes = spatial::Shapes::new(d);
    let ids: HashSet<_> = rows
        .iter()
        .filter(|r| r["verification"] == "confirmed")
        .map(|n| s(&n["id"]))
        .collect();
    let complete = a(&d["losses"]).is_empty()
        && sem["inventory"].as_str().unwrap_or("complete") == "complete"
        && !rows.iter().any(|x| x["type"] == "opaque");
    let known = complete
        && !sem.is_null()
        && a(&sem["bindings"])
            .iter()
            .all(|x| ids.contains(s(&x["node"])) && x["verification"] == "confirmed");
    let scope = &book["scope"];
    let boards: HashSet<_> = a(&d["artboards"]).iter().map(|x| s(&x["id"])).collect();
    let alias = if boards.len() == 1 {
        &sem["artboard"]
    } else {
        &V::Null
    };
    let by_id: std::collections::HashMap<_, _> = rows.iter().map(|n| (s(&n["id"]), n)).collect();
    let mut findings = vec![];
    let mut proposals = vec![];
    let mut resources = None;
    let mut states = json!({});
    let mut budget = 1500000usize;
    for r in a(&book["rules"]) {
        let rid = s(&r["id"]);
        let kind = s(&r["check"]);
        if states.get(rid).is_some() {
            return Err(err("DUPLICATE", "/rules"));
        }
        let sel = r.get("selector").unwrap_or(&book["selector"]);
        let when = &r["when"];
        let units = s(r.get("units").or(book.get("units")).unwrap_or(&d["unit"]));
        let tol = r["tolerance"].as_f64().unwrap_or(0.);
        let inc = r["inclusive"] != false;
        let semantic = [scope, sel, when, &r["other"]].iter().any(|q| {
            ["role", "component", "variant"]
                .iter()
                .any(|k| q.get(*k).is_some())
        });
        let reliable = if semantic { known } else { complete };
        let start = findings.len();
        if findings.len() + rows.len().max(1) > 10000 {
            return Err(err("LIMIT", "/findings"));
        }
        let mut emit = |st: &str, observed: V, row: &V, why: &str| {
            let id = if row.is_null() {
                rid.to_string()
            } else {
                format!("{rid}/{}", s(&row["id"]))
            };
            let reason = if why.is_empty() {
                format!("{kind}.{st}")
            } else {
                why.to_string()
            };
            findings.push(json!({"id":id,"rule":rid,"status":st,"severity":r["severity"].as_str().or(book["severity"].as_str()).unwrap_or("error"),"target":row["id"],"artboard":row.get("artboard").unwrap_or(&scope["artboard"]),"box":row["box"],"observed":observed,"expected":r,"units":units,"evidence":row["evidence"],"reason":reason}));
        };
        let deps = a(&r["dependsOn"]);
        let children: Vec<_> = a(&r["children"]).iter().chain(r.get("child")).collect();
        if deps
            .iter()
            .chain(children.iter().copied())
            .any(|k| states.get(s(k)).is_none())
        {
            return Err(err("REFERENCE", "/rules"));
        }
        if matches!(
            kind,
            "width"
                | "height"
                | "area"
                | "angle"
                | "opacity"
                | "count"
                | "aspectRatio"
                | "fontSize"
                | "fontWeight"
                | "leading"
                | "characters"
                | "boardWidth"
                | "boardHeight"
        ) {
            test(0., r, tol, inc)?;
        }
        if kind == "edgeDistances" {
            for k in EDGES {
                if let Some(interval) = r.get(k) {
                    test(0., interval, tol, inc)?;
                }
            }
        }
        let pattern = if let Some(p) = r["pattern"].as_str() {
            if p.contains(['(', ')', '|'])
                || regex::Regex::new(r"\\[1-9]|[+*?}][+?]")
                    .unwrap()
                    .is_match(p)
            {
                return Err(err("SHAPE", "/rules/pattern"));
            }
            Some(
                regex::RegexBuilder::new(p)
                    .size_limit(1048576)
                    .build()
                    .map_err(|_| err("SHAPE", "/rules/pattern"))?,
            )
        } else {
            None
        };
        let mut exempt = false;
        if let (Some(date), Some(until)) = (ctx["date"].as_str(), r["exception"]["until"].as_str())
        {
            if !valid_date(date) || !valid_date(until) {
                return Err(err("SHAPE", "/context/date"));
            }
            exempt = date <= until;
        }
        budget = budget
            .checked_sub(rows.len())
            .ok_or_else(|| err("LIMIT", ""))?;
        let selected: Vec<_> = rows
            .iter()
            .enumerate()
            .filter(|(_, x)| [scope, sel, when].iter().all(|q| matches(x, q, ctx, alias)))
            .collect();
        if [scope, sel, when].iter().any(|q| {
            ["brand", "format"]
                .iter()
                .any(|k| q.get(*k).is_some() && ctx.get(*k).is_none())
        }) {
            emit("unknown", V::Null, &V::Null, "context.missing")
        } else if exempt {
            emit("not_applicable", V::Null, &V::Null, "exception")
        } else if [scope, sel, when].iter().any(|q| {
            q["artboard"]
                .as_str()
                .is_some_and(|v| !boards.contains(v) && q["artboard"] != *alias)
                || ["brand", "format"]
                    .iter()
                    .any(|k| q.get(*k).is_some() && q[*k] != ctx[*k])
        }) {
            emit("not_applicable", V::Null, &V::Null, "scope")
        } else if deps.iter().any(|k| states[s(k)] != "pass") {
            emit("unknown", V::Null, &V::Null, "dependency")
        } else if !children.is_empty() {
            let vs: Vec<_> = children
                .iter()
                .map(|k| s(&states[s(k)]))
                .filter(|v| *v != "not_applicable")
                .collect();
            let win = if kind == "any" { "pass" } else { "fail" };
            let st = if vs.is_empty() {
                "not_applicable"
            } else if vs.contains(&win) {
                win
            } else if vs.contains(&"unknown") {
                "unknown"
            } else {
                vs[0]
            };
            let st = match (kind, st) {
                ("not", "pass") => "fail",
                ("not", "fail") => "pass",
                _ => st,
            };
            emit(st, json!(vs), &V::Null, "")
        } else if !reliable {
            emit("unknown", V::Null, &V::Null, "inventory.incomplete")
        } else if kind == "count" {
            emit(
                status(test(selected.len() as f64, r, tol, inc)?),
                json!(selected.len()),
                &V::Null,
                "",
            )
        } else if selected.is_empty() {
            emit(
                if when.as_object().is_some_and(|x| !x.is_empty()) {
                    "not_applicable"
                } else {
                    "unknown"
                },
                V::Null,
                &V::Null,
                "target.missing",
            )
        } else {
            let fine = r["precision"] == "outline";
            let field = if r["bounds"] == "geometry" {
                "geometry"
            } else {
                "box"
            };
            let scale = |row: &V| {
                if units == "%" {
                    [f(&row["size"][0]) / 100., f(&row["size"][1]) / 100.]
                } else {
                    [px(units) / px(s(&d["unit"])); 2]
                }
            };
            let indexed =
                matches!(kind, "minDistance" | "noOverlap") || (fine && kind == "containedBy");
            let tree = if indexed {
                Some(spatial::Index::new(
                    rows.iter().filter(|o| matches(o, &r["other"], ctx, alias)),
                    field,
                    fine,
                    scale,
                    &mut shapes,
                )?)
            } else {
                None
            };
            for (index, row) in selected {
                budget = budget
                    .checked_sub(
                        if (!indexed && !r["other"].is_null()) || kind == "fullyVisible" {
                            rows.len()
                        } else {
                            1
                        },
                    )
                    .ok_or_else(|| err("LIMIT", ""))?;
                let mut result = |st: &str, v: V| emit(st, v, row, "");
                match kind {
                    "officialInstance" | "frameBounds" => {
                        let (st, value) = resources
                            .get_or_insert_with(|| crate::corrections::Resources::new(d))
                            .test(r, row, &mut proposals);
                        result(st, value);
                        continue;
                    }
                    "fontSize" | "fontWeight" | "leading" | "characters" | "boardWidth"
                    | "boardHeight" => {
                        let mut v = match kind {
                            "boardWidth" => row["size"][0].as_f64(),
                            "boardHeight" => row["size"][1].as_f64(),
                            _ => row[kind].as_f64(),
                        };
                        if !matches!(kind, "fontWeight" | "characters") {
                            v = if units == "%" {
                                None
                            } else {
                                v.map(|x| x * px(s(&d["unit"])) / px(units))
                            }
                        }
                        if let Some(x) = v {
                            result(status(test(x, r, tol, inc)?), json!(x))
                        } else {
                            result("unknown", V::Null)
                        }
                        continue;
                    }
                    "noOverflow" => {
                        result(
                            row["overflow"]
                                .as_bool()
                                .map(|v| status(!v))
                                .unwrap_or("unknown"),
                            row["overflow"].clone(),
                        );
                        continue;
                    }
                    "colorSpace" => {
                        let values = a(&row["colorSpaces"]);
                        result(
                            if values.is_empty() {
                                "unknown"
                            } else {
                                status(values.iter().all(|v| a(&r["allowed"]).contains(v)))
                            },
                            json!(values),
                        );
                        continue;
                    }
                    "requiredText" | "textPattern" => {
                        let ok = texts.get(s(&row["id"])).map(|v| {
                            if let Some(regex) = &pattern {
                                regex.is_match(v)
                            } else {
                                v.contains(s(&r["value"]))
                            }
                        });
                        result(ok.map(status).unwrap_or("unknown"), json!(ok));
                        continue;
                    }
                    "approvedComponent" | "fontFamily" => {
                        let v = &row[if kind == "fontFamily" {
                            "family"
                        } else {
                            "component"
                        }];
                        result(
                            if v.is_null()
                                || (kind == "approvedComponent"
                                    && row["verification"] != "confirmed")
                            {
                                "unknown"
                            } else {
                                status(a(&r["allowed"]).contains(v))
                            },
                            v.clone(),
                        );
                        continue;
                    }
                    "contrast" => {
                        if row["solidFill"] != true || row["colors"][0].is_null() {
                            result("unknown", V::Null)
                        } else {
                            let x = luminance(s(&row["colors"][0]));
                            let y = luminance(s(&r["background"]));
                            let ratio = (x.max(y) + 0.05) / (x.min(y) + 0.05);
                            result(status(ratio + EPS >= f(&r["minimum"])), json!(ratio))
                        }
                        continue;
                    }
                    "effectiveDpi" => {
                        if let Some(value) = effective_dpi(d, row, ctx) {
                            result(status(value + EPS >= f(&r["minimum"])), json!(value))
                        } else {
                            result("unknown", V::Null)
                        }
                        continue;
                    }
                    "palette" => {
                        let colors = a(&row["colors"]);
                        result(
                            if colors.is_empty() || colors.contains(&V::Null) {
                                "unknown"
                            } else {
                                status(colors.iter().all(|v| {
                                    a(&r["allowed"]).iter().any(|k| {
                                        channels(s(v)).iter().zip(channels(s(k))).all(|(i, j)| {
                                            i.abs_diff(j)
                                                <= r["maxChannelDelta"].as_f64().unwrap_or(0.) as u8
                                        })
                                    })
                                }))
                            },
                            json!(colors),
                        );
                        continue;
                    }
                    "angle" | "opacity" => {
                        result(status(test(f(&row[kind]), r, tol, inc)?), row[kind].clone());
                        continue;
                    }
                    "fullyVisible" if row["visible"] == false => {
                        result("fail", json!(false));
                        continue;
                    }
                    _ => {}
                }
                let Some(raw) =
                    rect(&row[field]).filter(|_| field != "box" || row["uncertain"] != true)
                else {
                    result("unknown", V::Null);
                    continue;
                };
                let [x, y, w, h] = raw;
                let (bw, bh) = (f(&row["size"][0]), f(&row["size"][1]));
                let [sx, sy] = scale(row);
                let gaps = json!({"left":x/sx,"top":y/sy,"right":(bw-x-w)/sx,"bottom":(bh-y-h)/sy});
                let local = [x / sx, y / sy, w / sx, h / sy];
                let polygon = if fine {
                    let Some(p) = shapes.polygon(row, field, [sx, sy])? else {
                        emit("unknown", V::Null, row, "outline.unavailable");
                        continue;
                    };
                    Some(p)
                } else {
                    None
                };
                if let Some(tree) = &tree {
                    let Some(value) =
                        tree.query(row, local, polygon.as_ref(), kind, &shapes.budget)?
                    else {
                        result("unknown", V::Null);
                        continue;
                    };
                    match kind {
                        "minDistance" => {
                            result(status(value + tol + EPS >= f(&r["minimum"])), json!(value))
                        }
                        "containedBy" => {
                            let inside =
                                spatial::area(polygon.as_ref().unwrap()) - value <= tol + EPS;
                            result(status(inside), json!(inside))
                        }
                        _ => result(status(value <= tol + EPS), json!(value)),
                    }
                    continue;
                }
                match kind {
                    "area" if fine => {
                        let v = spatial::area(polygon.as_ref().unwrap());
                        result(status(test(v, r, tol, inc)?), json!(v))
                    }
                    "outsideZone" if fine => {
                        let zone = spatial::rectangle(rect(&r["zone"]).unwrap())
                            .ok_or_else(|| err("SHAPE", "/zone"))?;
                        let v = spatial::intersection(
                            polygon.as_ref().unwrap(),
                            &zone,
                            &shapes.budget,
                        )?;
                        result(status(v <= tol + EPS), json!(v))
                    }
                    "bleed" => {
                        let v = -EDGES
                            .iter()
                            .map(|k| f(&gaps[*k]))
                            .fold(f64::NEG_INFINITY, f64::max);
                        result(
                            if row["type"] == "rect"
                                && row["solidFill"] == true
                                && f(&row["angle"]).abs() < EPS
                            {
                                status(v + tol + EPS >= f(&r["minimum"]))
                            } else {
                                "unknown"
                            },
                            json!(v),
                        )
                    }
                    "grid" => {
                        let step = f(&r["step"]);
                        let delta = [(x / sx, "x"), (y / sy, "y")]
                            .into_iter()
                            .filter(|(_, k)| {
                                r["axis"].is_null() || r["axis"] == "both" || r["axis"] == *k
                            })
                            .map(|(v, _)| {
                                let t = v.rem_euclid(step);
                                t.min(step - t)
                            })
                            .fold(0., f64::max);
                        result(status(delta <= tol + EPS), json!(delta))
                    }
                    "edgeDistances" => {
                        let mut ok = true;
                        for k in EDGES {
                            if let Some(spec) = r.get(k) {
                                ok &= test(f(&gaps[k]), spec, tol, inc)?;
                            }
                        }
                        if !ok {
                            if let Some(p) = propose(row, r, &gaps, [sx, sy]) {
                                proposals.push(p)
                            }
                        }
                        result(status(ok), gaps)
                    }
                    "fullyVisible" | "insideArtboard" => {
                        let ok = EDGES.iter().all(|k| f(&gaps[*k]) >= -tol - EPS);
                        let uncertain = ok
                            && kind == "fullyVisible"
                            && rows[index + 1..].iter().any(|other| {
                                other["artboard"] == row["artboard"]
                                    && other["visible"] == true
                                    && !a(&row["ancestors"]).contains(&other["id"])
                                    && !matches!(s(&other["type"]), "group" | "layer")
                                    && rect(&other["box"])
                                        .is_none_or(|o| spatial::overlap(raw, o) > EPS)
                            });
                        if uncertain {
                            result("unknown", V::Null)
                        } else {
                            result(status(ok), json!(ok))
                        }
                    }
                    "outsideZone" => {
                        let v = spatial::overlap(local, rect(&r["zone"]).unwrap());
                        result(status(v <= tol + EPS), json!(v))
                    }
                    "containedBy" | "aligned" => {
                        let others: Option<Vec<_>> = rows
                            .iter()
                            .filter(|o| {
                                o["id"] != row["id"]
                                    && o["artboard"] == row["artboard"]
                                    && matches(o, &r["other"], ctx, alias)
                            })
                            .map(|o| {
                                rect(&o[field])
                                    .filter(|_| field != "box" || o["uncertain"] != true)
                                    .map(|[i, j, k, l]| [i / sx, j / sy, k / sx, l / sy])
                            })
                            .collect();
                        let Some(others) = others.filter(|v| !v.is_empty()) else {
                            result("unknown", V::Null);
                            continue;
                        };
                        match kind {
                            "containedBy" => {
                                let v = others.into_iter().any(|[i, j, k, l]| {
                                    i - tol <= local[0]
                                        && j - tol <= local[1]
                                        && local[0] + local[2] <= i + k + tol
                                        && local[1] + local[3] <= j + l + tol
                                });
                                result(status(v), json!(v))
                            }
                            _ => {
                                let v = others
                                    .into_iter()
                                    .map(|o| (pos(local, &r["axis"]) - pos(o, &r["axis"])).abs())
                                    .fold(f64::INFINITY, f64::min);
                                result(status(v <= tol + EPS), json!(v))
                            }
                        }
                    }
                    "aspectRatio" if h == 0. => result("unknown", V::Null),
                    _ => {
                        let v = match kind {
                            "width" => w / sx,
                            "height" => h / sy,
                            "aspectRatio" => w / h,
                            "area" => w * h / (sx * sy),
                            _ => return Err(err("SHAPE", "/rules")),
                        };
                        result(status(test(v, r, tol, inc)?), json!(v))
                    }
                }
            }
        }
        if let Some(fix) = r.get("fix") {
            for finding in &findings[start..] {
                let Some(target) = finding["target"].as_str() else {
                    continue;
                };
                let row = by_id[target];
                if row["locked"] == true || finding["status"] != "fail" {
                    continue;
                }
                let mut op = fix.clone();
                op["target"] = json!(target);
                match s(&fix["type"]) {
                    "scale" => {
                        if !matches!(kind, "width" | "height") {
                            continue;
                        }
                        let value = f(&finding["observed"]);
                        if value <= 0. {
                            continue;
                        }
                        let desired = r["preferred"]
                            .as_f64()
                            .or(r["exact"].as_f64())
                            .unwrap_or_else(|| {
                                value
                                    .max(r["min"].as_f64().unwrap_or(0.))
                                    .min(r["max"].as_f64().unwrap_or(f64::INFINITY))
                            });
                        if desired <= 0. {
                            continue;
                        }
                        let mut t = row["transform"].clone();
                        for i in 0..4 {
                            t[i] = json!(f(&t[i]) * desired / value)
                        }
                        op = json!({"type":"setTransform","target":target,"transform":t});
                    }
                    "setText" if row["type"] != "text" => continue,
                    "setStyle"
                        if !matches!(s(&row["type"]), "text" | "rect" | "path")
                            || !a(&d["styles"]).iter().any(|q| q["id"] == fix["style"]) =>
                    {
                        continue
                    }
                    _ => {}
                }
                if !proposals.iter().any(|p| p["id"] == finding["id"]) {
                    proposals.push(json!({"id":finding["id"],"type":fix["type"],"target":target,"requiresApproval":true,"operations":[op]}))
                }
            }
        }
        let st = ["fail", "unknown", "pass", "not_applicable"]
            .into_iter()
            .find(|k| findings[start..].iter().any(|v| v["status"] == *k))
            .unwrap();
        states[rid] = json!(st);
    }
    let values = states.as_object().unwrap();
    let count = |st: &str| values.values().filter(|x| **x == st).count();
    let applicable = values.len() - count("not_applicable");
    let passed = count("pass");
    let evaluated = passed + count("fail");
    let blocking = |st: &str| {
        findings
            .iter()
            .any(|v| v["severity"] == "error" && v["status"] == st)
    };
    let decision = if blocking("fail") {
        "blocked"
    } else if blocking("unknown") || evaluated == 0 {
        "review"
    } else {
        "approved"
    };
    if proposals.len() > 10000 {
        return Err(err("LIMIT", "/proposals"));
    }
    crate::feedback::enrich(&mut findings, &mut proposals, &d["revision"]);
    Ok(
        json!({"record":{"engine":"0.4.0-beta.1","document":crate::identity::fingerprint(d.clone()),"rules":crate::identity::fingerprint(book.clone()),"semantics":crate::identity::fingerprint(b.get("semantics").cloned().unwrap_or_else(||json!({}))),"unit":d["unit"],"context":b.get("context").cloned().unwrap_or_else(||json!({}))},"revision":d["revision"],"ruleSet":book["id"],"decision":decision,"states":states,"findings":findings,"proposals":proposals,"coverage":{"applicable":applicable,"evaluated":evaluated,"passed":passed}}),
    )
}
fn issues(report: &V) -> Vec<V> {
    a(&report["findings"])
        .iter()
        .filter(|v| v["status"] == "fail" || v["status"] == "unknown")
        .map(|v| v["id"].clone())
        .collect()
}
pub fn run(route: &str, b: &V) -> Reply {
    let before = evaluate(b)?;
    if route == "audit/run" {
        return Ok(before);
    }
    if b["baseRevision"] != before["revision"] {
        return Err(err("REVISION", "/baseRevision"));
    }
    let proposals = a(&b["proposals"]);
    let chosen: Vec<_> = a(&before["proposals"])
        .iter()
        .filter(|p| proposals.contains(&p["id"]))
        .collect();
    if chosen.len() != proposals.len() {
        return Err(err("REFERENCE", "/proposals"));
    }
    let targets: HashSet<_> = chosen.iter().map(|p| s(&p["target"])).collect();
    if targets.len() != chosen.len() {
        return Err(err("OPERATION", "/proposals"));
    }
    let preview = route == "audit/preview";
    let ops: Vec<_> = chosen.iter().flat_map(|p| a(&p["operations"])).collect();
    let mut change = core(
        "operations",
        &json!({"document":b["document"],"operations":ops,"dryRun":preview,"baseRevision":b["baseRevision"]}),
    )?;
    let mut next = b.clone();
    next["document"] = change["document"].clone();
    let after = evaluate(&next)?;
    let old = issues(&before);
    let new = issues(&after);
    let required: Vec<_> = chosen.iter().map(|p| p["findingId"].clone()).collect();
    let passed: HashSet<_> = a(&after["findings"])
        .iter()
        .filter(|f| f["status"] == "pass")
        .map(|f| s(&f["id"]))
        .collect();
    let mut conflicts: Vec<_> = new
        .iter()
        .filter(|v| !old.contains(v) || required.contains(v))
        .cloned()
        .collect();
    for k in required {
        if !passed.contains(s(&k)) && !conflicts.contains(&k) {
            conflicts.push(k)
        }
    }
    change["changes"] = crate::corrections::differences(&b["document"], &change["document"], &ops);
    if !conflicts.is_empty() && !preview {
        return Err(err("OPERATION", "/conflicts"));
    }
    change["resolved"] = json!(old
        .iter()
        .filter(|k| passed.contains(s(k)))
        .collect::<Vec<_>>());
    change["pending"] = json!(new);
    change["conflicts"] = json!(conflicts);
    change["operations"] = json!(ops);
    change["actor"] = b["actor"].clone();
    change["before"] = before;
    change["after"] = after;
    Ok(change)
}
pub fn load_rules(data: &[u8], format: &str) -> crate::sdk::Result<V> {
    if data.len() > 262144 {
        return Err(err("LIMIT", "/rules").into());
    }
    let rules: V = match format {
        "yaml" | "yml" => serde_yaml_ng::from_slice(data).map_err(|_| err("SHAPE", "/rules"))?,
        "json" => serde_json::from_slice(data).map_err(|_| err("SHAPE", "/rules"))?,
        _ => return Err(err("OPERATION", "/format").into()),
    };
    let mut schema: V = serde_json::from_str(crate::SCHEMA).unwrap();
    schema["$ref"] = json!("#/$defs/RuleSet");
    if !jsonschema::validator_for(&schema).unwrap().is_valid(&rules) {
        return Err(err("SHAPE", "/rules").into());
    }
    Ok(rules)
}

fn channels(color: &str) -> [u8; 3] {
    std::array::from_fn(|i| u8::from_str_radix(&color[1 + i * 2..3 + i * 2], 16).unwrap())
}
fn luminance(color: &str) -> f64 {
    channels(color)
        .into_iter()
        .zip([0.2126, 0.7152, 0.0722])
        .map(|(value, weight)| {
            let c = value as f64 / 255.;
            weight
                * if c <= 0.04045 {
                    c / 12.92
                } else {
                    ((c + 0.055) / 1.055).powf(2.4)
                }
        })
        .sum()
}
fn effective_dpi(d: &V, row: &V, ctx: &V) -> Option<f64> {
    use base64::{engine::general_purpose::STANDARD, Engine};
    if row["type"] != "image" {
        return None;
    }
    let c = &crate::pipeline::nodes(d)
        .into_iter()
        .find(|n| n["id"] == row["id"])?["content"];
    let data = a(&d["assets"]).iter().find(|v| v["id"] == c["asset"])?["data"].as_str()?;
    let bytes = STANDARD.decode(data.split_once(',')?.1).ok()?;
    let (w, h) = image::ImageReader::new(std::io::Cursor::new(bytes))
        .with_guessed_format()
        .ok()?
        .into_dimensions()
        .ok()?;
    let ppi = if d["unit"] == "px" {
        ctx["pixelsPerInch"].as_f64()?
    } else {
        96. / px(s(&d["unit"]))
    };
    let [x, y, cx, dy] = std::array::from_fn(|i| f(&row["matrix"][i]));
    if (x * cx + y * dy).abs() > EPS {
        return None;
    }
    let (dx, dy) = (x.hypot(y) * f(&c["width"]), cx.hypot(dy) * f(&c["height"]));
    if dx.min(dy) <= EPS {
        return None;
    }
    Some((w as f64 / dx).min(h as f64 / dy) * ppi)
}
