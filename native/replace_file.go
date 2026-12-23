package main

import (
	"fmt"
	"io"
	"math/rand/v2"
	"os"
	"runtime"
	"time"
)

// replaceFile writes a file whole or not at all: beside its place first, under
// a name no other run uses, then moved there. Runs started together in one
// folder may write the same file, and the last one to finish is kept. With one
// shared name for the unfinished file, one run moved away what another was
// still writing.
func replaceFile(path string, mode os.FileMode, write func(io.Writer) error) error {
	var file *os.File
	var err error
	for tries := 0; ; tries++ {
		file, err = os.OpenFile(fmt.Sprintf("%s.%016x.tmp", path, rand.Uint64()), os.O_WRONLY|os.O_CREATE|os.O_EXCL, mode)
		if err == nil {
			break
		}
		if !os.IsExist(err) || tries == 10 {
			return err
		}
	}
	err = write(file)
	if closed := file.Close(); err == nil {
		err = closed
	}
	if err == nil {
		err = os.Rename(file.Name(), path)
		// Windows refuses to replace a file in the moment another program
		// has it open.
		for tries := 0; err != nil && runtime.GOOS == "windows" && tries < 100; tries++ {
			time.Sleep(10 * time.Millisecond)
			err = os.Rename(file.Name(), path)
		}
	}
	if err != nil {
		os.Remove(file.Name())
	}
	return err
}

// replaceFileWith is replaceFile for contents already in memory.
func replaceFileWith(path string, contents []byte, mode os.FileMode) error {
	return replaceFile(path, mode, func(out io.Writer) error {
		_, err := out.Write(contents)
		return err
	})
}
