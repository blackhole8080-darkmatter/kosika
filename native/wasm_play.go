//go:build js && wasm

package main

// A live app inside a page of its own: the page made by `play --save` holds
// the program's files and this engine, so it needs no server and no network.

import (
	"encoding/json"
	"syscall/js"
)

var playing *liveApp

// enterPlay answers for a page that holds a live app, and says whether this
// is one. The page hands its files over in `kosikaApp` and then calls
// `kosikaOpen()`, `kosikaRestore(app)` and `kosikaEvent(event)`; each gives
// back JSON.
func enterPlay() bool {
	held := js.Global().Get("kosikaApp")
	if held.Type() != js.TypeString {
		return false
	}
	var packed packedApp
	if err := json.Unmarshal([]byte(held.String()), &packed); err != nil {
		return false
	}
	pageFiles = packed.Files
	js.Global().Set("kosikaOpen", js.FuncOf(func(js.Value, []js.Value) any {
		program, problem := checkedProgram(packed.Entry)
		if problem == "" {
			playing, problem = openLive(program)
		}
		return shown(playing, problem)
	}))
	js.Global().Set("kosikaEvent", js.FuncOf(func(_ js.Value, args []js.Value) any {
		if playing == nil || len(args) != 1 {
			return shown(nil, "the app has not been opened")
		}
		return shown(playing, playing.happen(args[0].String()))
	}))
	js.Global().Set("kosikaRestore", js.FuncOf(func(_ js.Value, args []js.Value) any {
		if playing == nil || len(args) != 1 {
			return shown(nil, "the app has not been opened")
		}
		return shown(playing, playing.restore(args[0].String()))
	}))
	js.Global().Call("kosikaReady")
	return true
}
