use silu::{Design,Format,Session};
use serde_json::json;
fn main()->Result<(),silu::Error>{
 let root=std::path::PathBuf::from(std::env::args().nth(1).expect("path to fixtures root"));
 let card=Design::open(root.join("docs/planning/tarjeta/front.svg"))?;
 let svg=card.render(Format::Svg,&json!({"strict":true}))?;
 assert_eq!(String::from_utf8_lossy(&svg.data).matches("rx=\"").count(),3);
 let design=Design::open(root.join("fixtures/advanced.ai"))?;
 assert!(!design.layers().is_empty()&&!design.components().is_empty()&&design.inspection()["nativeRead"]==true);
 let ops=[json!({"type":"setText","target":"text1","value":"Viernes"})];
 assert_eq!(design.preview(&ops)?.revision(),0);
 let mut session=Session::new(design);
 let out=session.apply(&ops,0)?;
 assert!(String::from_utf8_lossy(&out.export("demo-rust.svg")?.data).contains("Viernes"));
 let saved=out.render(Format::Json,&json!({}))?;
 assert_eq!(Design::from_bytes(&saved.data,Format::Json)?.document(),out.document());
 assert_eq!(session.undo()?.revision(),2);
 assert!(session.apply(&ops,0).is_err());
 assert_eq!(session.redo()?.revision(),3);
 println!("Rust SDK OK");Ok(())
}
