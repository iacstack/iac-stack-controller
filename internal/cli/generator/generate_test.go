package generator

import (
	"io"
	"os"
	"path/filepath"
	"testing"
)

func TestRollbackWhenContractFails(t *testing.T) {
	dir := filepath.Join(t.TempDir(), "out")
	c, _, err := parse(nil, io.Discard)
	if err != nil {
		t.Fatal(err)
	}
	files, err := bundle(c)
	if err != nil {
		t.Fatal(err)
	}
	if save(dir, files, func(string) bool { return false }) == nil {
		t.Fatal("validation")
	}
	if _, err := os.Stat(dir); !os.IsNotExist(err) {
		t.Fatal("partial bundle")
	}
}
