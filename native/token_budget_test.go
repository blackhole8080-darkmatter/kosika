package main

import (
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// `budget N tokens`, as the reference's tests/test_token_budget.py: the
// models' own reported usage, counted over the whole run.
const askTwice = `record Job { text: Text }
record Said { text: Text }

model thinker {
  input: Job
  output: Said as text
}

workflow main(a: Job) -> Said {
  budget 100 tokens
  first = use_model thinker(a.text)
  said = use_model thinker(first.text)
}
`

// tokenServer answers each request with the next usage in turn, as an
// OpenAI-style service ("" leaves usage out) or as Ollama.
func tokenServer(t *testing.T, ollama bool, usages ...string) (string, *int) {
	asked := 0
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		usage := usages[min(asked, len(usages)-1)]
		asked++
		w.Header().Set("Content-Type", "application/json")
		if ollama {
			fmt.Fprintf(w, `{"message": {"role": "assistant", "content": "fine"}, "done": true%s}`, usage)
			return
		}
		fmt.Fprintf(w, `{"choices": [{"message": {"role": "assistant", "content": "fine"}, "finish_reason": "stop"}]%s}`, usage)
	}))
	t.Cleanup(server.Close)
	return server.URL, &asked
}

func runTokens(t *testing.T, source, url string, ollama bool) (int, string) {
	folder := t.TempDir()
	program := filepath.Join(folder, "ask.kos")
	given := filepath.Join(folder, "ask.json")
	trace := filepath.Join(folder, "trace.jsonl")
	os.WriteFile(program, []byte(source), 0o644)
	os.WriteFile(given, []byte(`{"a": {"text": "hello"}}`), 0o644)
	args := []string{program, "--input", given, "--model", "m", "--model-url", url, "--trace", trace}
	if ollama {
		args = append(args, "--model-protocol", "ollama")
	}
	code := runCommand(args)
	written, _ := os.ReadFile(trace)
	return code, string(written)
}

func total(n int) string { return fmt.Sprintf(`, "usage": {"total_tokens": %d}`, n) }

func TestTokenBudget(t *testing.T) {
	t.Run("a run inside its tokens finishes", func(t *testing.T) {
		url, _ := tokenServer(t, false, total(30), total(40))
		if code, trace := runTokens(t, askTwice, url, false); code != 0 || !strings.Contains(trace, `"max_tokens": 100`) {
			t.Fatalf("code %d, trace:\n%s", code, trace)
		}
	})
	t.Run("a run that passes its tokens stops with a budget error", func(t *testing.T) {
		url, _ := tokenServer(t, false, total(60), total(60))
		code, trace := runTokens(t, askTwice, url, false)
		if code == 0 || !strings.Contains(trace, `"code": "budget"`) {
			t.Fatalf("code %d, trace:\n%s", code, trace)
		}
	})
	t.Run("the answer that crosses the limit is the last one asked", func(t *testing.T) {
		url, asked := tokenServer(t, false, total(150), total(1))
		code, trace := runTokens(t, askTwice, url, false)
		if code == 0 || *asked != 1 || !strings.Contains(trace, `"code": "budget"`) {
			t.Fatalf("code %d, asked %d, trace:\n%s", code, *asked, trace)
		}
	})
	t.Run("an answer that does not say its tokens stops the run", func(t *testing.T) {
		url, _ := tokenServer(t, false, "", total(10))
		code, trace := runTokens(t, askTwice, url, false)
		if code == 0 || !strings.Contains(trace, `"code": "usage_unknown"`) {
			t.Fatalf("code %d, trace:\n%s", code, trace)
		}
	})
	t.Run("prompt and completion tokens add up when there is no total", func(t *testing.T) {
		url, asked := tokenServer(t, false, `, "usage": {"prompt_tokens": 70, "completion_tokens": 40}`, total(1))
		if code, trace := runTokens(t, askTwice, url, false); code == 0 || *asked != 1 || !strings.Contains(trace, `"code": "budget"`) {
			t.Fatalf("code %d, asked %d, trace:\n%s", code, *asked, trace)
		}
	})
	t.Run("ollama's counts are read", func(t *testing.T) {
		url, asked := tokenServer(t, true, `, "prompt_eval_count": 50, "eval_count": 20`)
		if code, trace := runTokens(t, askTwice, url, true); code == 0 || *asked != 2 || !strings.Contains(trace, `"code": "budget"`) {
			t.Fatalf("code %d, asked %d, trace:\n%s", code, *asked, trace)
		}
	})
	t.Run("a program without the budget does not need usage", func(t *testing.T) {
		url, _ := tokenServer(t, false, "")
		code, trace := runTokens(t, strings.Replace(askTwice, "  budget 100 tokens\n", "", 1), url, false)
		if code != 0 || strings.Contains(trace, "max_tokens") {
			t.Fatalf("code %d, trace:\n%s", code, trace)
		}
	})
}

func TestTokenBudgetChecks(t *testing.T) {
	for _, budget := range []string{"0 tokens", "5 tokens, 6 tokens", "100000001 tokens"} {
		source := strings.Replace(askTwice, "100 tokens", budget, 1)
		if problem := checkProblem(source); problem == "" {
			t.Fatalf("budget %q should be refused", budget)
		}
	}
	if problem := checkProblem(strings.Replace(askTwice, "100 tokens", "100000000 tokens, 2 model calls", 1)); problem != "" {
		t.Fatalf("the largest token budget should check: %s", problem)
	}
}

func checkProblem(source string) string {
	folder := t2Folder()
	path := filepath.Join(folder, "main.kos")
	os.WriteFile(path, []byte(source), 0o644)
	_, problem := loadChecked(path)
	return problem
}

func t2Folder() string {
	folder, _ := os.MkdirTemp("", "kosika-tokens-")
	return folder
}

// The words a stopped run says are the reference's own.
func TestTokenBudgetWords(t *testing.T) {
	said := func(r *run, tokens *int) (message, code string) {
		defer func() {
			if stopped, ok := recover().(*budgetError); ok {
				message, code = stopped.Message, stopped.Code
			}
		}()
		r.countTokens(&modelResponse{Tokens: tokens})
		r.tokensLeft()
		return "", ""
	}
	sixty := 60
	r := &run{maxTokens: 100}
	if m, _ := said(r, &sixty); m != "" {
		t.Fatalf("60 of 100 should not stop: %s", m)
	}
	if m, c := said(r, &sixty); m != "token budget of 100 exceeded: 120 used" || c != "budget" {
		t.Fatalf("got %q %q", m, c)
	}
	if m, c := said(&run{maxTokens: 100}, nil); m != "The model did not say how many tokens it used, so the token budget cannot be kept" || c != "usage_unknown" {
		t.Fatalf("got %q %q", m, c)
	}
	hundred := 100
	if m, _ := said(&run{maxTokens: 100}, &hundred); m != "token budget of 100 is used up" {
		t.Fatalf("got %q", m)
	}
	if m, _ := said(&run{}, nil); m != "" {
		t.Fatalf("no budget, no usage needed: %q", m)
	}
}
