package main

// AddMainWorkflow gives a program with `fn main` and no `workflow main` the
// workflow that calls it, as add_main_workflow in kosika/sugar.py does. Every
// parameter and the result must be records; any other `fn main` is left an
// ordinary function.
func AddMainWorkflow(program *Program) *Program {
	for _, workflow := range program.Workflows {
		if workflow.Name == "main" {
			return program
		}
	}
	var function *FuncDecl
	for _, decl := range program.Functions {
		if decl.Name == "main" {
			function = decl
			break
		}
	}
	if function == nil {
		return program
	}
	records := map[string]bool{}
	for _, record := range program.Records {
		records[record.Name] = true
	}
	if !records[function.Out] {
		return program
	}
	call := &StepCall{Kind: "function", Name: "main"}
	for _, param := range function.Params {
		if !records[param.Type] {
			return program
		}
		call.Args = append(call.Args, Arg{param.Name, &VarExpr{param.Name}})
	}
	added := *program
	added.Workflows = append(append([]*WorkflowDecl{}, program.Workflows...), &WorkflowDecl{
		Name:   "main",
		Params: function.Params,
		Out:    function.Out,
		Steps:  []*Step{{Name: "result", Call: call, Binding: "result", Return: "result"}},
	})
	return &added
}
