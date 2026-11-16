package main

import (
	"math/big"
	"testing"
)

func replayTestObjectSchema(properties *Record, required ...string) *Record {
	requiredValues := make([]Value, len(required))
	for index, name := range required {
		requiredValues[index] = name
	}
	schema := newRecord()
	schema.set("type", "object")
	schema.set("properties", properties)
	schema.set("required", requiredValues)
	schema.set("additionalProperties", false)
	return schema
}

func replayTestStringSchema() *Record {
	schema := newRecord()
	schema.set("type", "string")
	return schema
}

func replayTestModelTrace(verification Value) []Value {
	arguments := newRecord()
	inputSchema := replayTestObjectSchema(newRecord())
	outputProperties := newRecord()
	outputProperties.set("text", replayTestStringSchema())
	outputSchema := replayTestObjectSchema(outputProperties, "text")

	result := newRecord()
	result.set("text", "ok")

	start := newRecord()
	start.set("event", "run_start")
	start.set("workflow", "main")
	start.set("trace_version", big.NewInt(5))
	start.set("output_schema", outputSchema)

	step := newRecord()
	step.set("event", "step_start")
	step.set("step", "answer")

	call := newRecord()
	call.set("event", "model_call")
	call.set("model", "writer")
	call.set("arguments", arguments)
	call.set("input_schema", inputSchema)
	call.set("output_schema", outputSchema)
	call.set("expression_events", []Value{})

	returned := newRecord()
	returned.set("event", "model_return")
	returned.set("model", "writer")
	returned.set("result", result)
	returned.set("content", `{"text":"ok"}`)
	returned.set("finish_reason", "stop")
	returned.set("verified", verification)

	completed := newRecord()
	completed.set("event", "step_complete")
	completed.set("step", "answer")
	completed.set("result", result)

	finish := newRecord()
	finish.set("event", "run_complete")
	finish.set("workflow", "main")
	finish.set("result", result)

	return []Value{start, step, call, returned, completed, finish}
}

func replayTestError(t *testing.T, events []Value) (message string) {
	t.Helper()
	defer func() {
		caught := recover()
		if caught == nil {
			t.Fatal("replay unexpectedly accepted malformed verifier metadata")
		}
		failure, ok := caught.(*replayError)
		if !ok {
			t.Fatalf("replay panicked with %T, want *replayError", caught)
		}
		message = failure.message
	}()
	replayEvents(events, 0)
	return ""
}

func TestReplayAcceptsWellFormedWorkflowVerification(t *testing.T) {
	verification := newRecord()
	verification.set("workflow", "check_answer")
	verification.set("complaint", "")

	got := replayEvents(replayTestModelTrace(verification), 0)
	want := newRecord()
	want.set("text", "ok")
	if !sameJSON(got, want) {
		t.Fatalf("replayed result = %s, want %s", pyReprAny(got), pyReprAny(want))
	}
}

func TestReplayRejectsRefusingWorkflowVerification(t *testing.T) {
	verification := newRecord()
	verification.set("workflow", "check_answer")
	verification.set("complaint", "answer is unsupported")

	message := replayTestError(t, replayTestModelTrace(verification))
	if message != "Trace keeps an answer its own check refused" {
		t.Fatalf("unexpected replay error: %s", message)
	}
}

func TestReplayRejectsMalformedWorkflowVerification(t *testing.T) {
	tests := []struct {
		name         string
		verification *Record
	}{
		{
			name: "numeric complaint",
			verification: func() *Record {
				r := newRecord()
				r.set("workflow", "check_answer")
				r.set("complaint", big.NewInt(7))
				return r
			}(),
		},
		{
			name: "missing complaint",
			verification: func() *Record {
				r := newRecord()
				r.set("workflow", "check_answer")
				return r
			}(),
		},
		{
			name: "missing workflow",
			verification: func() *Record {
				r := newRecord()
				r.set("complaint", "")
				return r
			}(),
		},
		{
			name: "wrong workflow type",
			verification: func() *Record {
				r := newRecord()
				r.set("workflow", big.NewInt(1))
				r.set("complaint", "")
				return r
			}(),
		},
		{
			name: "blank workflow",
			verification: func() *Record {
				r := newRecord()
				r.set("workflow", "  \t")
				r.set("complaint", "")
				return r
			}(),
		},
		{
			name: "unexpected field",
			verification: func() *Record {
				r := newRecord()
				r.set("workflow", "check_answer")
				r.set("complaint", "")
				r.set("extra", true)
				return r
			}(),
		},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			message := replayTestError(t, replayTestModelTrace(test.verification))
			if message == "" {
				t.Fatal("malformed verification was rejected without a diagnostic")
			}
		})
	}
}
