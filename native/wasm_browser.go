//go:build js && wasm

package main

import (
	"os"
	"syscall/js"
)

// enterBrowser: when a web page starts the engine with no command (the page's
// Go runner passes only "js") and there is a document, the engine stays up as
// a library for the page instead of running a command. A Web Worker (the phone
// app) has no document and keeps the normal command line.
func enterBrowser() bool {
	if len(os.Args) > 1 || !js.Global().Get("document").Truthy() {
		return false
	}
	// Only this page's engine: the same per-run limit the front door server
	// passes on the command line (--max-function-calls 1000000), because
	// kosi_model computes all 162 cells and 7 shapes in one run. The
	// command-line default of 10,000 is unchanged.
	maxFunctionCalls = 1_000_000
	// A page made by `play --save` holds its own program and only needs that.
	if enterPlay() {
		select {}
	}
	enterKosiBrowser()
	select {}
}
