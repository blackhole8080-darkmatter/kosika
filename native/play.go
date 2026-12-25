package main

// `play FILE.kos` opens a live app in a page on this computer. `play FILE.kos
// --save PAGE.html` makes one file that holds the app and this engine, which
// opens by itself on any computer or phone with a modern browser.

import (
	"bytes"
	"compress/gzip"
	_ "embed"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"time"
)

//go:embed play_page.html
var playPage string

// mostPages is how many open pages keep their app; the oldest goes first.
const mostPages = 32

// mostKept is how many bytes of an app a page may hand back: about what a
// browser keeps for one page.
const mostKept = 8 << 20

// A packedApp is a program's own files, for a page that holds them.
type packedApp struct {
	Entry string            `json:"entry"`
	Files map[string]string `json:"files"`
}

// shown is the answer a page reads: what to show, or what went wrong.
func shown(live *liveApp, problem string) string {
	view, app := "null", "null"
	if live != nil {
		seen, keep, failed := live.see()
		if failed == "" {
			view = seen
			if keep {
				app = pyJSON(live.app, false)
			}
		} else if problem == "" {
			problem = failed
		}
	}
	return `{"view": ` + view + `, "app": ` + app + `, "problem": ` + pyJSON(problem, false) + `}`
}

func playCommand(args []string) int {
	const usage = "usage: kosika-native play FILE.kos [--port PORT] [--save PAGE.html [--engine-folder DIR]]"
	path, port, save, folder := "", "8620", "", ""
	for i := 0; i < len(args); i++ {
		name, value, joined := strings.Cut(args[i], "=")
		if !strings.HasPrefix(name, "--") {
			if path != "" {
				fmt.Fprintln(os.Stderr, usage)
				return 2
			}
			path = args[i]
			continue
		}
		into := map[string]*string{"--port": &port, "--save": &save, "--engine-folder": &folder}[name]
		if into == nil {
			fmt.Fprintln(os.Stderr, usage)
			return 2
		}
		if !joined {
			if i+1 >= len(args) {
				fmt.Fprintf(os.Stderr, "%s needs a value\n", name)
				return 2
			}
			i++
			value = args[i]
		}
		*into = value
	}
	if number, err := strconv.Atoi(port); path == "" || err != nil || number < 0 || number > 65535 {
		fmt.Fprintln(os.Stderr, usage)
		return 2
	}
	files := map[string]string{}
	moduleRead = func(read string, raw []byte) { files[read] = string(raw) }
	program, problem := checkedProgram(path)
	moduleRead = nil
	if problem != "" {
		fmt.Fprintf(os.Stderr, "Check failed: %s\n", problem)
		return 2
	}
	if _, problem = openLive(program); problem != "" {
		fmt.Fprintf(os.Stderr, "Not an app: %s\n", problem)
		return 2
	}
	if save != "" {
		return savePage(path, save, folder, files)
	}
	return playHere(path, port)
}

// appTitle is the page's name: the program's file name in words.
func appTitle(path string) string {
	name := strings.TrimSuffix(filepath.Base(path), ".kos")
	return strings.ToUpper(name[:1]) + strings.ReplaceAll(name[1:], "_", " ")
}

func pageFor(path, scripts string) string {
	title := strings.NewReplacer("&", "&amp;", "<", "&lt;", ">", "&gt;").Replace(appTitle(path))
	page := strings.Replace(playPage, "<!--title-->", title, 1)
	return strings.Replace(page, "<!--engine-->", scripts, 1)
}

// playHere serves the page and answers its events, to this computer only.
func playHere(path, port string) int {
	listener, err := net.Listen("tcp", "127.0.0.1:"+port)
	if err != nil {
		fmt.Fprintf(os.Stderr, "play: %v\n", err)
		return 2
	}
	address := listener.Addr().String()
	fmt.Fprintf(os.Stderr, "Open http://%s/ to use %s. Press Ctrl+C here to stop.\n", address, filepath.Base(path))
	server := &http.Server{Handler: playHandler(path, address), ReadHeaderTimeout: 10 * time.Second}
	if err := server.Serve(listener); err != nil {
		fmt.Fprintf(os.Stderr, "play: %v\n", err)
		return 2
	}
	return 0
}

func playHandler(path, address string) http.Handler {
	_, port, _ := net.SplitHostPort(address)
	// One event at a time: the engine's limits belong to the whole process.
	var turn sync.Mutex
	open := map[int]*liveApp{}
	newest := 0
	reply := func(w http.ResponseWriter, body string) {
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("Cache-Control", "no-store")
		_, _ = io.WriteString(w, body)
	}
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		// Only this computer's own page may ask: another site that points
		// its name here arrives with that name.
		if r.Host != "127.0.0.1:"+port && r.Host != "localhost:"+port {
			http.Error(w, "not here", http.StatusForbidden)
			return
		}
		if r.Method == http.MethodGet && r.URL.Path == "/" {
			w.Header().Set("Content-Type", "text/html; charset=utf-8")
			w.Header().Set("Cache-Control", "no-store")
			_, _ = io.WriteString(w, pageFor(path, ""))
			return
		}
		if r.Method != http.MethodPost || r.Header.Get("Content-Type") != "application/json" {
			http.NotFound(w, r)
			return
		}
		turn.Lock()
		defer turn.Unlock()
		switch r.URL.Path {
		case "/open":
			// Read again each time, so a reloaded page shows the saved file.
			program, problem := checkedProgram(path)
			var live *liveApp
			if problem == "" {
				live, problem = openLive(program)
			}
			newest++
			open[newest] = live
			delete(open, newest-mostPages)
			answer := shown(live, problem)
			reply(w, `{"page": `+strconv.Itoa(newest)+`, `+answer[1:])
		case "/event", "/restore":
			body, err := io.ReadAll(io.LimitReader(r.Body, mostKept))
			page, number := strconv.Atoi(r.URL.Query().Get("page"))
			live := open[page]
			if err != nil || number != nil || live == nil {
				reply(w, shown(nil, "this page is from before; reload it"))
				return
			}
			if r.URL.Path == "/restore" {
				reply(w, shown(live, live.restore(string(body))))
				return
			}
			reply(w, shown(live, live.happen(string(body))))
		default:
			http.NotFound(w, r)
		}
	})
}

// savePage writes one page that holds the app, its files and the engine.
func savePage(path, save, folder string, files map[string]string) int {
	if folder == "" {
		if home, err := os.UserHomeDir(); err == nil {
			folder = filepath.Join(home, ".kosika", "bin", "browser")
		}
	}
	engine, err := os.ReadFile(filepath.Join(folder, "kosika.wasm"))
	starter, starterErr := os.ReadFile(filepath.Join(folder, "wasm_exec.js"))
	if err != nil || starterErr != nil {
		fmt.Fprintf(os.Stderr, "The engine for web pages is not in %s. `kosika play FILE.kos --save PAGE.html` builds it when Go is installed.\n", folder)
		return 2
	}
	resolved := realPath(path)
	packed := packedApp{Files: map[string]string{}}
	name := func(file string) string {
		relative, err := filepath.Rel(filepath.Dir(resolved), file)
		if err != nil {
			relative = filepath.Base(file)
		}
		return "/app/" + filepath.ToSlash(relative)
	}
	packed.Entry = name(resolved)
	for file, text := range files {
		packed.Files[name(file)] = text
	}
	app, err := json.Marshal(packed) // writes < as \u003c, so no text can end the script
	if err != nil {
		fmt.Fprintf(os.Stderr, "play: %v\n", err)
		return 2
	}
	var small bytes.Buffer
	squeeze, _ := gzip.NewWriterLevel(&small, gzip.BestCompression)
	_, _ = squeeze.Write(engine)
	_ = squeeze.Close()
	scripts := `<script type="application/json" id="app">` + string(app) + "</script>\n" +
		`<script type="text/plain" id="engine">` + base64.StdEncoding.EncodeToString(small.Bytes()) + "</script>\n" +
		"<script>" + strings.ReplaceAll(string(starter), "</script", `<\/script`) + "</script>"
	page := pageFor(path, scripts)
	if err := os.WriteFile(save, []byte(page), 0o644); err != nil {
		fmt.Fprintf(os.Stderr, "play: %v\n", err)
		return 2
	}
	fmt.Printf("Saved %s (%.1f MB). It opens by itself in a browser, with no server and no network.\n", save, float64(len(page))/1e6)
	return 0
}
