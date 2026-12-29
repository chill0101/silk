use serde_json::{json, Value as V};
use std::sync::LazyLock;
static API: LazyLock<V> =
    LazyLock::new(|| serde_json::from_str(include_str!("../specification/openapi.json")).unwrap());
fn name(path: &str) -> String {
    format!(
        "design_{}",
        path.trim_start_matches("/v1/").replace('/', "_")
    )
}
pub fn handle(req: V) -> Option<V> {
    handle_with_policy(req, false)
}
pub fn handle_with_policy(req: V, read_only: bool) -> Option<V> {
    let allowed = |op: &V| {
        !read_only
            || matches!(
                op["post"]["x-permission"].as_str(),
                Some("read" | "simulate")
            )
    };
    let id = req.get("id")?;
    let paths = API["paths"].as_object().unwrap();
    let params = &req["params"];
    let response = match req["method"].as_str().unwrap_or("") {
        "initialize" => {
            json!({"protocolVersion":"2025-06-18","capabilities":{"tools":{}},"serverInfo":{"name":"silk-rust","version":"0.4.0-beta.1"}})
        }
        "ping" => json!({}),
        "tools/list" => {
            let schema: V = serde_json::from_str(crate::SCHEMA).unwrap();
            let mut tools = vec![];
            for (path, op) in paths {
                if !allowed(op) {
                    continue;
                }
                let key = op["post"]["requestBody"]["content"]["application/json"]["schema"]
                    ["$ref"]
                    .as_str()
                    .unwrap()
                    .rsplit('/')
                    .next()
                    .unwrap();
                let mut input = schema["$defs"][key].clone();
                input["$defs"] = schema["$defs"].clone();
                tools.push(json!({"name":name(path),"description":op["post"]["summary"],"inputSchema":input}))
            }
            json!({"tools":tools})
        }
        "tools/call" if paths.keys().any(|k| params["name"] == name(k)) => {
            let route = paths.keys().find(|k| params["name"] == name(k)).unwrap();
            let args = params.get("arguments").cloned().unwrap_or(json!({}));
            let reply = if allowed(&paths[route]) {
                crate::execute(&route[4..], &args)
            } else {
                Err(crate::engine::err("LOCKED", "/permission"))
            };
            let failed = reply.is_err();
            let data = reply.unwrap_or_else(|e| e);
            json!({"isError":failed,"content":[{"type":"text","text":data.to_string()}]})
        }
        _ => {
            return Some(
                json!({"jsonrpc":"2.0","id":id,"error":{"code":-32601,"message":"Unknown tool or method"}}),
            )
        }
    };
    Some(json!({"jsonrpc":"2.0","id":id,"result":response}))
}
pub fn registry() -> V {
    let mut tools = vec![];
    for (path, entry) in API["paths"].as_object().unwrap() {
        let op = &entry["post"];
        let schema = |c: &V| {
            c["application/json"]["schema"]["$ref"]
                .as_str()
                .unwrap()
                .rsplit('/')
                .next()
                .unwrap()
                .to_owned()
        };
        tools.push(json!({"route":&path[4..],"name":name(path),"permission":op["x-permission"],"effects":op["x-side-effect"],"description":op["summary"],"input":schema(&op["requestBody"]["content"]),"output":schema(&op["responses"]["200"]["content"])}));
    }
    json!({"tools":tools})
}
pub fn context(b: &V) -> crate::engine::Reply {
    use crate::engine::a;
    let d = &b["document"];
    let rows = crate::measure::measure(b)?;
    let start = b["offset"].as_f64().unwrap_or(0.) as usize;
    let limit = b["limit"].as_f64().unwrap_or(25.) as usize;
    let end = start + limit;
    let page = |items: &[V]| {
        items
            .iter()
            .skip(start)
            .take(limit)
            .cloned()
            .collect::<Vec<_>>()
    };
    let mut boards = a(&d["artboards"]).to_vec();
    for v in &mut boards {
        v.as_object_mut().unwrap().remove("children");
    }
    let mut objects = page(&rows);
    for v in &mut objects {
        v.as_object_mut().unwrap().remove("colors");
    }
    let mut out = json!({"revision":d["revision"],"unit":d["unit"],"total":rows.len(),"artboards":boards,"objects":objects,"next":(end<rows.len()).then_some(end),"losses":a(&d["losses"]).iter().take(limit).collect::<Vec<_>>(),"lossCount":a(&d["losses"]).len(),"observations":a(&b["notes"]),"manual":a(&b["manual"])});
    if !b["rules"].is_null() {
        let mut report = crate::audit::evaluate(b)?;
        let total = a(&report["findings"]).len();
        report["findingCount"] = json!(total);
        report["findings"] = json!(page(a(&report["findings"])));
        let ids: std::collections::HashSet<_> = a(&report["findings"])
            .iter()
            .filter_map(|f| f["id"].as_str().map(str::to_owned))
            .collect();
        report["proposals"]
            .as_array_mut()
            .unwrap()
            .retain(|p| p["findingId"].as_str().is_some_and(|k| ids.contains(k)));
        out["audit"] = report;
        if end < total {
            out["next"] = json!(end)
        }
    }
    Ok(out)
}
