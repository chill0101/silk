use serde_json::{json, Value as V};
use std::sync::LazyLock;
static API: LazyLock<V> = LazyLock::new(|| {
    serde_json::from_str(include_str!("../../specification/openapi.json")).unwrap()
});
fn name(path: &str) -> String {
    format!(
        "design_{}",
        path.trim_start_matches("/v1/").replace('/', "_")
    )
}
pub fn handle(req: V) -> Option<V> {
    let id = req.get("id")?;
    let paths = API["paths"].as_object().unwrap();
    let params = &req["params"];
    let response = match req["method"].as_str().unwrap_or("") {
        "initialize" => {
            json!({"protocolVersion":"2025-06-18","capabilities":{"tools":{}},"serverInfo":{"name":"design-rust","version":"0.3.0"}})
        }
        "ping" => json!({}),
        "tools/list" => {
            let schema: V = serde_json::from_str(crate::SCHEMA).unwrap();
            let mut tools = vec![];
            for (path, op) in paths {
                let key = op["post"]["requestBody"]["content"]["application/json"]["schema"]
                    ["$ref"]
                    .as_str()
                    .unwrap()
                    .rsplit('/')
                    .next()
                    .unwrap();
                let mut input = schema["$defs"][key].clone();
                input["$defs"] = schema["$defs"].clone();
                tools.push(json!({"name":name(path),"description":format!("POST {path}"),"inputSchema":input}))
            }
            json!({"tools":tools})
        }
        "tools/call" if paths.keys().any(|k| params["name"] == name(k)) => {
            let route = paths.keys().find(|k| params["name"] == name(k)).unwrap();
            let args = params.get("arguments").cloned().unwrap_or(json!({}));
            let reply = crate::execute(&route[4..], &args);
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
