// Kosika Studio, the installed app.
//
// This is the program the Start menu and Desktop icons open. It is a native
// Windows program with a window of its own; the page inside it is drawn by
// the system's WebView2 control, not by a browser. It starts Studio's server
// from the runtime installed beside it (a private Python and the Go engine),
// shows Studio when the server is ready, and stops the server when the window
// closes. On start it asks GitHub whether the studio branch has moved on, and
// if it has, offers "Update to the latest" inside the window.
//
// Layout of an install (see desktop/README.md):
//
//	Kosika Studio.exe     this program
//	app\                  Studio's code: a copy of the kosika repo, and VERSION
//	runtime\python\       the private Python that runs it
//	engine\kosika-native.exe  the Go engine
package main

import (
	"bufio"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"syscall"
	"time"
	"unsafe"

	webview2 "github.com/jchv/go-webview2"
	"golang.org/x/sys/windows"

	"kosika/desktop/kosi"
)

const (
	title         = "Kosika Studio"
	softwareTitle = "Kosika Software"
)

// installDir is the folder this program sits in.
func installDir() string {
	exe, err := os.Executable()
	if err != nil {
		return "."
	}
	return filepath.Dir(exe)
}

// dataDir is where the app keeps its log, settings and the window's own data.
func dataDir() string {
	if told := os.Getenv("KOSIKA_STUDIO_DATA"); told != "" {
		_ = os.MkdirAll(told, 0o755)
		return told
	}
	base := os.Getenv("LOCALAPPDATA")
	if base == "" {
		base, _ = os.UserHomeDir()
	}
	dir := filepath.Join(base, "Kosika Studio")
	_ = os.MkdirAll(dir, 0o755)
	return dir
}

type settings struct {
	AgentsHome string `json:"agents_home,omitempty"`
	// Folder is the folder Studio opens, as `kosika start FOLDER` takes it.
	Folder     string `json:"folder,omitempty"`
	SkipUpdate string `json:"skip_update,omitempty"`
}

func loadSettings() settings {
	var s settings
	if data, err := os.ReadFile(filepath.Join(dataDir(), "settings.json")); err == nil {
		_ = json.Unmarshal(data, &s)
	}
	return s
}

func saveSettings(s settings) {
	data, _ := json.MarshalIndent(s, "", "  ")
	_ = os.WriteFile(filepath.Join(dataDir(), "settings.json"), data, 0o644)
}

func messageBox(text string) {
	t, _ := windows.UTF16PtrFromString(title)
	m, _ := windows.UTF16PtrFromString(text)
	windows.MessageBox(0, m, t, windows.MB_OK|windows.MB_ICONERROR)
}

// ------------------------------------------------------------------ the server

// server is Studio's Python server, run as a child that cannot outlive us.
type server struct {
	mu  sync.Mutex
	cmd *exec.Cmd
	job windows.Handle
}

// newJob makes a job object that kills every process in it when the app's
// last handle to it closes, so the server never outlives the window, even
// when the app is ended from Task Manager.
func newJob() windows.Handle {
	job, err := windows.CreateJobObject(nil, nil)
	if err != nil {
		return 0
	}
	info := windows.JOBOBJECT_EXTENDED_LIMIT_INFORMATION{}
	info.BasicLimitInformation.LimitFlags = windows.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
	_, _ = windows.SetInformationJobObject(job, windows.JobObjectExtendedLimitInformation,
		uintptr(unsafe.Pointer(&info)), uint32(unsafe.Sizeof(info)))
	return job
}

func (s *server) environment(dir string, set settings) []string {
	env := os.Environ()
	add := func(key, value string) {
		for i, kv := range env {
			if strings.HasPrefix(strings.ToUpper(kv), strings.ToUpper(key)+"=") {
				env[i] = key + "=" + value
				return
			}
		}
		env = append(env, key+"="+value)
	}
	app := filepath.Join(dir, "app")
	add("KOSIKA_HOME", app)
	add("KOSIKA_STUDIO_INSTALLED", dir)
	if engine := filepath.Join(dir, "engine", "kosika-native.exe"); fileExists(engine) {
		add("KOSIKA_NATIVE", engine)
	}
	if os.Getenv("KOSIKA_AGENTS_HOME") == "" {
		if home := agentsHome(set); home != "" {
			add("KOSIKA_AGENTS_HOME", home)
		}
	}
	add("PYTHONUTF8", "1")
	add("PYTHONUNBUFFERED", "1") // the address is read from its output as it is printed
	add("PYTHONDONTWRITEBYTECODE", "1")
	return env
}

// start runs `python -m kosika.cli start --no-browser` and returns Studio's
// address once the server has printed it.
func (s *server) start(dir string, set settings, log io.Writer) (string, error) {
	python := filepath.Join(dir, "runtime", "python", "python.exe")
	if !fileExists(python) {
		return "", fmt.Errorf("the app's Python is missing: %s", python)
	}
	arguments := []string{"-m", "kosika.cli", "start", "--no-browser"}
	if set.Folder != "" {
		arguments = append(arguments, set.Folder)
	}
	return s.run(python, arguments, dir, set, log)
}

// startSoftware runs Kosika Software, the drawing editor, from the same
// runtime and engine, on a free port, and returns its address.
func (s *server) startSoftware(dir string, set settings, log io.Writer) (string, error) {
	python := filepath.Join(dir, "runtime", "python", "python.exe")
	script := filepath.Join(dir, "app", "examples", "ink_quality", "editor", "serve.py")
	for _, needed := range []string{python, script} {
		if !fileExists(needed) {
			return "", fmt.Errorf("a part of the app is missing: %s", needed)
		}
	}
	arguments := []string{script, "--port", "0"}
	if engine := filepath.Join(dir, "engine", "kosika-native.exe"); fileExists(engine) {
		arguments = append(arguments, "--engine", engine)
	}
	return s.run(python, arguments, dir, set, log)
}

// run starts the server program and waits for the address it prints.
func (s *server) run(python string, arguments []string, dir string, set settings, log io.Writer) (string, error) {
	cmd := exec.Command(python, arguments...)
	cmd.Dir = filepath.Join(dir, "app")
	cmd.Env = s.environment(dir, set)
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: windows.CREATE_NO_WINDOW}
	out, err := cmd.StdoutPipe()
	if err != nil {
		return "", err
	}
	cmd.Stderr = log
	if err := cmd.Start(); err != nil {
		return "", err
	}
	s.mu.Lock()
	s.cmd = cmd
	if s.job == 0 {
		s.job = newJob()
	}
	if s.job != 0 {
		if h, err := windows.OpenProcess(windows.PROCESS_SET_QUOTA|windows.PROCESS_TERMINATE, false, uint32(cmd.Process.Pid)); err == nil {
			_ = windows.AssignProcessToJobObject(s.job, h)
			windows.CloseHandle(h)
		}
	}
	s.mu.Unlock()

	found := make(chan string, 1)
	go func() {
		reader := bufio.NewScanner(out)
		sent := false
		for reader.Scan() {
			line := reader.Text()
			fmt.Fprintln(log, line)
			if at := strings.Index(line, "http://127.0.0.1:"); !sent && at >= 0 {
				found <- strings.TrimSpace(line[at:])
				sent = true
			}
		}
		if !sent {
			close(found)
		}
	}()
	select {
	case url, ok := <-found:
		if !ok {
			_ = cmd.Wait()
			return "", fmt.Errorf("its server stopped before it was ready")
		}
		return url, nil
	case <-time.After(90 * time.Second):
		s.stop()
		return "", fmt.Errorf("its server did not start within 90 seconds")
	}
}

// stop ends the server and everything it started. Killing only the Python
// process left its children running (an engine run, a model, a coder), and
// any of them still inside app\ kept Windows from moving that folder, so an
// update could never be put in place. Ending the whole job ends them all.
func (s *server) stop() {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.job != 0 {
		_ = windows.TerminateJobObject(s.job, 1)
		windows.CloseHandle(s.job)
		s.job = 0
	}
	if s.cmd != nil && s.cmd.Process != nil {
		_ = s.cmd.Process.Kill()
		_, _ = s.cmd.Process.Wait()
	}
	s.cmd = nil
}

// agentsHome is the kosika-agents folder: the one in settings, or else the
// first found in the usual places in the home folder (a projects folder at
// most one level down, such as ~\Aryan_Private\projects\kosika-agents).
func agentsHome(set settings) string {
	if set.AgentsHome != "" {
		return set.AgentsHome
	}
	profile, err := os.UserHomeDir()
	if err != nil {
		return ""
	}
	candidates := []string{
		filepath.Join(profile, "kosika-agents"),
		filepath.Join(profile, "projects", "kosika-agents"),
	}
	if matches, err := filepath.Glob(filepath.Join(profile, "*", "projects", "kosika-agents")); err == nil {
		candidates = append(candidates, matches...)
	}
	for _, candidate := range candidates {
		if info, err := os.Stat(filepath.Join(candidate, "agents")); err == nil && info.IsDir() {
			return candidate
		}
	}
	return ""
}

func fileExists(path string) bool {
	info, err := os.Stat(path)
	return err == nil && !info.IsDir()
}

// ------------------------------------------------------------------ the window

func main() {
	dir := installDir()
	data := dataDir()
	software := len(os.Args) > 1 && os.Args[1] == "--software"
	logName := "studio.log"
	if software {
		logName = "software.log" // Studio may be open too, with its own log
	}
	logFile, err := os.Create(filepath.Join(data, logName))
	if err != nil {
		logFile = os.Stderr
	}
	defer logFile.Close()
	fmt.Fprintf(logFile, "Kosika Studio %s, installed in %s\n", installedVersion(dir).short(), dir)

	set := loadSettings()
	srv := &server{}
	if software {
		runSoftware(dir, data, set, srv, logFile)
		return
	}
	up := &updater{dir: dir, data: data, log: logFile, settings: &set, srv: srv}
	// An update that could not be put in place last time is put in place
	// now, before anything runs from app\.
	up.finishPending()

	if len(os.Args) > 1 && os.Args[1] == "--web" {
		runWeb(dir, data, set, srv, up, logFile)
		return
	}

	// Kosi is Studio's window. Its body is built by Kosika's engine beside
	// this program while Studio's server starts.
	w := kosi.New(kosi.Options{
		Title:  title,
		Width:  1280,
		Height: 860,
		Engine: filepath.Join(dir, "engine", "kosika-native.exe"),
		Orb:    filepath.Join(dir, "app", "examples", "front_door", "kosi_orb.kos"),
	})
	native := &nativeShell{w: w, up: up}
	up.ui = native
	native.Waiting("Starting Kosika Studio…", "")

	go up.check()
	go func() {
		url, err := srv.start(dir, set, logFile)
		if err != nil {
			fmt.Fprintln(logFile, "start:", err)
			native.Waiting("Kosika Studio could not start: "+err.Error(), "The details are in "+filepath.Join(data, "studio.log"))
			return
		}
		fmt.Fprintln(logFile, "Studio is at", strings.SplitN(url, "?", 2)[0])
		native.Ready(url)
	}()
	go func() {
		if err := w.Run(); err != nil {
			fmt.Fprintln(logFile, "window:", err)
		}
		srv.stop()
		os.Exit(0)
	}()
	kosi.Main()
}

// runWeb is the old WebView2 window, kept behind --web as a way back to
// Studio's pages while the native Kosi window is new.
func runWeb(dir, data string, set settings, srv *server, up *updater, logFile *os.File) {
	w := openWeb(title, filepath.Join(data, "window"))
	if w == nil {
		messageBox("Kosika Studio --web needs the Microsoft Edge WebView2 Runtime. Open Kosika Studio without --web to use Kosi.")
		os.Exit(1)
	}
	defer w.Destroy()
	web := &webShell{w: w}
	up.ui = web
	showServer(title, web, data, "studio.log", logFile, func() (string, error) { return srv.start(dir, set, logFile) })
	w.Run()
	srv.stop()
}

// runSoftware is Kosika Software, the drawing editor, in a window of its own.
// Its pages are web pages, so WebView2 draws them; a picture you export goes
// to your Downloads folder.
func runSoftware(dir, data string, set settings, srv *server, logFile *os.File) {
	w := openWeb(softwareTitle, filepath.Join(data, "software-window"))
	if w == nil {
		messageBox("Kosika Software needs the Microsoft Edge WebView2 Runtime, a free download from Microsoft.")
		os.Exit(1)
	}
	defer w.Destroy()
	showServer(softwareTitle, &webShell{w: w, asIs: true}, data, "software.log", logFile,
		func() (string, error) { return srv.startSoftware(dir, set, logFile) })
	w.Run()
	srv.stop()
}

// openWeb opens a WebView2 window, or gives nil when Windows has no WebView2.
func openWeb(name, dataPath string) webview2.WebView {
	w := webview2.NewWithOptions(webview2.WebViewOptions{
		AutoFocus: true,
		DataPath:  dataPath,
		WindowOptions: webview2.WindowOptions{
			Title:  name,
			Width:  1280,
			Height: 860,
			IconId: 1,
			Center: true,
		},
	})
	if w == nil {
		return nil
	}
	w.SetSize(960, 640, webview2.HintMin)
	w.SetSize(1280, 860, webview2.HintNone)
	return w
}

// showServer starts a server and shows its page once it is ready, or says
// why it is not.
func showServer(name string, web *webShell, data, logName string, logFile io.Writer, start func() (string, error)) {
	web.Waiting("Starting "+name+"…", "")
	go func() {
		url, err := start()
		if err != nil {
			fmt.Fprintln(logFile, "start:", err)
			web.Waiting(name+" could not start: "+err.Error(), "The details are in "+filepath.Join(data, logName))
			return
		}
		fmt.Fprintln(logFile, name, "is at", strings.SplitN(url, "?", 2)[0])
		web.Ready(url)
	}()
}

func htmlEscape(text string) string {
	r := strings.NewReplacer("&", "&amp;", "<", "&lt;", ">", "&gt;", `"`, "&quot;")
	return r.Replace(text)
}

// waitingPage is what the window shows before Studio's page is ready, in
// Studio's own Graphite colours.
func waitingPage(message string) string {
	return `<!doctype html><html><head><meta charset="utf-8"><style>
html,body{height:100%;margin:0;background:#f6f4ef;color:#1d1b18;font:15px/1.5 "Segoe UI",system-ui,sans-serif}
@media (prefers-color-scheme:dark){html,body{background:#1d1b18;color:#f6f4ef}}
.c{height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px;text-align:center;padding:0 24px}
.mark{width:56px;height:56px;border-radius:14px;background:#1d1b18;display:grid;place-items:center}
@media (prefers-color-scheme:dark){.mark{background:#2a2723}}
.ring{width:32px;height:32px;border-radius:50%;border:4px solid #e8813a;box-sizing:border-box;display:grid;place-items:center;animation:p 1.6s ease-in-out infinite}
.dot{width:10px;height:10px;border-radius:50%;background:#f6f4ef}
@keyframes p{50%{transform:scale(.86)}}
small{color:#9a958b}
</style></head><body><div class="c"><div class="mark"><div class="ring"><div class="dot"></div></div></div><div>` +
		message + `</div></div></body></html>`
}
