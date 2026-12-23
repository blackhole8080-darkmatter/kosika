package place

import (
	"os"
	"path/filepath"
	"testing"
)

// hold keeps a file in FOLDER open, as a running program does, so Windows
// will not move the folder.
func hold(t *testing.T, folder string) func() {
	t.Helper()
	file, err := os.Open(filepath.Join(folder, "python"))
	if err != nil {
		t.Fatal(err)
	}
	return func() { file.Close() }
}
