use design_contract::execute;
use serde_json::{json, Value};

fn poster() -> Value {
    let src = include_str!("../../fixtures/orbita.svg");
    execute("import", &json!({"data":src,"format":"svg","strict":true})).unwrap()["document"].take()
}
#[test]
fn resource_round_trip() {
    let d = poster();
    let req = json!({"format":"svg","document":d,"artboard":d["artboards"][0]["id"],"strict":true});
    let out = execute("export", &req).unwrap();
    assert_eq!(out["data"], include_str!("../../examples/orbita.svg"));
    assert_eq!(out["losses"], json!([]));
}
#[test]
fn stop_edit_is_atomic() {
    let d = poster();
    let mut req = json!({"document":d,"baseRevision":0,"dryRun":true,"operations":[{"type":"setStopColor","target":"light","index":1,"color":{"type":"srgb","channels":[0.35,0.3,0.95]}}]});
    let preview = execute("operations", &req).unwrap();
    assert_eq!(preview["document"]["revision"], 0);
    assert_eq!(
        preview["document"]["resources"][0]["stops"][1]["color"],
        req["operations"][0]["color"]
    );
    req["operations"][0]["index"] = json!(50);
    assert_eq!(
        execute("operations", &req).unwrap_err()["code"],
        "OPERATION"
    );
    assert_eq!(req["document"], d);
}
#[test]
fn unresolved_paint_is_an_error() {
    let mut d = poster();
    d["resources"].as_array_mut().unwrap().remove(0);
    assert_eq!(execute("documents", &d).unwrap_err()["code"], "REFERENCE");
}
#[test]
fn arc_flags_are_checked_in_json() {
    let mut d = poster();
    let cmd = &mut d["resources"][4]["children"][0]["content"]["commands"][1];
    assert_eq!(cmd["type"], "A");
    cmd["points"][4] = json!(7);
    assert_eq!(execute("documents", &d).unwrap_err()["code"], "PATH");
}
