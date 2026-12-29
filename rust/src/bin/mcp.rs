use std::io::{self, BufRead};
fn main() {
    let readonly = std::env::args().any(|v| v == "--read-only");
    for line in io::stdin().lock().lines().map_while(Result::ok) {
        match serde_json::from_str(&line) {
            Ok(req) if line.len() <= 50331648 => {
                if let Some(reply) = silk_engine::agent::handle_with_policy(req, readonly) {
                    println!("{reply}")
                }
            }
            _ => println!(
                "{}",
                serde_json::json!({"jsonrpc":"2.0","id":null,"error":{"code":-32700,"message":"Invalid request"}})
            ),
        }
    }
}
