package main

// The window around Studio. Studio's only interface is Kosi, drawn natively
// (desktop/kosi): there are no web pages in the window. The old WebView2
// window is kept only behind --web, as a way back while the native window is
// new, and it opens Studio's own page.

import (
	"strings"

	webview2 "github.com/jchv/go-webview2"

	"kosika/desktop/kosi"
)

// shell is what the launcher and the updater need from a window.
type shell interface {
	// Waiting shows MESSAGE (and a smaller DETAIL) in place of Studio.
	Waiting(message, detail string)
	// Ready connects the window to Studio at URL (with its token).
	Ready(url string)
	// Offer shows, or takes away, the offer of a newer Studio.
	Offer(o offer)
}

// ---------------------------------------------------------------- native

type nativeShell struct {
	w  *kosi.Window
	up *updater
}

func (n *nativeShell) Waiting(message, detail string) {
	if detail != "" {
		message += "\n" + detail
	}
	n.w.Waiting(message)
}

func (n *nativeShell) Ready(url string) {
	if err := n.w.SetStudio(url); err != nil {
		n.w.Waiting("Kosika Studio gave an address Kosi cannot use: " + err.Error())
	}
}

func (n *nativeShell) Offer(o offer) {
	if !o.Available {
		n.w.Notify(nil)
		return
	}
	text := "A newer Kosika Studio is ready\n" + o.Current + " → " + o.Latest
	if o.Message != "" {
		text += ": " + o.Message
	}
	if o.Busy {
		n.w.Notify(&kosi.Notice{Text: "Updating to " + o.Latest + "…"})
		return
	}
	n.w.Notify(&kosi.Notice{Text: text, Actions: []*kosi.Action{
		{Label: "Not now", Do: func() { n.Offer(n.up.later()) }},
		{Label: "Update to the latest", Do: func() { n.Offer(n.up.now()) }},
	}})
}

// ---------------------------------------------------------------- web (--web)

type webShell struct {
	w webview2.WebView
	// asIs opens the address as given, not Studio's old pages.
	asIs bool
}

func (s *webShell) Waiting(message, detail string) {
	html := htmlEscape(message)
	if detail != "" {
		html += "<br><small>" + htmlEscape(detail) + "</small>"
	}
	s.w.Dispatch(func() { s.w.SetHtml(waitingPage(html)) })
}

func (s *webShell) Ready(url string) {
	// --web is the way back to the old pages, so it opens them, not Kosi
	if i := strings.Index(url, "/?"); i >= 0 && !s.asIs {
		url = url[:i] + "/studio?" + url[i+2:]
	}
	s.w.Dispatch(func() { s.w.Navigate(url) })
}

func (s *webShell) Offer(o offer) {} // --web shows no update offer: update from the native window
