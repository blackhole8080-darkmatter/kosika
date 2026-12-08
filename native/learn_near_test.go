package main

import (
	"math/big"
	"path/filepath"
	"testing"
)

// `learn near`, as the reference's NearLearnTests: a question written
// differently is answered from what was kept, for the same inputs, figures
// and capitals.
func TestLearnNear(t *testing.T) {
	store := newLessonStore(filepath.Join(t.TempDir(), "memory"))
	keep := func(question string, amount int64) string {
		context := lessonContext(map[string]Value{"text": question, "amount": big.NewInt(amount)}, question)
		store.keep("reply", question, "kept", question, &context)
		return context
	}
	ask := func(question string, amount int64) Value {
		context := lessonContext(map[string]Value{"text": question, "amount": big.NewInt(amount)}, question)
		if found := store.recallNear("reply", question, context, nil); found != nil {
			return found.answer
		}
		return nil
	}
	if context := keep("How do I change my card now?", 5); context != `{"amount":5}` {
		t.Fatalf("context %s, want the reference's {\"amount\":5}", context)
	}
	if ask("change my card now how do I?", 5) != "kept" {
		t.Fatalf("a question in another order should be answered from what was kept")
	}
	if ask("change my card now how do I?", 6) != nil {
		t.Fatalf("another input must ask the model")
	}
	keep("the balance is +15 today", 0)
	if ask("the balance is -15 today", 0) != nil {
		t.Fatalf("a near step never carries other figures")
	}
	keep("compare US and us please", 0)
	if ask("compare us and US please", 0) != nil {
		t.Fatalf("a near step never moves words in capitals")
	}
	if ask("Where do I update my payment method?", 5) != nil {
		t.Fatalf("a question that reads too differently is asked")
	}
}

func TestLearnNearParses(t *testing.T) {
	program, err := Parse(`record Ticket { text: Text }
record Said { text: Text }
model writer { input: Ticket output: Said }
workflow reply(t: Ticket) -> Said {
  said = use_model writer(text: t.text) learn near otherwise {text: "none"}
}
`)
	if err != nil {
		t.Fatal(err)
	}
	if step := program.Workflows[0].Steps[0]; !step.Learns || !step.LearnNear {
		t.Fatalf("learn near should parse as a near learning step")
	}
}
