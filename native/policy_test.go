package main

import "testing"

// Both engines must refuse the same declaration in the same words: a tool
// whose name or operation says it writes must be `access: execute`.
func TestRiskyDeclarationIsRefusedAsTheReferenceRefusesIt(t *testing.T) {
	program, err := Parse(`
record Q { text: Text }
record A { text: Text }

tool ask_outside {
  source system "outside"
  operation: "write"
  access: observe
  input: Q
  output: A
}

workflow w(q: Q) -> A {
  a = ask_outside(q)
}
`)
	if err != nil {
		t.Fatalf("parse: %v", err)
	}
	err = Check(program)
	if err == nil {
		t.Fatal("a write declared observe checked")
	}
	want := "Tool 'ask_outside' does something that asks first (write), so it must be declared access: execute"
	failure, ok := err.(*CheckError)
	if !ok {
		t.Fatalf("refusal was %T, not a check failure", err)
	}
	if failure.Message != want {
		t.Fatalf("refusal = %q, want %q", failure.Message, want)
	}
}

func TestWritingInsideKosikaIsNotAWorldChange(t *testing.T) {
	for _, source := range []string{"board:crew", "memory:books"} {
		action, _ := policyRuling("post", "post", source)
		if action != "read" {
			t.Fatalf("%s: posting inside Kosika was %q", source, action)
		}
	}
	action, reason := policyRuling("post_crew", "post", "board:")
	if action != "read" || reason == "" {
		t.Fatalf("a board post was %q (%s)", action, reason)
	}
	action, _ = policyRuling("write_file", "write", "system:files")
	if action != "risky" {
		t.Fatalf("writing a file was %q", action)
	}
}
