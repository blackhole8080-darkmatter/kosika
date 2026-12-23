//go:build js && wasm

package main

// Kosi's body in the browser: the embedded std/browser_kosi.kos module (a
// copy of examples/front_door/kosi_orb.kos) computes the whole model, and
// JavaScript receives it as JSON. The page paints; Kosika computes.

import (
	"encoding/json"
	"fmt"
	"math/big"
	"syscall/js"
)

var kosiProgram *Program
var kosiWorkflow *WorkflowDecl
var kosiProblem = ""

func valueToJSON(v Value) any {
	switch t := v.(type) {
	case nil:
		return nil
	case bool:
		return t
	case string:
		return t
	case *big.Int:
		return t.String()
	case float64:
		return t
	case []Value:
		out := make([]any, len(t))
		for i, x := range t {
			out[i] = valueToJSON(x)
		}
		return out
	case *Record:
		out := map[string]any{}
		for _, k := range t.Keys {
			out[k] = valueToJSON(t.Fields[k])
		}
		return out
	default:
		return fmt.Sprintf("%v", t)
	}
}

func enterKosiBrowser() {
	defer func() {
		if caught := recover(); caught != nil {
			kosiProblem = fmt.Sprintf("%v", caught)
		}
	}()
	program, failure := loadModules("std/browser_kosi.kos")
	if failure != nil {
		kosiProblem = failure.message
	} else if stored, refused := LowerStores(LowerDirect(LowerAmbient(program))); refused != "" {
		kosiProblem = refused
	} else if lowered, refused := LowerThinking(stored); refused != "" {
		kosiProblem = refused
	} else if evidenced, refused := LowerModelEvidence(lowered); refused != "" {
		kosiProblem = refused
	} else if checked := AddMainWorkflow(FillDefaults(LowerValues(evidenced))); true {
		if err := Check(checked); err != nil {
			kosiProblem = err.Error()
		} else {
			kosiProgram = checked
			kosiWorkflow = newChecker(checked).workflows["kosi_model"]
			if kosiWorkflow == nil {
				kosiProblem = "std/browser_kosi.kos must declare a kosi_model workflow"
			}
		}
	}
	js.Global().Set("kosikaKosi", js.FuncOf(kosikaKosi))
	js.Global().Set("kosikaKosiProblem", js.ValueOf(kosiProblem))
}

// kosikaKosi(n) runs kosi_model with subdivision n and returns the whole
// model as JSON text.
func kosikaKosi(this js.Value, args []js.Value) (result any) {
	defer func() {
		if caught := recover(); caught != nil {
			result = fmt.Sprintf("kosi_model failed: %v", caught)
		}
	}()
	if kosiWorkflow == nil {
		return "kosi model not ready: " + kosiProblem
	}
	n := 4.0
	if len(args) > 0 {
		n = args[0].Float()
	}
	input := newRecord()
	input.set("n", big.NewInt(int64(n)))
	running := newRunWithin(kosiProgram, map[string]*scriptedTool{}, map[string]modelProvider{}, kosiWorkflow, 0, 0)
	value, _ := running.workflowEvents(kosiWorkflow, map[string]Value{"input": input}, 0)
	out := valueToJSON(value)
	// Kosi's forms (dust, beam, shade) live in their own cheap workflow; merge
	// them into the model JSON so the page gets one object.
	if m, ok := out.(map[string]any); ok {
		if formsWf := newChecker(kosiProgram).workflows["kosi_forms"]; formsWf != nil {
			frun := newRunWithin(kosiProgram, map[string]*scriptedTool{}, map[string]modelProvider{}, formsWf, 0, 0)
			fval, _ := frun.workflowEvents(formsWf, map[string]Value{"input": input}, 0)
			if fm, ok := valueToJSON(fval).(map[string]any); ok {
				for k, v := range fm {
					m[k] = v
				}
			}
		}
	}
	data, err := json.Marshal(out)
	if err != nil {
		return "marshal failed: " + err.Error()
	}
	return string(data)
}
