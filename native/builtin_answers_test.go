package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// The Go engine's half of tests/test_builtin_answers.py: every built-in
// method and operator must give the answer, or the failure, written in
// conformance/builtin_answers.jsonl, to the last digit.
func TestBuiltinAnswers(t *testing.T) {
	data, err := os.ReadFile(filepath.Join("..", "conformance", "builtin_answers.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	wrong := 0
	for _, text := range strings.Split(strings.TrimSpace(string(data)), "\n") {
		parsed, problem := parseStrictJSON(strings.TrimSpace(text))
		if problem != "" {
			t.Fatalf("%s: %s", text, problem)
		}
		line := parsed.(*Record)
		want := "fails " + pyJSON(line.Fields["fails"], false)
		if _, answered := line.Fields["value"]; answered {
			want = "value " + pyJSON(line.Fields["value"], false)
		}
		if got := builtinAnswer(line); got != want {
			if wrong++; wrong <= 10 {
				t.Errorf("%s\n  gave %s", text, got)
			}
		}
	}
	if wrong > 0 {
		t.Errorf("%d answers differ", wrong)
	}
}

func builtinAnswer(line *Record) (said string) {
	defer func() {
		if problem := recover(); problem != nil {
			failure, expected := problem.(*RunError)
			if !expected {
				panic(problem)
			}
			said = "fails " + pyJSON(failure.Message, false)
		}
	}()
	given := listOf(line.Fields["given"])
	if number, ok := line.Fields["text_of"]; ok {
		return "value " + pyJSON(formatNumber(number), false)
	}
	if sign, ok := line.Fields["operator"].(string); ok {
		switch sign {
		case "<":
			return "value " + pyJSON(compareNumbers(given[0], given[1]) < 0, false)
		case "==":
			return "value " + pyJSON(valueEqual(given[0], given[1]), false)
		}
		return "value " + pyJSON(arithmetic(sign, given[0], given[1]), false)
	}
	found, ok := methodFor(given[0], textOf(line.Fields["method"]))
	if !ok {
		return "no such method"
	}
	return "value " + pyJSON(found.apply(given[0], given[1:]), false)
}
