package main

import (
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

const counterApp = `import "std/live.kos"
record Counter { count: Number }
fn start() -> Counter { return {count: 0} }
fn on(app: Counter, event: Event) -> Counter {
  if event.name == "break" { return {count: [1, 2][app.count + 5]} }
  if event.name == "spin" { while true { let a = 1 } }
  return if event.name == "add" { {count: app.count + 1} } else { app }
}
fn look(app: Counter) -> View {
  return stack([words(f"Clicked {app.count} times"), button("Add one", "add")])
}
`

func writtenApp(t *testing.T, source string) string {
	t.Helper()
	path := filepath.Join(t.TempDir(), "my_counter.kos")
	if err := os.WriteFile(path, []byte(source), 0o600); err != nil {
		t.Fatal(err)
	}
	return path
}

func openedApp(t *testing.T, source string) (*liveApp, string) {
	t.Helper()
	program, problem := checkedProgram(writtenApp(t, source))
	if problem != "" {
		t.Fatal(problem)
	}
	return openLive(program)
}

func TestAnAppAnswersEventsAndSurvivesAFault(t *testing.T) {
	live, problem := openedApp(t, counterApp)
	if problem != "" {
		t.Fatal(problem)
	}
	shows := func(times string) {
		t.Helper()
		seen, _, problem := live.see()
		if problem != "" || !strings.Contains(seen, "Clicked "+times+" times") {
			t.Fatalf("wanted %s, saw %s %s", times, seen, problem)
		}
	}
	shows("0")
	if problem := live.happen(`{"name": "add", "held": ["left"], "chance": 0.5}`); problem != "" {
		t.Fatal(problem)
	}
	shows("1")
	for _, bad := range []string{`{"name": "break"}`, `{"name": "spin"}`} {
		if problem := live.happen(bad); !strings.HasPrefix(problem, "`on` stopped: ") {
			t.Fatalf("%s gave %q", bad, problem)
		}
		shows("1")
	}
	for _, bad := range []string{`[]`, `{"name": 4}`, `{"held": [1]}`, `{"x": "far"}`, `not json`} {
		if live.happen(bad) == "" {
			t.Fatalf("%s was taken", bad)
		}
	}
	// The limits are for one event, not for the whole time a page is open.
	for i := 0; i < 3000; i++ {
		if problem := live.happen(`{"name": "add"}`); problem != "" {
			t.Fatal(problem)
		}
	}
	shows("3001")
}

func TestWhatIsNotAnAppIsToldWhatItNeeds(t *testing.T) {
	for source, wanted := range map[string]string{
		"fn start() -> Number { return 1 }\n":                                         "std/live.kos",
		"import \"std/live.kos\"\nfn start() -> Number { return 1 }\n":                "an app needs `fn on(app: Number, event: Event) -> Number`",
		strings.Replace(counterApp, "fn look(app: Counter)", "fn look(n: Number)", 1): "`look` must be",
	} {
		if strings.Contains(source, "fn look(n") {
			source = strings.Replace(source, "app.count} times", "n} times", 1)
		}
		if _, problem := openedApp(t, source); !strings.Contains(problem, wanted) {
			t.Fatalf("wanted %q, got %q", wanted, problem)
		}
	}
}

func TestThePageAnswersThisComputerOnly(t *testing.T) {
	handler := playHandler(writtenApp(t, counterApp), "127.0.0.1:8620")
	ask := func(method, where, host, kind, body string) *httptest.ResponseRecorder {
		request := httptest.NewRequest(method, where, strings.NewReader(body))
		request.Host = host
		request.Header.Set("Content-Type", kind)
		answer := httptest.NewRecorder()
		handler.ServeHTTP(answer, request)
		return answer
	}
	const here, data = "127.0.0.1:8620", "application/json"
	if got := ask("GET", "/", here, "", ""); got.Code != 200 || !strings.Contains(got.Body.String(), "<title>My counter</title>") {
		t.Fatal(got.Code, got.Body.String())
	}
	if got := ask("GET", "/", "elsewhere.example", "", ""); got.Code != 403 {
		t.Fatal(got.Code)
	}
	// A form on another site can only send plain text.
	if got := ask("POST", "/open", here, "text/plain", "{}"); got.Code != 404 {
		t.Fatal(got.Code)
	}
	ask("POST", "/open", here, data, "{}")
	ask("POST", "/open", here, data, "{}")
	ask("POST", "/event?page=1", here, data, `{"name": "add"}`)
	if got := ask("POST", "/event?page=1", here, data, `{"name": "add"}`).Body.String(); !strings.Contains(got, "Clicked 2 times") {
		t.Fatal(got)
	}
	if got := ask("POST", "/event?page=2", here, data, `{"name": "add"}`).Body.String(); !strings.Contains(got, "Clicked 1 times") {
		t.Fatal("two pages share one app:", got)
	}
	if got := ask("POST", "/event?page=9", here, data, `{}`).Body.String(); !strings.Contains(got, "reload it") {
		t.Fatal(got)
	}
}

func TestAnAppIsKeptOnlyWhenItAsksAndOnlyWhenItFits(t *testing.T) {
	live, problem := openedApp(t, strings.Replace(counterApp, `return stack([words(f"Clicked {app.count} times"), button("Add one", "add")])`,
		`return kept(stack([words(f"Clicked {app.count} times"), button("Add one", "add")]), "counter")`, 1))
	if problem != "" {
		t.Fatal(problem)
	}
	live.happen(`{"name": "add", "day": "2026-12-31", "clock": 1800000000}`)
	if got := shown(live, ""); !strings.Contains(got, `"app": {"count": 1}`) {
		t.Fatal(got)
	}
	if problem := live.restore(`{"count": 41}`); problem != "" {
		t.Fatal(problem)
	}
	live.happen(`{"name": "add"}`)
	for _, bad := range []string{`{"count": "many"}`, `{}`, `{"count": 1, "more": 2}`, `[]`, `not json`} {
		if live.restore(bad) == "" {
			t.Fatalf("%s was put back", bad)
		}
	}
	if got := shown(live, ""); !strings.Contains(got, "Clicked 42 times") {
		t.Fatal(got)
	}
	plain, _ := openedApp(t, counterApp)
	if got := shown(plain, ""); !strings.Contains(got, `"app": null`) {
		t.Fatal(got)
	}
}
