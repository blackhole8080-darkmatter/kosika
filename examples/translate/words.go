// Read this into Kosika: kosika translate examples/translate/words.go
package words

import (
	"errors"
	"strings"
)

// Longest gives the longest word, and the first of them if several are.
func Longest(text string) string {
	best := ""
	for _, word := range strings.Fields(text) {
		if len(word) > len(best) {
			best = word
		}
	}
	return best
}

// Share cuts a whole number into equal parts.
func Share(total, people int) (int, error) {
	if people == 0 {
		return 0, errors.New("nobody to share with")
	}
	return total / people, nil
}

// Flags needs more of Go than Kosika can read yet.
func Flags(a, b int) int {
	return a | b
}
