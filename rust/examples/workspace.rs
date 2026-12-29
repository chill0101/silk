//! Test host for trusted conformance fixtures. Its input includes the host policy.
use serde_json::{json, Value};
use silk_engine::{Design, Workspace};
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let fixture: Value = serde_json::from_reader(std::io::stdin())?;
    let mut w = if fixture.get("checkpoint").is_some() {
        Workspace::restore(
            "client/design",
            fixture["checkpoint"].clone(),
            fixture["policy"].clone(),
        )?
    } else {
        Workspace::new(
            Design::from_document(fixture["document"].clone())?,
            fixture["policy"].clone(),
        )?
    };
    if fixture["exerciseAdvisor"] == true {
        let command = json!({"baseRevision":0});
        let denied = w
            .advise("auditor", &command, "sample", true, |_| {
                panic!("No consent")
            })
            .unwrap_err();
        assert_eq!(denied.0["code"], "LOCKED");
        let ok = w.advise("auditor", &command, "sample", false, |brief| {
            assert!(!brief.to_string().contains("group42"));
            Ok(json!([{"ref":"f4","kind":"suggestion","text":"Ajustar margen","confidence":0.9}]))
        })?;
        assert_eq!(ok["measurements"]["decision"], "blocked");
        for note in [
            json!({"ref":"f4","kind":"suggestion","text":"ok","confidence":0.9,"approved":true}),
            json!({"ref":"f99","kind":"hypothesis","text":"ok","confidence":0.9}),
        ] {
            assert_eq!(
                w.advise("external", &command, "test", true, |_| Ok(json!([note])))
                    .unwrap_err()
                    .0["code"],
                "SHAPE"
            );
        }
    }
    let mut output = vec![];
    for step in fixture["steps"].as_array().unwrap() {
        let result = match w.call(
            step[0].as_str().unwrap(),
            step[1].as_str().unwrap(),
            &step[2],
        ) {
            Ok(value) => value,
            Err(error) => json!({"error":error.0["code"]}),
        };
        output.push(result)
    }
    println!(
        "{}",
        json!({"checkpoint":w.checkpoint("client/design")?,"responses":output,"journal":w.journal(),"document":w.snapshot()})
    );
    Ok(())
}
