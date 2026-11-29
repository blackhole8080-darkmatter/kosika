package main

import "testing"

// G11: `ask agent(x) then EXPR until done, at most N`. Both engines read it,
// both refuse the same mistakes, and both stop on the agent's own done.
const askLoopSource = `
record Goal { text: Text }
record Question { text: Text }
record Round { done: Bool answer: Text }

model planner { input: Question output: Round }

agent worker {
  model: planner
  max_steps: 1
}

fn again(g: Goal, last: Round) -> Text {
  return g.text + " | saw " + last.answer
}

workflow look(g: Goal) -> Round {
  last = ask worker(g.text) then again(g, round) until done, at most 3
}
`

func TestAskLoopReadsAndChecks(t *testing.T) {
	program, err := Parse(askLoopSource)
	if err != nil {
		t.Fatalf("parse: %v", err)
	}
	if err := Check(program); err != nil {
		t.Fatalf("check: %v", err)
	}
	var workflow *WorkflowDecl
	for _, item := range program.Workflows {
		if item.Name == "look" {
			workflow = item
		}
	}
	if workflow == nil {
		t.Fatal("workflow look was not read")
	}
	call := workflow.Steps[0].Call
	if !call.UntilDone || call.MaxRounds != 3 || call.Next == nil {
		t.Fatalf("ask loop read as %+v", call)
	}
}

func TestAskLoopRefusals(t *testing.T) {
	for name, source := range map[string]string{
		"no done": replaceOnce(askLoopSource,
			"record Round { done: Bool answer: Text }",
			"record Round { answer: Text }"),
		"done is not a bool": replaceOnce(askLoopSource,
			"record Round { done: Bool answer: Text }",
			"record Round { done: Text answer: Text }"),
		"then gives another type": replaceOnce(askLoopSource,
			"fn again(g: Goal, last: Round) -> Text {",
			"fn again(g: Goal, last: Round) -> Goal {"),
		"too few rounds": replaceOnce(askLoopSource, "at most 3", "at most 0"),
		"too many rounds": replaceOnce(askLoopSource,
			"at most 3", "at most 40"),
		"no then": replaceOnce(askLoopSource,
			"then again(g, round) ", ""),
	} {
		program, err := Parse(source)
		if err != nil {
			continue // a parse refusal is a refusal too
		}
		if err := Check(program); err == nil {
			t.Fatalf("%s: the program checked", name)
		}
	}
}

// The loop itself, run: two answers are scripted, so an engine that asked
// once would answer "a page with links" and fail the first expectation.
const askLoopScripted = askLoopSource + `
test "round two sees round one" {
  answers planner: [{done: false, answer: "a page with links"}, {done: true, answer: "X is here"}]
  said: Round = look({text: "find X"})
  expect said.answer == "X is here"
  expect said.done == true
}

test "the loop stops at the last round" {
  answers planner: [{done: false, answer: "one"}, {done: false, answer: "two"}, {done: false, answer: "three"}]
  said: Round = look({text: "find X"})
  expect said.answer == "three"
}
`

func TestAskLoopRunsInRounds(t *testing.T) {
	program, err := Parse(askLoopScripted)
	if err != nil {
		t.Fatalf("parse: %v", err)
	}
	if err := Check(program); err != nil {
		t.Fatalf("check: %v", err)
	}
	results := RunTests(program, "", "")
	if len(results) != 2 {
		t.Fatalf("ran %d tests, want 2", len(results))
	}
	for _, result := range results {
		if !result.Passed {
			t.Fatalf("%s: %s", result.Name, result.Message)
		}
	}
}

func TestSaysDone(t *testing.T) {
	answer := newRecord()
	answer.set("done", true)
	if !saysDone(answer) {
		t.Fatal("done: true was not read as done")
	}
	answer.set("done", false)
	if saysDone(answer) {
		t.Fatal("done: false was read as done")
	}
	if saysDone("done") {
		t.Fatal("a text was read as a done answer")
	}
}

func replaceOnce(source, old, replacement string) string {
	for at := 0; at+len(old) <= len(source); at++ {
		if source[at:at+len(old)] == old {
			return source[:at] + replacement + source[at+len(old):]
		}
	}
	return source
}
