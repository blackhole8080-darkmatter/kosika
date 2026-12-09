//go:build !(js && wasm)

package main

// enterBrowser is only for the engine compiled to WebAssembly in a web page.
func enterBrowser() bool { return false }
