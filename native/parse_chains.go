package main

import "fmt"

// parseChain reads `chain NAME(input: Record) -> Record { a b c }` as the
// workflow it means: each name a step that calls that workflow on what the
// step before it returned, so the hand-off between two steps is checked by
// the rule that already checks a workflow call.
func (p *Parser) parseChain() *WorkflowDecl {
	p.expect("chain")
	chain := &WorkflowDecl{Name: p.identifier()}
	p.expect("(")
	parameter := p.identifier()
	p.expect(":")
	chain.Params = append(chain.Params, Param{parameter, p.identifier()})
	p.expect(")")
	p.expect("->")
	chain.Out = p.identifier()
	p.expect("{")
	var stages []string
	for !p.accept("}") {
		// `a -> b`: the arrow may be written between two names, or the
		// names may simply be one a line.
		if p.accept("->") {
			continue
		}
		switch {
		case p.accept("require"):
			p.expect("approval")
			chain.Approval = true
		case p.accept("budget"):
			chain.Budget = append(chain.Budget, p.parseBudget()...)
		case p.current().Kind == "IDENT":
			stages = append(stages, p.identifier())
		default:
			token := p.current()
			parseFail("Unexpected chain item %s at %d:%d; a chain lists the workflows it runs, in order, one name a line, and the value of each fills the next one's input", quoted(token.Value), token.Line, token.Column)
		}
	}
	if len(stages) == 0 {
		parseFail("Chain %s has no steps: list the workflows it runs, in order, and the value of each fills the next one's input", pyRepr(chain.Name))
	}
	previous := parameter
	seen := map[string]int{}
	for _, stage := range stages {
		// A workflow named twice runs twice, so its second step needs a name
		// of its own.
		seen[stage]++
		binding := stage
		if seen[stage] > 1 {
			binding = fmt.Sprintf("%s%d", stage, seen[stage])
		}
		chain.Steps = append(chain.Steps, &Step{
			Name:    binding,
			Call:    &StepCall{Kind: "workflow", Name: stage, Args: []Arg{{"", &VarExpr{previous}}}},
			Binding: binding,
			Return:  binding,
		})
		previous = binding
	}
	return chain
}
