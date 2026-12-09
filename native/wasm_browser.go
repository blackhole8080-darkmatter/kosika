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
	enterKosiBrowser()
	select {}
}
