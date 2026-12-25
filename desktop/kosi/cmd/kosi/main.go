// kosi opens Kosi's native window on its own, outside the Studio launcher.
//
//	kosi                       body from the engine; asks need -studio
//	kosi -studio URL           URL is the address Studio prints (with ?token=)
//	kosi -shot kosi.png        draw one frame to a picture and stop
package main

import (
	"flag"
	"fmt"
	"os"

	"kosika/desktop/kosi"
)

func main() {
	studio := flag.String("studio", os.Getenv("KOSIKA_STUDIO_URL"), "Studio's address, as it prints it (http://127.0.0.1:PORT/?token=...)")
	engine := flag.String("engine", "", "path to kosika-native")
	orb := flag.String("orb", "", "path to kosi_orb.kos")
	full := flag.Bool("fullscreen", false, "open full screen")
	size := flag.String("size", "1180x800", "window or picture size, WIDTHxHEIGHT")
	var s kosi.ShotSpec
	flag.StringVar(&s.Path, "shot", "", "draw one frame into this PNG and stop")
	flag.StringVar(&s.Text, "shot-text", "", "with -shot: text typed in the box")
	flag.StringVar(&s.Asked, "shot-asked", "", "with -shot: the ask the answer is for")
	flag.StringVar(&s.AnswerFile, "shot-answer", "", "with -shot: an answer from /api/kosi/ask, as JSON")
	flag.StringVar(&s.PartFile, "shot-part", "", "with -shot: a part from /api/kosi/part, as JSON")
	flag.StringVar(&s.CardFile, "shot-card", "", "with -shot: a helper's question (a gate card), as JSON")
	flag.StringVar(&s.Chat, "shot-chat", "", "with -shot: where Kosi's chat goes, laptop or cloud")
	flag.StringVar(&s.Doing, "shot-doing", "", "with -shot: listening, thinking, working, answering or waiting")
	flag.IntVar(&s.Shape, "shot-shape", 0, "with -shot: form 0..6 (a shape), 7 (the ship)")
	flag.Float64Var(&s.Zoom, "shot-zoom", 0, "with -shot: dive 0..1")
	flag.Float64Var(&s.Think, "shot-think", 0, "with -shot: amber 0..1")
	flag.Float64Var(&s.At, "shot-at", 0, "with -shot: seconds since the window opened")
	nexus := flag.Bool("nexus", false, "open on Nexus instead of Kosi")
	flag.Parse()
	s.Nexus = *nexus

	var w, h int
	if _, err := fmt.Sscanf(*size, "%dx%d", &w, &h); err != nil || w < 200 || h < 200 {
		w, h = 1180, 800
	}
	o := kosi.Options{Width: w, Height: h, Fullscreen: *full, Engine: *engine, Orb: *orb, Nexus: *nexus}
	if s.Path != "" {
		s.W, s.H, s.Studio = w, h, *studio
		if err := kosi.Shot(o, s); err != nil {
			fmt.Fprintln(os.Stderr, "could not draw:", err)
			os.Exit(1)
		}
		fmt.Println("drew", s.Path)
		return
	}
	win := kosi.New(o)
	if *studio != "" {
		if err := win.SetStudio(*studio); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(2)
		}
	}
	go func() {
		if err := win.Run(); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		os.Exit(0)
	}()
	kosi.Main()
}
