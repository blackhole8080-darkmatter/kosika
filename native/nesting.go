package main

// Functions declared inside functions, by the rules of kosika/lexical.py:
//
//   fn total(prices: Number[], rate: Number) -> Number {
//     let extra = 1 + rate
//     fn taxed(price: Number) -> Number { return price * extra }
//     return for price in prices { taxed(price) }.sum()
//   }
//
// One may stand anywhere among its function's lines. It sees the parameters
// and the names declared above it, and is used below it. The reference finds
// what breaks this while it moves such functions out; this engine runs them
// where they are, so it looks for the same faults here, in the same order.

// A nestedUse is a nested function as the code that calls it finds it.
type nestedUse struct {
	early bool     // the line that uses it is above the one that declares it
	sees  int      // how many names it sees
	own   []string // those of the function being walked, in order
}

type nestingScope struct {
	vars      map[string]bool
	functions map[string]nestedUse
	outer     map[string]bool // those of vars that belong to a function around this one
	hidden    map[string]bool // names given a second meaning by a loop or `otherwise`
}

func (s nestingScope) inside(names ...string) nestingScope {
	inner := nestingScope{copyMap(s.vars), copyMap(s.functions), copyMap(s.outer), copyMap(s.hidden)}
	for _, name := range names {
		if name != "" {
			delete(inner.vars, name)
			delete(inner.functions, name)
			delete(inner.outer, name)
			inner.hidden[name] = true
		}
	}
	return inner
}

func (s nestingScope) use(name string) {
	found, known := s.functions[name]
	if !known {
		return
	}
	if found.early {
		parseFail("Function %s is used above the line that declares it: write `fn %s` first", pyRepr(name), name)
	}
	for _, seen := range found.own {
		if s.hidden[seen] {
			parseFail("%s is given a second meaning around the use of %s, a function that sees the first one: give one of them another name", pyRepr(seen), pyRepr(name))
		}
	}
}

func (s nestingScope) walk(expression Expr) {
	switch e := expression.(type) {
	case *CallExpr:
		for _, argument := range e.Args {
			s.walk(argument.Value)
		}
		if !s.vars[e.Name] {
			s.use(e.Name)
		}
	case *FuncRefExpr:
		s.use(e.Name)
	case *ForExpr:
		s.walk(e.Seq)
		inner := s.inside(e.Item, e.Index)
		inner.walk(e.Body)
		if e.Where != nil {
			inner.walk(e.Where)
		}
	case *RepeatExpr:
		s.walk(e.Count)
		s.walk(e.Body)
	case *TryExpr:
		s.walk(e.Body)
		if e.Otherwise != nil {
			s.inside(e.ErrorName).walk(e.Otherwise)
		}
	case *Assign:
		if s.outer[e.Target] {
			parseFail("A nested function cannot change %s, which belongs to the function around it: return the new value, and assign it there", pyRepr(e.Target))
		}
		s.walk(e.Value)
	case *Binding:
		s.walk(e.Value)
	case *BlockExpr:
		inner := s
		for _, line := range e.Stmts {
			inner.walk(line)
			if binding, ok := line.(*Binding); ok {
				inner = inner.inside(binding.Name)
			}
		}
		if e.Result != nil {
			inner.walk(e.Result)
		}
	case *FieldExpr:
		s.walk(e.Target)
	case *IndexExpr:
		s.walk(e.Target)
		s.walk(e.Index)
	case *ArrayExpr:
		for _, item := range e.Items {
			s.walk(item)
		}
	case *RecordExpr:
		for _, field := range e.Fields {
			s.walk(field.Value)
		}
		if e.Base != nil {
			s.walk(e.Base)
		}
	case *MethodExpr:
		s.walk(e.Target)
		for _, argument := range e.Args {
			s.walk(argument.Value)
		}
	case *ReturnExpr:
		s.walk(e.Value)
	case *FailExpr:
		s.walk(e.Reason)
	case *UnaryExpr:
		s.walk(e.Operand)
	case *BinaryExpr:
		s.walk(e.Left)
		s.walk(e.Right)
	case *CondExpr:
		s.walk(e.Cond)
		s.walk(e.Then)
		s.walk(e.Else)
	case *MatchExpr:
		s.walk(e.Subject)
		for _, arm := range e.Arms {
			s.inside(arm.Bindings...).walk(arm.Value)
		}
	}
}

func checkNesting(program *Program) {
	for _, function := range program.Functions {
		if len(function.Nested) > 0 {
			nestingOf(function, function.Name, map[string]bool{}, map[string]nestedUse{})
		}
	}
}

func nestingOf(function *FuncDecl, name string, vars map[string]bool, functions map[string]nestedUse) {
	scope := nestingScope{copyMap(vars), copyMap(functions), copyMap(vars), map[string]bool{}}
	var names []string
	for _, param := range function.Params {
		scope.vars[param.Name] = true
		delete(scope.outer, param.Name)
		names = append(names, param.Name)
	}
	seen := map[string]bool{}
	for _, child := range function.Nested {
		if seen[child.Name] {
			parseFail("Duplicate nested function %s in %s", pyRepr(child.Name), pyRepr(name))
		}
		seen[child.Name] = true
		scope.functions[child.Name] = nestedUse{early: true}
	}
	type standing struct {
		child *FuncDecl
		vars  map[string]bool
		sees  int
	}
	var around []standing
	for index := 0; index <= len(function.Body); index++ {
		for i, child := range function.Nested {
			if function.After[i] == index {
				scope.functions[child.Name] = nestedUse{sees: len(names), own: append([]string{}, names...)}
				around = append(around, standing{child, copyMap(scope.vars), len(names)})
			}
		}
		if index == len(function.Body) {
			break
		}
		scope.walk(function.Body[index])
		if binding, ok := function.Body[index].(*Binding); ok {
			scope.vars[binding.Name] = true
			delete(scope.outer, binding.Name)
			names = append(names, binding.Name)
		}
	}
	scope.walk(function.Return)
	if function.Ensures != nil {
		scope.walk(function.Ensures)
	}
	for _, one := range around {
		known := copyMap(functions)
		for _, child := range function.Nested {
			// One declared further down may see names this one cannot.
			known[child.Name] = nestedUse{early: scope.functions[child.Name].sees > one.sees}
		}
		nestingOf(one.child, name+"/"+one.child.Name, one.vars, known)
	}
}

// fillCaptures tells the type of each captured name whose `let` states none.
// A function comes before the ones nested in it, so by the time one is
// reached all it captures is told. A `let` that is itself wrong is left
// alone: the check comes to it first and says what is wrong.
func (c *checker) fillCaptures() {
	noted := false
	for _, name := range c.order {
		decl := c.functions[name]
		untyped := false
		for _, item := range decl.Body {
			binding, ok := item.(*Binding)
			untyped = untyped || ok && binding.Type == ""
		}
		if len(decl.Nested) == 0 || !untyped {
			continue
		}
		if !noted {
			c.noteShapes()
			noted = true
		}
		c.tellLocals(name, decl)
	}
}

func (c *checker) tellLocals(name string, decl *FuncDecl) {
	defer func() {
		if caught := recover(); caught != nil {
			if _, ok := caught.(*CheckError); !ok {
				panic(caught)
			}
		}
	}()
	inside := c.inside
	defer func() { c.inside = inside }()
	c.inside = ""
	for at, r := range name {
		if r == '$' {
			c.inside = name[:at]
			break
		}
	}
	env := c.functionEnv(decl)
	for _, item := range decl.Body {
		binding, ok := item.(*Binding)
		if !ok {
			env.provePresent(presentAfter(item, env))
			continue
		}
		found := binding.Type
		if found == "" {
			found = c.typeOf(binding.Value, env, "function "+name, "")
		}
		env.types[binding.Name] = found
		delete(env.shown, binding.Name)
		if binding.Mutable {
			env.mutable[binding.Name] = true
		}
		shown := "$capture:" + name + "/" + binding.Name
		for _, captures := range c.captures {
			for i := range captures {
				if captures[i].Shown == shown && captures[i].Type == "" {
					captures[i].Type = found
				}
			}
		}
	}
}

// functionEnv is what a function's body can see before its first line.
func (c *checker) functionEnv(decl *FuncDecl) *Env {
	env := newEnv()
	env.returns = decl.Out
	env.local = c.locals[decl]
	for _, captured := range c.captures[decl] {
		env.types[captured.Name] = captured.Type
		env.shown[captured.Name] = captured.Shown
	}
	for _, param := range decl.Params {
		env.types[param.Name] = param.Type
		delete(env.shown, param.Name)
	}
	return env
}
