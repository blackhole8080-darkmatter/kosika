package main

// `kosika-native reconcile`: let one interrupted step be done again, after a
// person has decided that the call it was making did not take effect. The
// journal holds a step as started until the run finishes it, and a resumed
// run will not repeat an outcome it cannot know; this is the explicit way to
// say that there was no outcome.

import (
	"fmt"
	"os"
	"strings"
)

const reconcileUsage = "usage: kosika-native reconcile JOURNAL --step WORKFLOW/STEP"

func reconcileCommand(args []string) (code int) {
	// A journal that cannot be read or written stops the run the same way it
	// does under `run`; here it ends the command with what happened.
	code = 2
	defer func() {
		if caught := recover(); caught != nil {
			switch problem := caught.(type) {
			case *budgetError:
				fmt.Fprintf(os.Stderr, "Reconcile failed (%s): %s\n", problem.Code, problem.Message)
			case *RunError:
				fmt.Fprintf(os.Stderr, "Reconcile failed: %s\n", problem.Message)
			default:
				panic(caught)
			}
		}
	}()
	path, step := "", ""
	for i := 0; i < len(args); i++ {
		name, value, joined := strings.Cut(args[i], "=")
		switch {
		case name == "--step":
			if !joined {
				if i+1 >= len(args) {
					fmt.Fprintln(os.Stderr, reconcileUsage)
					return 2
				}
				i++
				value = args[i]
			}
			step = value
		case strings.HasPrefix(args[i], "--"):
			fmt.Fprintln(os.Stderr, reconcileUsage)
			return 2
		case path == "":
			path = args[i]
		default:
			fmt.Fprintln(os.Stderr, reconcileUsage)
			return 2
		}
	}
	if path == "" || step == "" {
		fmt.Fprintln(os.Stderr, reconcileUsage)
		return 2
	}
	scope := strings.Split(step, "/")
	for _, part := range scope {
		if part == "" {
			fmt.Fprintf(os.Stderr, "Step %q needs a name between its slashes\n", step)
			return 2
		}
	}
	if _, err := os.Stat(path); err != nil {
		fmt.Fprintf(os.Stderr, "Reconcile failed: no run journal at %s\n", path)
		return 2
	}
	session := openJournal(path, "", nil)
	session.lock()
	defer session.unlock()
	voided, problem := session.reconcile(scope)
	if problem != "" {
		fmt.Fprintf(os.Stderr, "Reconcile failed: %s\n", problem)
		return 2
	}
	fmt.Printf("Reconciled %s: the next run will do this step again.\n", step)
	if voided != "" {
		fmt.Printf("Voided its approval claim for %s; the next run will ask for that action again.\n", voided)
	}
	return 0
}
