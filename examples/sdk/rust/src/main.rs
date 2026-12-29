use serde_json::json;
use silk_engine::{Design, Format, Registry, Session};
fn main() -> Result<(), silk_engine::Error> {
    let root = std::path::PathBuf::from(std::env::args().nth(1).expect("path to fixtures root"));
    let card = Design::open(root.join("docs/planning/tarjeta/front.svg"))?;
    let svg = card.render(Format::Svg, &json!({"strict":true}))?;
    assert_eq!(
        String::from_utf8_lossy(&svg.data).matches("rx=\"").count(),
        3
    );
    let design = Design::open(root.join("fixtures/advanced.ai"))?;
    assert!(
        !design.layers().is_empty()
            && !design.components().is_empty()
            && design.inspection()["nativeRead"] == true
    );
    let ops = [json!({"type":"setText","target":"text1","value":"Viernes"})];
    assert_eq!(design.preview(&ops)?.revision(), 0);
    let mut session = Session::new(design);
    let out = session.apply(&ops, 0)?;
    assert!(String::from_utf8_lossy(&out.export("demo-rust.svg")?.data).contains("Viernes"));
    let saved = out.render(Format::Json, &json!({}))?;
    assert_eq!(
        Design::from_bytes(&saved.data, Format::Json)?.document(),
        out.document()
    );
    assert_eq!(session.undo()?.revision(), 2);
    assert!(session.apply(&ops, 0).is_err());
    assert_eq!(session.redo()?.revision(), 3);
    let mut registry = Registry::default();
    registry.register("square", 1, |r| {
        Ok(json!({
            "id":r["id"], "check":"aspectRatio", "exact":1,
            "tolerance":r["tolerance"], "reference":"Packaging 1.2"
        }))
    })?;
    let guide = registry.compile(
        &json!({
            "id":"box","version":"draft-1","selector":{"id":"sello"},
            "rules":[{"id":"badge","extension":"square","version":1,"tolerance":0.01}]
        }),
        &json!({}),
    )?;
    let package = Design::open(root.join("examples/packaging/box.svg"))?;
    let roles = json!({"inventory":"complete","bindings":[]});
    assert_eq!(guide.audit(&package, &roles)?.decision(), "approved");
    let wide = Design::from_bytes(
        br#"<svg width="100" height="50"><rect id="sello" width="60" height="30"/></svg>"#,
        Format::Svg,
    )?;
    assert_eq!(guide.audit(&wide, &roles)?.decision(), "blocked");
    let mut host = silk_engine::Workspace::new(
        package,
        json!({"rules":guide.rules(),"grants":{"agent":["summary"]}}),
    )?;
    assert_eq!(
        host.call("agent", "summary", &json!({"baseRevision":0}))?["decision"],
        "approved"
    );
    println!("Rust SDK OK");
    Ok(())
}
