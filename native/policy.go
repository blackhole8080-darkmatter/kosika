package main

// The same policy kosika/policy.py states: a tool whose name or operation says
// it sends, deletes, writes, pays or deploys changes the world, and the one
// gate that makes a person see it is `access: execute`. A weaker declaration
// on such a tool would run without ever asking, so it is refused here as the
// reference refuses it — same words, same order, before the source rules.

import (
	"regexp"
	"strings"
)

var riskyVerbs = map[string]bool{
	"send": true, "submit": true, "post": true, "publish": true,
	"pay": true, "buy": true, "purchase": true, "charge": true,
	"transfer": true, "refund": true, "delete": true, "remove": true,
	"move": true, "rename": true, "chmod": true, "exec": true,
	"shell": true, "write": true, "save": true, "create": true,
	"update": true, "push": true, "merge": true, "drop": true,
	"kill": true, "upload": true, "install": true, "deploy": true,
	"email": true, "mail": true,
}

// Verbs that are free when they reach only the notification channel the
// person named at the start of the run.
var notifyVerbs = map[string]bool{"send": true, "notify": true, "email": true, "mail": true}

// Sources that are Kosika's own state rather than the world.
var internalSources = []string{"board:", "memory:", "system:notify", "system:board"}

var policyWords = regexp.MustCompile("[^A-Za-z]+")

func policyTokens(text string) []string {
	parts := policyWords.Split(text, -1)
	out := make([]string, 0, len(parts))
	for _, part := range parts {
		if part != "" {
			out = append(out, strings.ToLower(part))
		}
	}
	return out
}

// policyRuling says what a tool is understood to do: "risky", with the word
// that said so, or "read"/"unknown".
func policyRuling(name, operation, source string) (action, reason string) {
	internal := false
	for _, prefix := range internalSources {
		if strings.HasPrefix(source, prefix) {
			internal = true
		}
	}
	tokens := append(policyTokens(name), policyTokens(operation)...)
	for _, token := range tokens {
		if !riskyVerbs[token] {
			continue
		}
		if internal && notifyVerbs[token] {
			return "read", "only reaches the notification channel the person named"
		}
		if internal {
			return "read", "only changes Kosika's own state, not the world"
		}
		return "risky", "does something that asks first (" + token + ")"
	}
	return "unknown", "cannot be classified by name"
}

// checkToolPolicy refuses a risky tool declared weaker than execute.
func checkToolPolicy(program *Program) {
	for _, tool := range program.Tools {
		if action, reason := policyRuling(tool.Name, tool.Operation, tool.Source); action == "risky" && tool.Access != "execute" {
			checkFail("Tool %s %s, so it must be declared access: execute", pyRepr(tool.Name), reason)
		}
	}
}
