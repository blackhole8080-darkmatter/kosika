package main

// Running the tests a Kosika file carries.

import (
	"bytes"
	"encoding/json"
	"fmt"
	"math/big"
	"os"
	"path/filepath"
	"sort"
	"strings"
)

type TestResult struct {
	Name    string `json:"name"`
	Passed  bool   `json:"passed"`
	Message string `json:"message"`
	Line    int    `json:"line"`
}

// showJSON writes a value as the reference engine shows one in a failed
// expectation: as JSON, with a record's fields in the order of their names.
func showJSON(v Value) string {
	var out bytes.Buffer
	writeJSON(&out, v)
	return out.String()
}

func writeJSON(out *bytes.Buffer, v Value) {
	switch x := v.(type) {
	case nil:
		out.WriteString("null")
	case bool:
		if x {
			out.WriteString("true")
		} else {
			out.WriteString("false")
		}
	case *big.Int:
		out.WriteString(x.String())
	case float64:
		text := formatFloat(x)
		if !strings.ContainsAny(text, ".en") {
			text += ".0"
		}
		out.WriteString(text)
	case string:
		encoder := json.NewEncoder(out)
		encoder.SetEscapeHTML(false)
		_ = encoder.Encode(x)
		out.Truncate(out.Len() - 1)
	case []Value:
		out.WriteString("[")
		for i, item := range x {
			if i > 0 {
				out.WriteString(", ")
			}
			writeJSON(out, item)
		}
		out.WriteString("]")
	case *Record:
		keys := append([]string{}, x.Keys...)
		sort.Strings(keys)
		out.WriteString("{")
		for i, key := range keys {
			if i > 0 {
				out.WriteString(", ")
			}
			writeJSON(out, key)
			out.WriteString(": ")
			writeJSON(out, x.Fields[key])
		}
		out.WriteString("}")
	default:
		out.WriteString("\"<function>\"")
	}
}

var comparisons = map[string]bool{"==": true, "!=": true, "<": true, "<=": true, ">": true, ">=": true}

// runStep works one step of a test out, and gives what went wrong, if anything.
func runStep(machine *Machine, step TestStep, at frame, tools, models map[string]*scriptedTool) (problem string) {
	defer func() {
		if caught := recover(); caught != nil {
			switch failure := caught.(type) {
			case *RunError:
				problem = failure.Message
			case *budgetError:
				problem = failure.Message
			case *permissionError:
				problem = failure.Message
			case breakSignal, continueSignal, returnSignal:
				problem = "break, continue or return outside a loop or function"
			default:
				panic(caught)
			}
		}
	}()
	if !step.Expect {
		checker := newChecker(machine.program)
		if workflow, args := checker.workflowRun(step); workflow != nil {
			inputs := map[string]Value{}
			for _, arg := range args {
				inputs[arg.Name] = machine.eval(arg.Value, at)
			}
			running := newRun(machine.program, tools, scripted(models, machine.program), workflow)
			// A test's memories are its own, kept only for that test.
			running.memory = machine.testMemory
			if machine.tracePath != "" {
				// The run is written down as `run --trace` writes one, so what a
				// model and a tool were given can be read back from a test.
				running.traced = true
				running.hash = running.checker.program.Identity
				running.machine.tracing = newTracer(running.checker)
				running.machine.tracing.events = &[]Value{}
			}
			at.scope.vars[step.Target] = running.workflow(workflow, inputs, 0)
			if machine.tracePath != "" {
				trace := []Value{}
				if running.events != nil {
					trace = *running.events
				}
				if err := writeTrace(machine.tracePath, trace); err != nil {
					fail("Trace failed: %v", err)
				}
			}
			return ""
		}
		at.scope.vars[step.Target] = machine.eval(step.Value, at)
		return ""
	}
	if result, isBool := machine.eval(step.Value, at).(bool); isBool && result {
		return ""
	}
	detail := ""
	if binary, ok := step.Value.(*BinaryExpr); ok && comparisons[binary.Op] {
		detail = fmt.Sprintf(" (left is %s, right is %s)", showJSON(machine.eval(binary.Left, at)), showJSON(machine.eval(binary.Right, at)))
	}
	return "expected " + step.Text + detail
}

// RunTests runs every test of a program that asks no real model. A test that
// names the file it was written in runs only when path is empty or is that
// file: importing a library brings its functions, not its tests.
//
// With trace naming a folder, each test's run is written there as
// `run --trace` writes one, named by the test's position.
func RunTests(program *Program, path, trace string) []TestResult {
	results := []TestResult{}
	for _, test := range program.Tests {
		if test.Live || (path != "" && test.Path != "" && test.Path != path) {
			continue
		}
		beside := ""
		if trace != "" {
			beside = filepath.Join(trace, fmt.Sprintf("%d.jsonl", len(results)+1))
		}
		results = append(results, runTest(program, test, beside))
	}
	return results
}

// testCommand runs the tests a file carries: `kosika-native test FILE
// [--json] [--trace FOLDER]`, as the reference's `test` does.
func testCommand(args []string) int {
	asJSON, trace := false, ""
	var files []string
	for at := 0; at < len(args); at++ {
		switch args[at] {
		case "--json":
			asJSON = true
		case "--trace":
			if at+1 >= len(args) {
				fail("--trace needs the folder to write each test's trace into")
			}
			at++
			trace = args[at]
		default:
			files = append(files, args[at])
		}
	}
	if len(files) != 1 {
		fail("usage: kosika-native test FILE.kos [--json] [--trace FOLDER]")
	}
	// The entry file is named inside the program by its own base name, the
	// way loadModules records a module beside it.
	results := RunTests(load(files[0]), filepath.ToSlash(filepath.Base(files[0])), trace)
	failed := 0
	for _, result := range results {
		if !result.Passed {
			failed++
		}
	}
	if asJSON {
		encoder := json.NewEncoder(os.Stdout)
		encoder.SetEscapeHTML(false)
		_ = encoder.Encode(results)
	} else {
		fmt.Println(TestsText(results))
	}
	if failed > 0 {
		return 1
	}
	return 0
}

// scripted binds each declared model to the answers its test scripts.
func scripted(models map[string]*scriptedTool, program *Program) map[string]modelProvider {
	plain := map[string]bool{}
	for _, model := range program.Models {
		plain[model.Name] = model.Plain
	}
	providers := map[string]modelProvider{}
	for name, script := range models {
		providers[name] = &scriptedProvider{script: script, plain: plain[name]}
	}
	return providers
}

func runTest(program *Program, test *TestDecl, tracePath string) TestResult {
	machine := newMachine(program)
	machine.testMemory = newMemoryStore("")
	machine.tracePath = tracePath
	at := frame{newScope(nil), nil, 0}
	failed := func(message string, line int) TestResult {
		return TestResult{test.Name, false, message, line}
	}
	// The answers a test scripts are worked out first, each on its own.
	tools := map[string]*scriptedTool{}
	// Every declared model has a script, empty when the test gives none.
	models := map[string]*scriptedTool{}
	for _, model := range program.Models {
		if model.Provider == "" {
			models[model.Name] = &scriptedTool{name: model.Name}
		}
	}
	for _, answer := range test.Answers {
		scope := newScope(nil)
		if problem := runStep(machine, TestStep{Target: "answers", Value: answer.Value}, frame{scope, nil, 0}, nil, nil); problem != "" {
			return failed(problem, test.Line)
		}
		list, allRecords := scope.vars["answers"].([]Value)
		for _, item := range list {
			if _, ok := item.(*Record); !ok {
				allRecords = false
			}
		}
		if !allRecords {
			return failed(fmt.Sprintf("answers for %s must be a list of records", pyRepr(answer.Name)), test.Line)
		}
		if models[answer.Name] != nil {
			models[answer.Name].answers = list
		} else {
			tools[answer.Name] = &scriptedTool{name: answer.Name, answers: list}
		}
	}
	for _, step := range test.Steps {
		if problem := runStep(machine, step, at, tools, models); problem != "" {
			return failed(problem, step.Line)
		}
	}
	// Models first, in the order they are declared; then tools.
	var unused []*scriptedTool
	for _, model := range program.Models {
		if model.Provider == "" {
			unused = append(unused, models[model.Name])
		}
	}
	for _, answer := range test.Answers {
		if tools[answer.Name] != nil {
			unused = append(unused, tools[answer.Name])
		}
	}
	for _, script := range unused {
		if left := len(script.answers) - script.asked; left > 0 {
			return failed(fmt.Sprintf("%d answer(s) for %s were never asked for", left, pyRepr(script.name)), test.Line)
		}
	}
	return TestResult{Name: test.Name, Passed: true, Line: test.Line}
}

// TestsText is the report `kosika test` prints.
func TestsText(results []TestResult) string {
	var lines []string
	failed := 0
	for _, result := range results {
		word := "PASS"
		if !result.Passed {
			word = "FAIL"
			failed++
		}
		lines = append(lines, word+"  "+result.Name)
		if !result.Passed {
			lines = append(lines, fmt.Sprintf("      line %d: %s", result.Line, result.Message))
		}
	}
	if len(results) == 0 {
		return "No tests found"
	}
	lines = append(lines, fmt.Sprintf("%d passed, %d failed", len(results)-failed, failed))
	return strings.Join(lines, "\n")
}
