package main

// What a `store` declaration must say, as _check_stores in
// kosika/checker.py has it: which tables a program means, in which file, and
// a column of Text, Number or Bool for each. The file itself is not read
// here; whether it agrees is a preflight before a run.

import (
	"sort"
	"strings"
)

// rowFieldTypes are what a column of a store may hold.
var rowFieldTypes = []string{"Text", "Number", "Bool"}

// repeatedName is the first name declared more than once, as the reference's
// _repeated_name gives it.
func repeatedName(names []string) string {
	counted := map[string]int{}
	for _, name := range names {
		counted[name]++
	}
	var repeated []string
	for name, count := range counted {
		if count > 1 {
			repeated = append(repeated, name)
		}
	}
	sort.Strings(repeated)
	return repeated[0]
}

// absoluteStoreFile says whether a store names a path that is not beside the
// program: `/notes.db`, or a Windows drive such as `C:/notes.db`.
func absoluteStoreFile(file string) bool {
	named := strings.ReplaceAll(file, "\\", "/")
	if strings.HasPrefix(named, "/") {
		return true
	}
	return len(named) > 1 && named[1] == ':' &&
		(named[0] >= 'a' && named[0] <= 'z' || named[0] >= 'A' && named[0] <= 'Z')
}

func (c *checker) checkStores() {
	seen := map[string]bool{}
	files := map[string]string{}
	for _, store := range c.program.Stores {
		if seen[store.Name] {
			checkFail("Store %s is declared more than once", pyRepr(store.Name))
		}
		seen[store.Name] = true
		if len(store.Tables) == 0 {
			checkFail("Store %s declares no table; a store says which tables a program means", pyRepr(store.Name))
		}
		if strings.TrimSpace(store.File) == "" {
			checkFail("Store %s names an empty file; say which database it means, as `at \"./notes.db\"`", pyRepr(store.Name))
		}
		if absoluteStoreFile(store.File) {
			checkFail("Store %s names the file %s; a store's file is a path beside the program, as `at \"./notes.db\"`", pyRepr(store.Name), pyRepr(store.File))
		}
		if owner, taken := files[store.File]; taken {
			checkFail("Stores %s and %s both name %s; one store says what a file holds", pyRepr(owner), pyRepr(store.Name), pyRepr(store.File))
		}
		files[store.File] = store.Name
		var tables []string
		for _, table := range store.Tables {
			tables = append(tables, table.Name)
		}
		if len(tables) != len(uniqueNames(tables)) {
			checkFail("Store %s declares the table %s twice", pyRepr(store.Name), pyRepr(repeatedName(tables)))
		}
		for _, table := range store.Tables {
			if len(table.Columns) == 0 {
				checkFail("Table %s.%s declares no column; a table says which columns a program means", store.Name, table.Name)
			}
			var columns []string
			for _, column := range table.Columns {
				columns = append(columns, column.Name)
			}
			if len(columns) != len(uniqueNames(columns)) {
				checkFail("Table %s.%s declares the column %s twice", store.Name, table.Name, pyRepr(repeatedName(columns)))
			}
			for _, column := range table.Columns {
				if !hasName(rowFieldTypes, column.Type) {
					checkFail("Store %s declares %s.%s as %s; a column of a store is one of: %s", pyRepr(store.Name), table.Name, column.Name, pyRepr(column.Type), strings.Join(rowFieldTypes, ", "))
				}
			}
		}
	}
}
