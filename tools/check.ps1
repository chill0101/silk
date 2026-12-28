$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
function Invoke-Check([string]$program,[string[]]$arguments){
 & $program @arguments
 if ($LASTEXITCODE) { throw "$program $arguments failed" }
}
Invoke-Check uv @('sync','--project','python','--locked','--extra','server')
$python = if ($IsWindows) { 'python/.venv/Scripts/python.exe' } else { 'python/.venv/bin/python' }
Invoke-Check $python @('specification/build.py')
Invoke-Check $python @('python/contract.py')
Invoke-Check $python @('-m','examples.hexagonal.check')
Invoke-Check cargo @('build','--locked','--manifest-path','rust/Cargo.toml','--features','server')
Invoke-Check cargo @('test','--locked','--manifest-path','rust/Cargo.toml','--features','server')
Invoke-Check cargo @('build','--locked','--manifest-path','rust/Cargo.toml','--features','server','--example','workspace')
foreach ($name in @('vector_pdf','geometry','workspace','corrections','review_store','controls','raster','portable_project','migration','layout','campaign_storage','manual','workflows','agent_review','track','mcp_track')){
 Invoke-Check $python @("conformance/$name.py")
}
Invoke-Check $python @('conformance/mcp_track.py','rust/target/debug/mcp')
