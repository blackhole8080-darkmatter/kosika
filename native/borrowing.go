package main

// `borrow gallop, rest from Horse`: one record using another's functions,
// as kosika/borrowing.py has it.
//
// The borrowing record gets a function of its own with the body the other
// wrote, checked as if it had been written there. A function that gives
// back a Horse gives back a WarHorse when WarHorse borrows it; what it
// takes stays as it was written. What cannot be borrowed is left out here,
// and the checker says why.

import (
	"fmt"
	"strings"
)

// A Borrow is one function a record takes from another.
type Borrow struct{ Name, Owner string }

func lowerBorrows(program *Program) {
	functions := map[string]*FuncDecl{}
	for _, function := range program.Functions {
		functions[function.Name] = function
	}
	for changed := true; changed; {
		// A borrowed function can be borrowed on, so go round until nothing new.
		changed = false
		for _, record := range program.Records {
			for _, borrow := range record.Borrows {
				name := record.Name + "$" + borrow.Name
				lent := functions[borrow.Owner+"$"+borrow.Name]
				if functions[name] != nil || lent == nil || len(lent.Nested) > 0 {
					continue
				}
				own := *lent
				own.Name = name
				own.Params = append([]Param{{"self", record.Name}}, lent.Params[1:]...)
				if baseType(lent.Out) == borrow.Owner {
					own.Out = record.Name + lent.Out[len(borrow.Owner):]
				}
				own.BorrowedFrom = borrow.Owner
				functions[name] = &own
				program.Functions = append(program.Functions, &own)
				record.Methods = append(record.Methods, borrow.Name)
				changed = true
			}
		}
	}
}

func (c *checker) checkBorrows() {
	for _, record := range c.program.Records {
		for _, borrow := range record.Borrows {
			problem := ""
			lent := c.functions[borrow.Owner+"$"+borrow.Name]
			times := 0
			for _, other := range record.Borrows {
				if other == borrow {
					times++
				}
			}
			switch {
			case c.records[borrow.Owner] == nil:
				problem = "there is no such record"
			case borrow.Owner == record.Name:
				problem = "that is the record itself"
			case lent == nil:
				problem = "it has no such function"
			case len(lent.Nested) > 0:
				problem = "a function with functions inside it cannot be borrowed yet"
			case c.functions[record.Name+"$"+borrow.Name].BorrowedFrom != borrow.Owner:
				problem = fmt.Sprintf("%s has a %s already", pyRepr(record.Name), pyRepr(borrow.Name))
			case times > 1:
				problem = "it is borrowed twice"
			}
			if problem != "" {
				checkFail("Record %s cannot borrow %s from %s: %s", pyRepr(record.Name), pyRepr(borrow.Name), pyRepr(borrow.Owner), problem)
			}
		}
	}
}

// firstOwner is the record that wrote a function, however often it was
// borrowed on.
func (c *checker) firstOwner(record, method string) string {
	function := c.functions[record+"$"+method]
	for function != nil && function.BorrowedFrom != "" {
		record = function.BorrowedFrom
		function = c.functions[record+"$"+method]
	}
	return record
}

// borrowedNote ends an error inside a borrowed function: the fault is
// between two records, and neither shows it alone.
func borrowedNote(function *FuncDecl) string {
	if function.BorrowedFrom == "" {
		return ""
	}
	record, method, _ := strings.Cut(function.Name, "$")
	return fmt.Sprintf(" (%s borrows %s from %s, so it must work for %s too)", pyRepr(record), pyRepr(method), pyRepr(function.BorrowedFrom), pyRepr(record))
}
