package main

// Live apps: a program that imports std/live.kos and declares `start`, `on`
// and `look` is started once and then answers one event after another. The
// same code runs in `play` on this computer and, as WebAssembly, inside a
// page of its own.

import (
	"fmt"
	"math/big"
	"strings"
	"time"
)

// playSeconds is the longest one event may take before it is stopped, so a
// loop that never ends cannot freeze the page.
const playSeconds = 5

// playCalls and playLoops are what one event may use. They are counted
// afresh each time: an app lives for as long as its page is open.
const playCalls = 1_000_000

type liveApp struct {
	program         *Program
	machine         *Machine
	start, on, look *FuncDecl
	event           *RecordDecl
	app             Value
}

// openLive checks that a program is an app, and starts it.
func openLive(program *Program) (live *liveApp, problem string) {
	live = &liveApp{program: program, machine: newMachine(program)}
	view := false
	for _, record := range program.Records {
		if record.Name == "Event" {
			live.event = record
		}
		view = view || record.Name == "View"
	}
	if live.event == nil || !view {
		return nil, "an app begins with: import \"std/live.kos\""
	}
	shape := func(name string, inputs []string, out string) (*FuncDecl, string) {
		function := live.machine.functions[name]
		if function == nil {
			return nil, fmt.Sprintf("an app needs `fn %s(%s) -> %s`", name, strings.Join(inputs, ", "), out)
		}
		fits := len(function.Params) == len(inputs) && function.Out == out
		for i := 0; fits && i < len(inputs); i++ {
			_, wanted, _ := strings.Cut(inputs[i], ": ")
			fits = function.Params[i].Type == wanted
		}
		if !fits {
			return nil, fmt.Sprintf("`%s` must be `fn %s(%s) -> %s`", name, name, strings.Join(inputs, ", "), out)
		}
		return function, ""
	}
	app := "App"
	if start := live.machine.functions["start"]; start != nil {
		app = start.Out
	}
	if live.start, problem = shape("start", nil, app); problem != "" {
		return nil, problem
	}
	if live.on, problem = shape("on", []string{"app: " + app, "event: Event"}, app); problem != "" {
		return nil, problem
	}
	if live.look, problem = shape("look", []string{"app: " + app}, "View"); problem != "" {
		return nil, problem
	}
	if live.app, problem = live.call(live.start); problem != "" {
		return nil, problem
	}
	return live, ""
}

// call runs one of the app's functions within one event's share of time.
func (l *liveApp) call(function *FuncDecl, inputs ...Value) (result Value, problem string) {
	l.machine.calls, l.machine.loops, l.machine.active = 0, 0, nil
	before := maxFunctionCalls
	maxFunctionCalls = playCalls
	runEnds = time.Now().Add(playSeconds * time.Second)
	defer func() {
		maxFunctionCalls = before
		runEnds = time.Time{}
		if caught := recover(); caught != nil {
			switch stopped := caught.(type) {
			case *RunError:
				problem = stopped.Message
			case *budgetError:
				problem = stopped.Message
			default:
				panic(caught)
			}
			problem = fmt.Sprintf("`%s` stopped: %s", function.Name, problem)
		}
	}()
	arguments := map[string]Value{}
	for i, param := range function.Params {
		arguments[param.Name] = inputs[i]
	}
	return l.machine.invoke(function, arguments, nil, l.machine.functions, 0), ""
}

// see is what the app shows now, as JSON, and whether it asks to be kept.
func (l *liveApp) see() (shows string, keep bool, problem string) {
	view, problem := l.call(l.look, l.app)
	if problem != "" {
		return "", false, problem
	}
	if record, ok := view.(*Record); ok {
		name, _ := record.Fields["keep"].(string)
		keep = name != ""
	}
	return pyJSON(view, false), keep, ""
}

// restore puts back an app the page kept, written as JSON. One that does not
// fit the program's records is refused, and the app stays as it was.
func (l *liveApp) restore(given string) string {
	parsed, problem := parseStrictJSON(given)
	if problem != "" {
		return "what was kept cannot be read"
	}
	checks := &run{checker: newChecker(l.program)}
	if problem = checks.problem(parsed, l.start.Out, "$"); problem != "" {
		return "what was kept does not fit this app: " + problem
	}
	before := l.app
	l.app = parsed
	if _, _, problem = l.see(); problem != "" {
		l.app = before
		return "what was kept cannot be shown: " + problem
	}
	return ""
}

// happen gives the app one event, written as JSON by the page. When `on`
// fails the app stays as it was.
func (l *liveApp) happen(given string) string {
	parsed, problem := parseStrictJSON(given)
	sent, ok := parsed.(*Record)
	if problem != "" || !ok {
		return "an event must be one JSON object"
	}
	event := newRecord()
	for _, field := range l.event.Fields {
		value, has := sent.Fields[field.Name]
		var fits bool
		switch field.Type {
		case "Text":
			if !has {
				value = ""
			}
			_, fits = value.(string)
		case "Number":
			if !has {
				value = big.NewInt(0)
			}
			_, whole := value.(*big.Int)
			_, part := value.(float64)
			fits = whole || part
		case "Text[]":
			if !has {
				value = []Value{}
			}
			var items []Value
			items, fits = value.([]Value)
			for _, item := range items {
				_, text := item.(string)
				fits = fits && text
			}
		}
		if !fits {
			return fmt.Sprintf("an event's %s must be %s", field.Name, field.Type)
		}
		event.set(field.Name, value)
	}
	next, problem := l.call(l.on, l.app, event)
	if problem != "" {
		return problem
	}
	l.app = next
	return ""
}

// checkedProgram loads a program as `run` does, and gives back why it was
// refused instead of ending.
func checkedProgram(path string) (*Program, string) {
	program, failure := loadModules(path)
	if failure != nil {
		return nil, failure.message
	}
	stored, refused := LowerStores(LowerDirect(LowerAmbient(program)))
	if refused != "" {
		return nil, refused
	}
	lowered, refused := LowerThinking(stored)
	if refused != "" {
		return nil, refused
	}
	evidenced, refused := LowerModelEvidence(lowered)
	if refused != "" {
		return nil, refused
	}
	program = AddMainWorkflow(FillDefaults(LowerValues(evidenced)))
	if refused := Check(program); refused != nil {
		return nil, refused.Error()
	}
	return program, ""
}
