"""Regression harness for two already running HTTP servers."""
import sys
import stage1
import stage2

if __name__=="__main__":
    urls=sys.argv[1:]
    if len(urls)!=2: raise SystemExit("Pass the Python and Rust base URLs")
    stage1.suite(urls)
    stage2.suite(urls)
    stage2.suite(urls,True)
