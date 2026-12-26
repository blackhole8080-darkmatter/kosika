//go:build js && wasm

// This file replaces native/wasm_browser.go only in the Tejas example build.
// The regular native executable and browser entry points are untouched.
package main

import (
	"encoding/json"
	"fmt"
	"syscall/js"
)

func enterBrowser() bool {
	global := js.Global()
	sources := global.Get("mayaSources")
	if sources.Type() != js.TypeObject {
		return false
	}
	pageFiles = map[string]string{}
	for _, name := range []string{"orbs", "projector", "figure", "surface"} {
		if src := sources.Get(name); src.Type() == js.TypeString {
			pageFiles["/"+name+".kos"] = src.String()
		}
	}
	entries := map[string]*Program{}
	maxFunctionCalls = 1_000_000
	global.Set("mayaNative", js.FuncOf(func(_ js.Value, args []js.Value) (answer any) {
		defer func() {
			if stop := recover(); stop != nil {
				b, _ := json.Marshal(map[string]string{"error": fmt.Sprint(stop)})
				answer = string(b)
			}
		}()
		if len(args) != 1 || args[0].Type() != js.TypeString {
			panic("expected a catalog entry")
		}
		id := args[0].String()
		path := "/" + id + ".kos"
		if _, ok := pageFiles[path]; !ok {
			panic("unknown catalog entry")
		}
		program := entries[id]
		if program == nil {
			var problem string
			program, problem = checkedProgram(path)
			if problem != "" {
				panic(problem)
			}
			entries[id] = program
		}
		for _, w := range program.Workflows {
			if w.Name == "main" {
				r := newRunWithin(program, nil, nil, w, 0, 0)
				return pyJSON(r.workflow(w, map[string]Value{}, 0), false)
			}
		}
		panic("catalog entry has no main workflow")
	}))
	global.Call("mayaReady")
	select {}
}
